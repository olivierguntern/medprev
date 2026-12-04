"""Modèle 5 : le modèle 1 + les fabricants de principe actif certifiés par l'EDQM (base CEP).

Pour chaque principe actif et chaque mois : nombre de certificats valides, part des
fabricants situés en Inde ou en Chine, nombre de pays, certificats retirés ou
suspendus par l'EDQM dans les 12 derniers mois (problèmes de qualité en usine).
Début d'un certificat : l'année de son numéro (R1-CEP 2006-264 -> 2006).
Fin : la date de fin quand il n'est plus valide.
"""
import re

import numpy as np
import pandas as pd

import modele1 as m1
import modele2 as m2

RACINE = m1.RACINE
DOSSIER = RACINE / "data" / "etranger" / "cep"

SELS_EN = set("""hydrochloride dihydrochloride hydrobromide mesilate mesylate besilate besylate maleate fumarate
succinate tartrate sulfate sulphate citrate phosphate acetate lactate gluconate nitrate sodium potassium
calcium magnesium trihydrate dihydrate monohydrate hemihydrate sesquihydrate anhydrous hydrate tosilate
bromide chloride hyclate disodium dipotassium salt micronised micronized sterile for injection
powder base hydrochloride, ethyl ester""".split())


def racine_inn(mot):
    mot = m1.sans_accent(mot.lower())
    return mot[:-1] if mot.endswith("e") else mot


def cle_fr_vers_racines(cle):
    return [racine_inn(p) for p in cle.split("+")]


def cle_cep(substance):
    s = re.sub(r"\(.*?\)", " ", m1.sans_accent(substance.lower()))
    mots = [w for w in re.findall(r"[a-z]+", s) if w not in SELS_EN and w not in m1.SELS and len(w) > 2]
    return racine_inn(mots[0]) if mots else None


def lire_cep():
    lignes = []
    for f in sorted(DOSSIER.glob("cep_*.html")):
        h = f.read_bytes().decode("utf-8", errors="replace")
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
            c = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).replace("&nbsp;", " ").strip()
                 for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(c) != 11:
                continue
            num = re.search(r"CEP (\d{4})-\d+", c[5])
            pays = re.search(r"\b([A-Z]{2})$", c[3])
            lignes.append({"substance": c[1], "type": c[2], "titulaire": c[3], "pays": pays.group(1) if pays else "?",
                           "numero": c[5], "annee_num": int(num.group(1)) if num else np.nan,
                           "statut": c[7], "fin": pd.to_datetime(c[9] or c[10], dayfirst=True, errors="coerce")})
    d = pd.DataFrame(lignes).drop_duplicates("numero")
    d["racine"] = d["substance"].map(cle_cep)
    d["valide"] = d["statut"].str.startswith("Valid")
    d["retrait_edqm"] = d["statut"].str.contains("by EDQM|Suspended", case=False)
    d["debut"] = pd.to_datetime(d["annee_num"].astype("Int64").astype(str) + "-01-01", errors="coerce")
    return d.dropna(subset=["racine", "debut"])


def variables_cep(mois):
    d = lire_cep()
    print(f"Certificats lus : {len(d)} ; principes actifs : {d['racine'].nunique()} ; pays : "
          f"{dict(d['pays'].value_counts().head(6))}")
    print("Statuts :", dict(d["statut"].str.split().str[:3].str.join(" ").value_counts().head(6)))
    m0 = mois[0]
    deb = np.array([(p - m0).n for p in d["debut"].dt.to_period("M")])
    finp = d["fin"].where(~d["valide"]).dt.to_period("M")
    fin = np.array([(p - m0).n if p is not pd.NaT and not pd.isna(p) else 10**6 for p in finp])
    asie = d["pays"].isin(["IN", "CN"]).to_numpy()
    edqm = d["retrait_edqm"].to_numpy()
    pays = d["pays"].to_numpy()
    T = np.arange(len(mois))[None, :]
    out = {}
    for rac, idx in d.groupby("racine").indices.items():
        db, fn = deb[idx][:, None], fin[idx][:, None]
        ok = (db <= T) & (fn > T)
        n = ok.sum(0)
        recent = (fn <= T) & (fn > T - 12)
        n_asie = (ok & asie[idx][:, None]).sum(0)
        npays = np.array([len(set(pays[idx][ok[:, t]])) for t in range(len(mois))])
        out[rac] = np.column_stack([n, np.where(n > 0, n_asie / np.maximum(n, 1), np.nan), npays,
                                    (recent & edqm[idx][:, None]).sum(0), recent.sum(0)]).astype(float)
    return out


VAR_CEP = ["cep_valides", "cep_part_inde_chine", "cep_n_pays", "cep_retraits_edqm_12", "cep_fins_12"]


def joindre(panel, cep, mois):
    pos = {m: i for i, m in enumerate(mois)}
    vals = np.full((len(panel), len(VAR_CEP)), np.nan)
    cles = panel["cle"].to_numpy()
    ms = panel["mois"].to_numpy()
    cache = {}
    for k, (cle, m) in enumerate(zip(cles, ms)):
        if cle not in cache:
            cache[cle] = [cep[r] for r in cle_fr_vers_racines(cle) if r in cep]
        tabs = cache[cle]
        if not tabs:
            continue
        t = pos[m]
        rows = np.array([tb[t] for tb in tabs])
        # association : on retient la composante la plus fragile
        vals[k] = [rows[:, 0].min(), np.nanmax(rows[:, 1]) if not np.all(np.isnan(rows[:, 1])) else np.nan,
                   rows[:, 2].min(), rows[:, 3].sum(), rows[:, 4].sum()]
    for j, c in enumerate(VAR_CEP):
        panel[c] = vals[:, j]
    return panel


def main():
    sig = m1.charger_signalements()
    bdpm = m1.variables_bdpm()
    panel = m1.construire_panel(sig, bdpm).dropna(subset=["cible"]).copy()
    mois = pd.period_range("2019-01", "2025-12", freq="M")
    cep = variables_cep(mois)
    panel = joindre(panel, cep, mois)
    cov = panel["cep_valides"].notna()
    print(f"Molécules reliées à la base CEP : {panel.loc[cov, 'cle'].nunique()} sur {panel['cle'].nunique()} ; "
          f"lignes positives couvertes : {cov[panel['cible'] == 1].mean():.1%}")
    calmes = panel[(panel["n_12"] == 0) & cov]
    for nom, cond in (("1 ou 2 fabricants certifiés", calmes["cep_valides"] <= 2),
                      ("plus de 75 % en Inde/Chine", calmes["cep_part_inde_chine"] > 0.75),
                      ("certificat retiré par l'EDQM depuis 12 mois", calmes["cep_retraits_edqm_12"] > 0)):
        a, s = calmes[cond]["cible"].mean(), calmes[~cond]["cible"].mean()
        print(f"Molécules calmes : signalement dans 3 mois = {a:.1%} si {nom}, {s:.1%} sinon (x{a / s:.1f}, "
              f"{cond.mean():.0%} des lignes)")
    res = [m2.entrainer_evaluer(panel, m1.VARIABLES, "Modèle 1")[0]]
    r, mod = m2.entrainer_evaluer(panel, m1.VARIABLES + VAR_CEP, "Modèle 5 : + fabricants (CEP)")
    res.append(r)
    print()
    print(pd.DataFrame(res).round(3).to_string(index=False))
    imp = pd.Series(mod.booster_.feature_importance("gain"), index=m1.VARIABLES + VAR_CEP)
    print("\nGain des variables CEP :", (imp[VAR_CEP] / imp.sum()).round(3).to_dict())


if __name__ == "__main__":
    main()
