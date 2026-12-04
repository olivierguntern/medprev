"""Modèle 6 : risque de signalement (rupture ou risque de rupture) pour chaque médicament et dosage.

Sans LLM : LightGBM sur des comptages. Les listes ANSM sortent une fois par an, donc le
modèle apprend à prévoir avec RETARD mois de retard : signalements connus jusqu'au mois t,
ventes connues jusqu'à t+6, cible = un signalement entre t+12 et t+14.
Sortie : resultats/risques_signalements.csv. La commande « ruptures » utilise le modèle 7.
Les signalements des remplaçants (même classe ATC) ont été essayés : aucun gain (AUC 0,732 avec, 0,734 sans).
"""
import re
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

import modele1 as m1

MOIS = pd.period_range("2019-01", f"{m1.derniere_annee()}-12", freq="M")
T = len(MOIS)
RETARD, HORIZON = 12, 3

FAMILLES = {
    "déjà signalé lui-même": ["s_3", "s_12", "s_24", "s_total", "s_depuis"],
    "autres marques de la même molécule signalées": ["mol_3", "mol_12", "mol_24", "mol_part_12"],
    "laboratoire souvent en rupture": ["lab_3", "lab_12"],
    "évolution des ventes": ["v_niveau", "v_an", "v_recent", "v_part"],
    "type de médicament": ["n_produits", "n_labos", "injectable", "generique", "mitm", "amm", "atc1", "homologue5"],
    "période": ["mois_cible", "marche_3", "marche_12"],
}
VARIABLES = [v for f in FAMILLES.values() for v in f]


def norme(n):
    n = re.sub(r"[µμ]g|mcg", "microgrammes", m1.sans_accent(str(n).lower()))
    return re.sub(r"[^a-z0-9%]+", " ", n).strip()


SELS2 = m1.SELS | set("""chlorure bromure carbonate malate iodure oxyde hydroxyde bicarbonate lactate sulfate aspartate
glycerophosphate decanoate butyrate hemisuccinate hydrogenosuccinate disodique hydrate hydratee heptahydrate pentahydrate
octahydrate dessechee desseche solution humaine humain
hydrogenosulfate hydrogenotartrate hydrogenofumarate hydrogenomalate hydrogenomaleate dihydrogenophosphate hemifumarate hemitartrate
hemimaleate dimaleate oxalate epolamine pamoate embonate xinafoate besylate tosylate hexacetonide lactobionate metilsulfate
metasulfobenzoate tromethamine trometamine meglumine dimeglumine resinate catioresine carboxylate polacrilex betadex betacyclodextrine ethanolate
diethylamine olamine ethanolamine laurilsulfate trifenatate trifluoroacetate benzoate lysinate lysine dl monosodique disodium dipotassique monopotassique
tetrahydrate pentahydratee hemipentahydrate hexahydrate dodecahydrate digluconate undecanoate enantate cypionate diaspartate zincique
tetrachlorhydrate concentrat forme pulverulente huileuse synthetique poudre cristal co complexe purifiee micronisee liquide recombinante
neutre acetonide solvate diisethionate isethionate palmitate""".split())
FAMILLE = set("""acide insuline facteur immunoglobuline extrait virus polyoside epoetine anatoxine antigene huile vaccin
interferon follitropine fluorure toxine""".split())


def cle_mol(texte):
    """Comme m1.cle_dci, sans confondre « acide folique » et « acide valproïque », ni les insulines entre elles."""
    t = re.sub(r"\b(\w+ate) acide\b", r"\1", m1.sans_accent(str(texte).lower()))   # « maléate acide de X »
    sans = t
    while re.search(r"\([^()]*\)", sans):
        sans = re.sub(r"\([^()]*\)", lambda m: " " * len(m[0]), sans)
    noyaux, debut = set(), 0
    for bout in re.split(r"[|/;,+]| et ", sans):
        complet = t[debut:debut + len(bout) + 1]
        debut = sans.find(bout, debut) + len(bout) + 1
        mots = [w for w in re.findall(r"[a-z]+", bout) if w not in SELS2 and (len(w) > 2 or w in ("ix", "x", "c", "d"))]
        mots = [w for w in mots if w not in ("d", "c", "x")] if mots and mots[0] not in FAMILLE else mots
        if mots:
            noyaux.add(" ".join(mots[:3]) if mots[0] in FAMILLE else mots[0])
        elif actifs := [w for w in re.findall(r"[a-z]+", complet) if w not in SELS2 and len(w) > 3]:
            noyaux.add(actifs[0])   # « sodium (valproate de) »
        else:   # que des sels : « chlorure de sodium » = « sodium (chlorure de) »
            sel = sorted({w for w in re.findall(r"[a-z]+", complet) if len(w) > 3 and not re.search("hydrat|anhydre|solution|dessech", w)})
            if sel:
                noyaux.add(" ".join(sel))
    return "+".join(sorted(noyaux)) if noyaux else None


