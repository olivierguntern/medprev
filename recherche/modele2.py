"""Modèle 2 : le modèle 1 + la demande mensuelle (Medic'AM, boîtes remboursées).

Variables de demande par molécule et par mois : volume, évolution sur un an,
écart à la moyenne des 12 mois, nombre de fabricants vendeurs, concentration (HHI).
Medic'AM est publié par semestre, avec plusieurs mois de retard : on compare un
décalage de 0 mois (borne haute, données en temps réel) et de 6 mois (réaliste).
"""
import numpy as np
import pandas as pd
import lightgbm as lgb

import modele1 as m1

RACINE = m1.RACINE


def correspondance_cip():
    """CIP13 -> clé de molécule, par la base publique des médicaments."""
    cip = m1.lire_bdpm("CIS_CIP_bdpm.txt", ["cis", "cip7", "libelle", "statut", "etat", "date", "cip13",
                                            "agrement", "taux", "prix1", "prix2", "prix3", "indications"])
    compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code_sub", "substance", "dosage",
                                                "ref", "nature", "lien"])
    sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].apply(lambda x: "|".join(sorted(set(x))))
    cip["cle"] = cip["cis"].map(sa).map(m1.cle_dci)
    return cip.dropna(subset=["cle"]).set_index("cip13")["cle"]


def demande_par_molecule():
    b = pd.read_csv(RACINE / "data" / "medicam" / "boites_mensuelles.csv.gz", dtype={"cip13": str})
    b = b[b["boites"] > 0]
    corr = correspondance_cip()
    b["cle"] = b["cip13"].map(corr)
    manque = b["cle"].isna()
    b.loc[manque, "cle"] = b.loc[manque, "classe_atc"].map(m1.cle_dci)
    print(f"Boîtes rattachées par le CIP : {1 - manque.mean():.1%} des lignes ; le reste par le libellé ATC.")
    b = b.dropna(subset=["cle"])
    b["mois"] = pd.PeriodIndex(b["mois"], freq="M")
    par_produit = b.groupby(["cle", "mois", "produit"])["boites"].sum().reset_index()
    tot = par_produit.groupby(["cle", "mois"])["boites"].transform("sum")
    par_produit["part2"] = (par_produit["boites"] / tot) ** 2
    agg = par_produit.groupby(["cle", "mois"]).agg(boites=("boites", "sum"), n_produits=("produit", "nunique"),
                                                   hhi=("part2", "sum"))
    return agg


def variables_demande(agg, decalage):
    mois = pd.period_range("2018-07", "2025-12", freq="M")
    larg = {c: agg[c].unstack().reindex(columns=mois) for c in ["boites", "n_produits", "hhi"]}
    B = larg["boites"].fillna(0)
    roll = lambda df, k: df.T.rolling(k, min_periods=k).sum().T
    b3 = roll(B, 3)
    b12m = B.T.rolling(12, min_periods=12).mean().T
    b12s = B.T.rolling(12, min_periods=12).std().T
    v = {
        "dem_log": np.log1p(B),
        "dem_evol_an": np.log1p(b3) - np.log1p(b3.shift(12, axis=1)),
        "dem_ecart_12m": np.log1p(B) - np.log1p(b12m),
        "dem_tendance_3m": np.log1p(b3) - np.log1p(b3.shift(3, axis=1)),
        "dem_volatilite": b12s / (b12m + 1),
        "dem_n_produits": larg["n_produits"].fillna(0),
        "dem_n_produits_evol": larg["n_produits"].fillna(0) - larg["n_produits"].fillna(0).shift(12, axis=1),
        "dem_hhi": larg["hhi"],
        "dem_hhi_evol": larg["hhi"] - larg["hhi"].shift(12, axis=1),
    }
    sortie = []
    for nom, df in v.items():
        df = df.shift(decalage, axis=1)  # ce qu'on sait réellement au mois t
        s = df.stack(future_stack=True).rename(nom)
        sortie.append(s)
    out = pd.concat(sortie, axis=1)
    out.index.names = ["cle", "mois"]
    return out


VAR_DEM = ["dem_log", "dem_evol_an", "dem_ecart_12m", "dem_tendance_3m", "dem_volatilite",
           "dem_n_produits", "dem_n_produits_evol", "dem_hhi", "dem_hhi_evol"]


def entrainer_evaluer(df, variables, nom):
    app = df[df["mois"] <= pd.Period("2023-09", "M")]
    test = df[(df["mois"] >= pd.Period("2024-01", "M")) & (df["mois"] <= pd.Period("2025-09", "M"))].copy()
    mod = lgb.LGBMClassifier(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=50,
                             subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
    mod.fit(app[variables], app["cible"])
    test["s"] = mod.predict_proba(test[variables])[:, 1]
    calme = test[test["n_12"] == 0]
    r = m1.evaluer(nom, test, "s")
    r2 = m1.evaluer(nom, calme, "s")
    return {"modèle": nom, "AUC tout": r["AUC"], "AP tout": r["AP"],
            "AUC calmes": r2["AUC"], "AP calmes": r2["AP"],
            f"précision top {m1.TOP} calmes": r2[f"précision top {m1.TOP}"]}, mod


def main():
    sig = m1.charger_signalements()
    bdpm = m1.variables_bdpm()
    panel = m1.construire_panel(sig, bdpm).dropna(subset=["cible"])
    agg = demande_par_molecule()
    couvert = panel["cle"].isin(agg.index.get_level_values(0).unique())
    print(f"Molécules du tableau avec des données de demande : {panel.loc[couvert, 'cle'].nunique()} "
          f"sur {panel['cle'].nunique()} ; parmi les lignes positives : {couvert[panel['cible'] == 1].mean():.1%}")

    res = []
    r, _ = entrainer_evaluer(panel, m1.VARIABLES, "Modèle 1 (sans demande)")
    res.append(r)
    modeles = {}
    for dec in (0, 6):
        dem = variables_demande(agg, dec)
        df = panel.join(dem, on=["cle", "mois"])
        r, mod = entrainer_evaluer(df, m1.VARIABLES + VAR_DEM, f"Modèle 2, demande décalée de {dec} mois")
        res.append(r)
        modeles[dec] = mod
    print()
    print(pd.DataFrame(res).round(3).to_string(index=False))

    mod = modeles[6]
    imp = pd.Series(mod.booster_.feature_importance("gain"), index=m1.VARIABLES + VAR_DEM)
    print("\nVariables les plus utiles, modèle 2 décalé de 6 mois (gain) :")
    print((imp / imp.sum()).sort_values(ascending=False).round(3).head(12).to_string())


if __name__ == "__main__":
    main()
