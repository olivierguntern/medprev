"""Premier modèle : prévoir, pour chaque molécule (DCI) et chaque mois,
s'il y aura un signalement de rupture ou de risque de rupture à l'ANSM
dans les 3 mois suivants.

Données : listes annuelles ANSM 2019-2025 (data/ansm) et base publique
des médicaments (data/bdpm, instantané du jour).
Entraînement sur les mois 2019-07 à 2023-09, test sur 2024-01 à 2025-09.
"""
import re
import unicodedata

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from chemins import RACINE

ANSM = RACINE / "data" / "ansm"
BDPM = RACINE / "data" / "bdpm"
SORTIE = RACINE / "resultats"
SORTIE.mkdir(exist_ok=True)

HORIZON = 3  # mois
TOP = 100    # taille de la liste « à surveiller » chaque mois

LISTES = [
    ("20211018-signalements-ruptures-de-stock-2019.xlsx", "Feuil1", 4),
    ("20210909-signalements-ruptures-de-stock-2020-4.xlsx", "Signalements 2020", 4),
    ("20251016-rs-liste-medicaments-2021-2022-2023.xlsx", "2021", 0),
    ("20251016-rs-liste-medicaments-2021-2022-2023.xlsx", "2022", 0),
    ("20251016-rs-liste-medicaments-2021-2022-2023.xlsx", "2023", 0),
    ("20260401-rs-liste-ruptures-medicaments-2024.xlsx", "Feuil1", 0),
    ("20260401-rs-liste-ruptures-medicaments-2025.xlsx", "Feuil1", 0),
]


def nouvelles_listes():
    """Listes téléchargées par maj_donnees.py : rs-auto-2026.xlsx, etc."""
    return sorted(ANSM.glob("rs-auto-20??.xlsx"))


def derniere_annee():
    return max([2025] + [int(f.stem[-4:]) for f in nouvelles_listes()])


# Mots qui désignent un sel ou une forme chimique, pas la molécule active
SELS = set("""chlorhydrate dichlorhydrate sodique sodium potassique potassium calcique calcium magnesique
magnesium acetate maleate fumarate succinate tartrate bitartrate ditartrate besilate mesilate mesylate
tosilate citrate phosphate sulfate bromhydrate hydrobromure nitrate lactate gluconate dihydrate
trihydrate monohydrate hemihydrate sesquihydrate anhydre base de d du des l la le hydrochloride
arginine tert butylamine erbumine valerate propionate dipropionate furoate pivalate cilexetil
medoxomil axetil proxetil disoproxil alafenamide trometamol hyclate trihydratee monohydratee
dihydratee anhydra hydrate hydratee""".split())


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def cle_dci(texte):
    """« atorvastatine calcique trihydratée » -> « atorvastatine » ;
    « indapamide|périndopril arginine » -> « indapamide+perindopril »."""
    if not isinstance(texte, str) or not texte.strip():
        return None
    parties = re.split(r"[|/;,+]| et ", sans_accent(texte.lower()))
    noyaux = set()
    for p in parties:
        p = re.sub(r"\(.*?\)", " ", p)
        mots = [m for m in re.findall(r"[a-z]+", p) if m not in SELS and len(m) > 2]
        if mots:
            noyaux.add(mots[0])
    return "+".join(sorted(noyaux)) if noyaux else None


def lire_bdpm(nom, colonnes):
    brut = (BDPM / nom).read_bytes()
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        texte = brut.decode("latin-1")
    lignes = [l.split("\t") for l in texte.splitlines() if l.strip()]
    return pd.DataFrame([l[: len(colonnes)] + [""] * (len(colonnes) - len(l)) for l in lignes], columns=colonnes)


# ---------------------------------------------------------------- signalements
def charger_signalements():
    blocs = []
    for f, feuille, entete in LISTES + [(f.name, 0, 0) for f in nouvelles_listes()]:
        df = pd.read_excel(ANSM / f, sheet_name=feuille, header=entete).dropna(how="all")
        df.columns = ["date", "labo"] + (["cip"] if len(df.columns) == 5 else []) + ["nom", "dci"]
        blocs.append(df)
    s = pd.concat(blocs, ignore_index=True)
    s["date"] = pd.to_datetime(s["date"], errors="coerce")
    s["cle"] = s["dci"].map(cle_dci)
    s["mois"] = s["date"].dt.to_period("M")
    s["labo"] = s["labo"].astype(str).str.upper().str.strip()
    return s.dropna(subset=["date", "cle"])