MEMES = {}   # rempli par charger_produits : {clé: clé retenue}


def retenue(cle):
    """Clé de molécule après fusion des synonymes ; marche aussi pour les associations."""
    if not isinstance(cle, str) or not cle:
        return cle
    return MEMES.get(cle) or "+".join(sorted({MEMES.get(x, x) for x in cle.split("+")}))


def fusionner(cles, atc):
    """{clé de molécule: clé retenue} pour les médicaments à une seule substance.

    Deux noms désignent la même molécule si le code ATC complet est le même (sauf codes fourre-tout),
    ou si l'un est le sel de l'acide nommé par l'autre (alendronate, acide alendronique).
    """
    n, parent = pd.Series(cles).value_counts().to_dict(), {}

    def tete(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    def unir(a, b):
        a, b = sorted((tete(a), tete(b)), key=lambda x: (-n.get(x, 0), x))
        parent[b] = a

    for k in list(n):
        if k.endswith("ate") and f"acide {k[:-3]}ique" in n:
            unir(k, f"acide {k[:-3]}ique")
        if k.startswith("acide ") and k[6:] in n:
            unir(k, k[6:])
    for a, l in pd.Series(cles).groupby(np.asarray(atc)):
        if len(a) == 7 and a[5:] not in FOURRE_TOUT and not a.startswith(MELANGES):
            for k in l.unique()[1:]:
                unir(l.iloc[0], k)
    return {k: tete(k) for k in n if tete(k) != k}


FOURRE_TOUT = {"20", "30", "99"} | {str(i) for i in range(50, 100)}
MELANGES = ("V01", "B05", "V04", "V07", "V08", "V09", "V10", "J07", "A09", "D02", "D08", "S01X", "R07AX", "B06", "J06", "A07FA", "L03AX")


def charger_produits():
    cis = m1.lire_bdpm("CIS_bdpm.txt", ["cis", "nom", "forme", "voie", "statut", "procedure", "commerc",
                                        "date_amm", "sb", "eu", "titulaire", "surv"])
    compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code", "substance", "dosage", "ref", "nature", "lien"])
    gener = m1.lire_bdpm("CIS_GENER_bdpm.txt", ["groupe", "libelle", "cis", "type", "rang"])
    mitm = m1.lire_bdpm("CIS_MITM.txt", ["cis", "atc", "nom", "titulaire", "exploitant", "date", "url"])
    cip = m1.lire_bdpm("CIS_CIP_bdpm.txt", ["cis", "cip7", "lib", "st", "etat", "date", "cip13"] + list("abcdef"))
    cip2cis = dict(zip(cip["cip13"], cip["cis"]))
    v = pd.read_csv(m1.RACINE / "data/medicam/boites_mensuelles.csv.gz", dtype={"cip13": str},
                    usecols=["cip13", "atc", "mois", "boites"])
    v["cis"] = v["cip13"].map(cip2cis)
    v = v.dropna(subset=["cis"])

    tous = cis.copy()
    p = cis[cis["commerc"].str.startswith("Commercialis") & ~cis["procedure"].str.contains("homéo")].copy()
    sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].agg(lambda x: "|".join(sorted(set(x))))
    p["substance"] = p["cis"].map(sa).fillna("")
    p["cle"] = p["substance"].map(cle_mol)
    atc = v[v["atc"].astype(str).str.len() == 7].drop_duplicates("cis").set_index("cis")["atc"].to_dict()
    atc.update(mitm[mitm["atc"].str.len() >= 5].drop_duplicates("cis").set_index("cis")["atc"].to_dict())
    p["atc"] = p["cis"].map(atc)
    par_mol = p.dropna(subset=["atc", "cle"]).groupby("cle")["atc"].agg(lambda x: x.mode().iat[0])
    p["atc"] = p["atc"].fillna(p["cle"].map(par_mol)).fillna("")
    seul = ~p["substance"].str.contains(r"\|") & p["cle"].notna()
    meme = fusionner(p.loc[seul, "cle"], p.loc[seul, "atc"])
    MEMES.clear()
    MEMES.update(meme)
    p["cle"] = p["cle"].map(retenue).fillna("?" + p["cis"])
    p["lab"] = p["titulaire"].str.strip().str.upper()
    p["injectable"] = p["voie"].str.contains("intraveineuse|intramusculaire|sous-cutanée|injectable", case=False).astype(int)
    p["generique"] = p["cis"].isin(gener["cis"]).astype(int)
    p["mitm"] = p["cis"].isin(mitm["cis"]).astype(int)
    p["date_amm"] = pd.to_datetime(p["date_amm"], format="%d/%m/%Y", errors="coerce")
    p["amm"] = p["date_amm"].dt.year
    p["atc1"] = p["atc"].str[:1].map(lambda c: ord(c) - 64 if c else 0)
    p["n_produits"] = p.groupby("cle")["cis"].transform("size")
    p["n_labos"] = p.groupby("cle")["lab"].transform("nunique")
    return p.reset_index(drop=True), tous, cip2cis, v


def matrice_signalements(p, tous, cip2cis):
    """Nombre de signalements par médicament et par mois (au plus 1 par médicament et par jour)."""
    s = m1.charger_signalements()
    s["cis"] = s["cip"].astype(str).str.replace(r"\D", "", regex=True).str[:13].map(cip2cis)
    complet = dict(zip(tous["nom"].map(norme), tous["cis"]))
    court = {}
    for nom, c in zip(p["nom"], p["cis"]):
        court.setdefault(norme(nom.split(",")[0]), c)
    s["cis"] = s["cis"].fillna(s["nom"].map(norme).map(complet)).fillna(
        s["nom"].map(lambda n: court.get(norme(str(n).split(",")[0]))))
    print(f"Signalements reliés à un médicament : {s['cis'].notna().mean():.1%}")
    s = s.dropna(subset=["cis"]).drop_duplicates(["cis", "date"])
    pos = {c: i for i, c in enumerate(p["cis"])}
    M = np.zeros((len(p), T), np.float32)
    for c, m in zip(s["cis"], s["mois"]):
        if c in pos and MOIS[0] <= m <= MOIS[-1]:
            M[pos[c], (m - MOIS[0]).n] += 1
    return M


def glisse(A, k):
    c = np.cumsum(A, axis=1)
    out = c.copy()
    out[:, k:] -= c[:, :-k]
    return out


def par_groupe(A, cles):
    codes, _ = pd.factorize(cles)
    g = np.zeros((codes.max() + 1, A.shape[1]), np.float32)
    np.add.at(g, codes, A)
    return g[codes]