# ---------------------------------------------------------------- base des médicaments
def variables_bdpm():
    cis = lire_bdpm("CIS_bdpm.txt", ["cis", "nom", "forme", "voie", "statut", "procedure", "commerc",
                                      "date_amm", "statut_bdm", "num_eu", "titulaires", "surveillance"])
    compo = lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code_sub", "substance", "dosage",
                                             "ref", "nature", "lien"])
    gener = lire_bdpm("CIS_GENER_bdpm.txt", ["groupe", "libelle", "cis", "type", "rang"])
    mitm = lire_bdpm("CIS_MITM.txt", ["cis", "atc", "nom", "titulaire", "exploitant", "date", "url"])

    sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].apply(lambda x: "|".join(sorted(set(x))))
    cis = cis.join(sa, on="cis")
    cis["cle"] = cis["substance"].map(cle_dci)
    cis = cis.dropna(subset=["cle"])
    cis["commercialise"] = cis["commerc"].str.startswith("Commercialis")
    cis["injectable"] = cis["voie"].str.contains("intraveineuse|intramusculaire|sous-cutanée|injectable", case=False)
    cis["amm_annee"] = pd.to_datetime(cis["date_amm"], format="%d/%m/%Y", errors="coerce").dt.year
    cis["generique"] = cis["cis"].isin(gener["cis"])
    cis["mitm"] = cis["cis"].isin(mitm["cis"])
    atc = mitm.drop_duplicates("cis").set_index("cis")["atc"].str[:1]
    cis["atc1"] = cis["cis"].map(atc)

    c = cis[cis["commercialise"]]
    v = c.groupby("cle").agg(
        n_specialites=("cis", "size"),
        n_titulaires=("titulaires", lambda x: x.str.strip().nunique()),
        part_injectable=("injectable", "mean"),
        part_generique=("generique", "mean"),
        mitm=("mitm", "max"),
        amm_plus_ancienne=("amm_annee", "min"),
        n_formes=("forme", "nunique"),
    )
    v["atc1"] = cis.dropna(subset=["atc1"]).groupby("cle")["atc1"].agg(lambda x: x.mode().iat[0])
    v["atc1"] = v["atc1"].fillna("?").astype("category")
    v["mitm"] = v["mitm"].astype(int)
    return v


# ---------------------------------------------------------------- tableau molécule x mois
def construire_panel(sig, bdpm):
    mois = pd.period_range("2019-01", "2025-12", freq="M")
    cles = sorted(set(sig["cle"]) | set(bdpm.index))
    cpt = sig.groupby(["cle", "mois"]).size().unstack(fill_value=0).reindex(index=cles, columns=mois, fill_value=0)
    nlab = (sig.groupby(["cle", "mois"])["labo"].nunique().unstack(fill_value=0)
            .reindex(index=cles, columns=mois, fill_value=0))
    total_mois = cpt.sum(axis=0)  # pression générale du marché, toutes molécules

    M = cpt.to_numpy(dtype=float)
    L = nlab.to_numpy(dtype=float)
    cum = np.cumsum(M, axis=1)
    cumL = np.cumsum(L, axis=1)

    def somme_passe(k):  # signalements des k derniers mois, mois courant inclus
        out = cum.copy()
        out[:, k:] -= cum[:, :-k]
        return out

    def somme_futur(h):  # signalements des h mois suivants (mois courant exclu)
        out = np.full_like(M, np.nan)
        for t in range(M.shape[1] - h):
            out[:, t] = M[:, t + 1 : t + 1 + h].sum(axis=1)
        return out

    # mois depuis le dernier signalement
    depuis = np.full_like(M, 99.0)
    for i in range(M.shape[0]):
        dernier = None
        for t in range(M.shape[1]):
            if M[i, t] > 0:
                dernier = t
            depuis[i, t] = 99 if dernier is None else t - dernier

    labs12 = cumL.copy()
    labs12[:, 12:] -= cumL[:, :-12]
    tot = total_mois.to_numpy(dtype=float)
    tot3 = np.convolve(tot, np.ones(3), mode="full")[: len(tot)]

    lignes = {
        "n_1": M, "n_3": somme_passe(3), "n_6": somme_passe(6), "n_12": somme_passe(12),
        "n_24": somme_passe(24), "n_total": cum, "mois_depuis_dernier": depuis,
        "labos_12": labs12,
        "marche_3": np.tile(tot3, (M.shape[0], 1)),
        "cible_n": somme_futur(HORIZON),
    }
    df = pd.DataFrame({k: v.ravel() for k, v in lignes.items()})
    df["cle"] = np.repeat(cles, len(mois))
    df["mois"] = np.tile(mois, len(cles))
    df["mois_annee"] = df["mois"].dt.month
    df["cible"] = (df["cible_n"] > 0).astype(float)
    df.loc[df["cible_n"].isna(), "cible"] = np.nan
    df = df.join(bdpm, on="cle")
    df["dans_bdpm"] = df["n_specialites"].notna().astype(int)
    # on retire les 6 premiers mois (historique trop court)
    return df[df["mois"] >= pd.Period("2019-07", "M")]