def construire(p, M, ventes, retard, avance=None):
    """Un dictionnaire variable -> matrice médicament x mois t ; ventes connues jusqu'à t+avance."""
    x = {"s_3": glisse(M, 3), "s_12": glisse(M, 12), "s_24": glisse(M, 24), "s_total": np.cumsum(M, 1)}
    idx = np.where(M > 0, np.arange(T), -1)
    der = np.maximum.accumulate(idx, axis=1)
    x["s_depuis"] = np.where(der < 0, 99, np.arange(T) - der)
    for k in (3, 12, 24):
        x[f"mol_{k}"] = par_groupe(glisse(M, k), p["cle"]) - glisse(M, k)
    touche = (x["s_12"] > 0).astype(np.float32)
    n = p["n_produits"].to_numpy()[:, None]
    x["mol_part_12"] = (par_groupe(touche, p["cle"]) - touche) / np.maximum(n - 1, 1)
    # remplaçants : même classe ATC, molécule différente, ramené au nombre de médicaments
    for lg in (5, 4):
        g = p["atc"].str[:lg].where(p["atc"].str.len() >= lg, "?" + p["cis"])
        autres = np.maximum(g.map(g.value_counts()).to_numpy() - p["n_produits"].to_numpy(), 0)[:, None]
        for k in (3, 12):
            tk = (glisse(M, k) > 0).astype(np.float32)
            x[f"sub{lg}_{k}"] = np.clip(par_groupe(tk, g) - par_groupe(tk, p["cle"]), 0, None) / np.maximum(autres, 1)
        if lg == 5:
            x["homologue5"] = np.repeat(autres, T, 1)
    nl = p["lab"].map(p["lab"].value_counts()).to_numpy()[:, None]
    for k in (3, 12):
        x[f"lab_{k}"] = (par_groupe(glisse(M, k), p["lab"]) - glisse(M, k)) / np.maximum(nl - 1, 1)
        x[f"marche_{k}"] = np.repeat(glisse(M, k).sum(0)[None, :], len(p), 0)
    # ventes, connues jusqu'à t+6 quand on prévoit à 12 mois, t-6 sinon
    mv = pd.period_range("2018-07", ventes["mois"].max(), freq="M")
    w = ventes.groupby(["cis", "mois"])["boites"].sum().unstack()
    w.columns = pd.PeriodIndex(w.columns, freq="M")
    B = w.reindex(index=p["cis"], columns=mv).to_numpy(np.float32)
    B = np.where(np.isnan(B) & ~np.isnan(B).all(1, keepdims=True), 0, np.clip(B, 0, None))
    b3, b12 = glisse(B, 3), glisse(B, 12)
    av = np.full_like(b3, np.nan); av[:, 12:] = b3[:, :-12]
    tr = np.full_like(b3, np.nan); tr[:, 3:] = b12[:, :-3]
    mol = par_groupe(np.nan_to_num(b12), p["cle"])
    bv = {"v_niveau": np.log1p(b12), "v_an": np.log1p(b3) - np.log1p(av),
          "v_recent": np.log1p(b3) - np.log1p(tr / 4), "v_part": b12 / np.maximum(mol, 1)}
    dec = (MOIS[0] - mv[0]).n + (avance if avance is not None else 6 if retard == 12 else -6)
    for nom, a in bv.items():
        col = np.arange(T) + dec
        r = a[:, np.clip(col, 0, a.shape[1] - 1)]
        r[:, (col < 0) | (col >= a.shape[1])] = np.nan
        x[nom] = r
    for c in ("n_produits", "n_labos", "injectable", "generique", "mitm", "amm", "atc1"):
        x[c] = np.repeat(p[c].to_numpy(np.float32)[:, None], T, 1)
    x["mois_cible"] = np.repeat(((np.array([m.month for m in MOIS]) + retard - 1) % 12 + 1)[None, :], len(p), 0)
    return x


def cible(M, retard):
    y = np.full_like(M, np.nan)
    for t in range(T - retard - HORIZON + 1):
        y[:, t] = M[:, t + retard:t + retard + HORIZON].max(1) > 0
    return y


def lignes(p, x, t0, t1, retard=0):
    """Tableau à plat pour les mois t0..t1 inclus, médicaments déjà autorisés à t+retard."""
    deb = p["date_amm"].dt.to_period("M").map(lambda m: -999 if pd.isna(m) else (m - MOIS[0]).n).to_numpy()
    ii, tt = np.meshgrid(np.arange(len(p)), np.arange(t0, t1 + 1), indexing="ij")
    ok = deb[ii] <= tt + retard
    i, t = ii[ok], tt[ok]
    return i, t, pd.DataFrame({v: x[v][i, t].astype(np.float32) for v in VARIABLES})


def apprendre(X, y):
    return lgb.LGBMClassifier(n_estimators=300, learning_rate=0.04, num_leaves=31, min_child_samples=200, subsample=0.8,
                              subsample_freq=1, colsample_bytree=0.7, reg_lambda=5, verbose=-1, random_state=0,
                              n_jobs=4).fit(X, y)


def logit(s):
    s = np.clip(s, 1e-5, 1 - 1e-5)
    return np.log(s / (1 - s)).reshape(-1, 1)


def rang(m):
    return (pd.Period(m, "M") - MOIS[0]).n


def essai(p, M, ventes, retard, sans=(), detail=False, brut=False):
    x, y = construire(p, M, ventes, retard), cible(M, retard)
    fin_test = T - retard - HORIZON
    deb_test = fin_test - 12
    fin_app = deb_test - retard - HORIZON + 1   # cibles d'apprentissage toutes connues au début du test
    var = [v for f, l in FAMILLES.items() if f not in sans for v in l]
    i, t, X = lignes(p, x, 12, fin_app)
    mod = apprendre(X[var], y[i, t])
    i2, t2, X2 = lignes(p, x, deb_test, fin_test)
    yt, s = y[i2, t2], mod.predict_proba(X2[var])[:, 1]
    if brut:
        return s, yt
    calme = X2["s_24"].to_numpy() == 0
    top = [yt[t2 == k][np.argsort(-s[t2 == k])[:200]].mean() for k in range(deb_test, fin_test + 1)]
    regle = X2["s_24"] + X2["s_12"] / 100
    r = {"AUC": roc_auc_score(yt, s), "AP": average_precision_score(yt, s), "top 200": np.mean(top),
         "AUC calmes": roc_auc_score(yt[calme], s[calme]), "AP calmes": average_precision_score(yt[calme], s[calme]),
         "AUC règle": roc_auc_score(yt, regle), "base": yt.mean(), "base calmes": yt[calme].mean()}
    if detail:
        d = pd.DataFrame({"s": s, "y": yt})
        d["tranche"] = pd.cut(d["s"], [0, .01, .02, .05, .1, .2, .3, .5, 1])
        print(d.groupby("tranche", observed=True).agg(annonce=("s", "mean"), reel=("y", "mean"), n=("y", "size")).round(3))
    return r


def main():
    p, tous, cip2cis, ventes = charger_produits()
    M = matrice_signalements(p, tous, cip2cis)
    print(f"Médicaments suivis : {len(p)} ; avec une classe ATC : {(p['atc'] != '').mean():.0%}")
    if "--essais" in sys.argv:
        res = {"complet, 12 mois de retard": essai(p, M, ventes, 12, detail=True)}
        res["sans l'évolution des ventes"] = essai(p, M, ventes, 12, sans=("évolution des ventes",))
        res["complet, données à jour (1 mois)"] = essai(p, M, ventes, 1)
        print(pd.DataFrame(res).T.round(3).to_string())
        return
    x, y = construire(p, M, ventes, RETARD), cible(M, RETARD)
    i, t, X = lignes(p, x, 12, T - RETARD - HORIZON)
    mod = apprendre(X, y[i, t])
    i, t, X = lignes(p, x, T - 1, T - 1)
    out = p.loc[i, ["cis", "nom", "substance", "lab", "cle", "atc"]].reset_index(drop=True)
    # recalage : le modèle surestime les risques élevés, on l'ajuste sur les 13 derniers mois d'essai
    s, yt = essai(p, M, ventes, RETARD, brut=True)
    print(f"Essai sur {len(yt)} cas de 2024-2025 : AUC {roc_auc_score(yt, s):.3f}, AP {average_precision_score(yt, s):.3f}")
    cal = LogisticRegression(C=1e6).fit(logit(s), yt)
    out["risque"] = cal.predict_proba(logit(mod.predict_proba(X)[:, 1]))[:, 1]
    contrib = pd.DataFrame(mod.booster_.predict(X, pred_contrib=True)[:, :-1], columns=VARIABLES)
    fam = pd.DataFrame({f: contrib[l].sum(axis=1) for f, l in FAMILLES.items() if f != "période"})
    out["raisons"] = [" ; ".join(r[r > 0.15].nlargest(2).index) for _, r in fam.iterrows()]
    out["dernier_signalement"] = [str(MOIS[T - 1 - int(d)]) if d < 99 else "" for d in X["s_depuis"]]
    out["rang"] = out["risque"].rank(ascending=False, method="min").astype(int)
    out.sort_values("rang").to_csv(m1.SORTIE / "risques_signalements.csv", index=False)
    print(f"{len(out)} médicaments notés ; risque moyen {out['risque'].mean():.1%}")


if __name__ == "__main__":
    main()