VARIABLES = ["n_1", "n_3", "n_6", "n_12", "n_24", "n_total", "mois_depuis_dernier", "labos_12", "marche_3",
             "mois_annee", "n_specialites", "n_titulaires", "part_injectable", "part_generique", "mitm",
             "amm_plus_ancienne", "n_formes", "atc1", "dans_bdpm"]


def precision_top(df, score, k=TOP):
    """Chaque mois, on prend les k molécules au score le plus haut : part qui a vraiment un signalement."""
    prec, rappel = [], []
    for _, g in df.groupby("mois"):
        top = g.nlargest(k, score)
        prec.append(top["cible"].mean())
        pos = g["cible"].sum()
        rappel.append(top["cible"].sum() / pos if pos else np.nan)
    return np.nanmean(prec), np.nanmean(rappel)


def evaluer(nom, df, score):
    y = df["cible"]
    p_top, r_top = precision_top(df, score)
    return {"méthode": nom, "AUC": roc_auc_score(y, df[score]), "AP": average_precision_score(y, df[score]),
            f"précision top {TOP}": p_top, f"rappel top {TOP}": r_top}


def main():
    sig = charger_signalements()
    bdpm = variables_bdpm()
    print(f"Signalements : {len(sig)} ; molécules dans les signalements : {sig['cle'].nunique()} ; "
          f"molécules commercialisées (BDPM) : {len(bdpm)} ; communes aux deux : "
          f"{len(set(sig['cle']) & set(bdpm.index))}")
    df = construire_panel(sig, bdpm).dropna(subset=["cible"])
    # on ne garde que les molécules commercialisées ou déjà signalées une fois
    app = df[(df["mois"] <= pd.Period("2023-09", "M"))]
    test = df[(df["mois"] >= pd.Period("2024-01", "M")) & (df["mois"] <= pd.Period("2025-09", "M"))].copy()
    print(f"Lignes apprentissage : {len(app)} (positifs {app['cible'].mean():.1%}) ; "
          f"test : {len(test)} (positifs {test['cible'].mean():.1%})")

    modele = lgb.LGBMClassifier(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=50,
                                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
    modele.fit(app[VARIABLES], app["cible"])
    test["score_modele"] = modele.predict_proba(test[VARIABLES])[:, 1]
    # règles naïves de référence
    test["regle_3mois"] = test["n_3"] + 1e-3 * test["n_12"]
    test["regle_12mois"] = test["n_12"] + 1e-3 * test["n_3"]

    res = [evaluer("Règle : signalé dans les 3 derniers mois", test, "regle_3mois"),
           evaluer("Règle : nb de signalements sur 12 mois", test, "regle_12mois"),
           evaluer("Modèle LightGBM", test, "score_modele")]
    print("\n=== Toutes les molécules ===")
    print(pd.DataFrame(res).round(3).to_string(index=False))

    # le cas utile : molécules sans aucun signalement depuis 12 mois
    neuf = test[test["n_12"] == 0].copy()
    print(f"\n=== Molécules calmes depuis 12 mois ({len(neuf)} lignes, positifs {neuf['cible'].mean():.2%}) ===")
    r2 = [evaluer("Règle : nb de signalements sur 24 mois", neuf.assign(r=neuf["n_24"]), "r"),
          evaluer("Modèle LightGBM", neuf, "score_modele")]
    print(pd.DataFrame(r2).round(3).to_string(index=False))

    imp = pd.Series(modele.booster_.feature_importance("gain"), index=VARIABLES).sort_values(ascending=False)
    print("\nVariables les plus utiles (gain) :")
    print((imp / imp.sum()).round(3).head(10).to_string())

    # liste à surveiller pour le dernier mois connu (décembre 2025), modèle réentraîné sur tout
    tout = df[df["mois"] <= pd.Period("2025-09", "M")]
    modele.fit(tout[VARIABLES], tout["cible"])
    dernier = construire_panel(sig, bdpm)
    dernier = dernier[dernier["mois"] == pd.Period("2025-12", "M")].copy()
    dernier["proba"] = modele.predict_proba(dernier[VARIABLES])[:, 1]
    liste = dernier.nlargest(30, "proba")[["cle", "proba", "n_3", "n_12", "mois_depuis_dernier", "n_titulaires", "mitm"]]
    liste.to_csv(SORTIE / "a_surveiller_2026T1.csv", index=False)
    calmes = dernier[dernier["n_12"] == 0].nlargest(15, "proba")[["cle", "proba", "n_24", "n_titulaires", "mitm"]]
    calmes.to_csv(SORTIE / "a_surveiller_calmes_2026T1.csv", index=False)
    print("\nMolécules calmes depuis 12 mois au plus haut risque pour janvier-mars 2026 :")
    print(calmes.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
