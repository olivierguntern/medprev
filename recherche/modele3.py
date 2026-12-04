"""Modèle 3 : le modèle 1 + les ruptures italiennes (AIFA) pour la même molécule (code ATC).

Une rupture italienne compte comme connue au mois t si elle apparaît dans une copie
archivée de la liste AIFA datée de t ou avant (date prudente : l'AIFA la publie
souvent plus tôt). Les copies commencent en octobre 2021 : apprentissage sur
2021-11 -> 2023-09 pour les deux modèles comparés, test sur 2024-01 -> 2025-09.
"""
import numpy as np
import pandas as pd

import modele1 as m1
import modele2 as m2

RACINE = m1.RACINE
DEBUT_APP = pd.Period("2021-11", "M")


def atc_par_molecule():
    """Clé de molécule -> code ATC à 7 caractères, d'après Medic'AM et la liste MITM."""
    b = pd.read_csv(RACINE / "data" / "medicam" / "boites_mensuelles.csv.gz", dtype={"cip13": str},
                    usecols=["cip13", "atc", "classe_atc", "boites"])
    corr = m2.correspondance_cip()
    b["cle"] = b["cip13"].map(corr)
    manque = b["cle"].isna()
    b.loc[manque, "cle"] = b.loc[manque, "classe_atc"].map(m1.cle_dci)
    b = b.dropna(subset=["cle", "atc"])
    b = b[b["atc"].str.len() == 7]
    return b.groupby(["cle", "atc"])["boites"].sum().reset_index().sort_values("boites").drop_duplicates(
        "cle", keep="last").set_index("cle")["atc"]


def variables_italie(mois):
    r = pd.read_csv(RACINE / "data" / "etranger" / "ruptures_italie.csv",
                    parse_dates=["debut", "vu_premiere", "vu_derniere"])
    r = r[r["atc"].astype(str).str.len() == 7]
    r["connue"] = r["vu_premiere"].dt.to_period("M")
    r["fin_vue"] = r["vu_derniere"].dt.to_period("M")
    r["debut_m"] = r["debut"].dt.to_period("M")
    sortie = []
    for niveau, longueur in (("atc", 7), ("atc5", 5)):
        r["g"] = r["atc"].str[:longueur]
        groupes = sorted(r["g"].unique())
        idx = {g: i for i, g in enumerate(groupes)}
        T = len(mois)
        pos = {m: i for i, m in enumerate(mois)}
        nouv = np.zeros((len(groupes), T))
        ouv = np.zeros((len(groupes), T))
        ann = np.zeros((len(groupes), T))
        for g, c, f, d in zip(r["g"], r["connue"], r["fin_vue"], r["debut_m"]):
            i = idx[g]
            if c in pos:
                nouv[i, pos[c]] += 1
            for t, m in enumerate(mois):
                if c <= m <= f:
                    ouv[i, t] += 1
                    if d > m:
                        ann[i, t] += 1
        cum = np.cumsum(nouv, axis=1)

        def passe(k):
            out = cum.copy()
            out[:, k:] -= cum[:, :-k]
            return out

        v = {f"it_{niveau}_nouv_3": passe(3), f"it_{niveau}_nouv_12": passe(12),
             f"it_{niveau}_ouvertes": ouv, f"it_{niveau}_annoncees": ann}
        df = pd.DataFrame({k: x.ravel() for k, x in v.items()})
        df[niveau] = np.repeat(groupes, T)
        df["mois"] = np.tile(mois, len(groupes))
        sortie.append(df.set_index([niveau, "mois"]))
    return sortie


VAR_IT = [f"it_{n}_{v}" for n in ("atc", "atc5") for v in ("nouv_3", "nouv_12", "ouvertes", "annoncees")]


def main():
    sig = m1.charger_signalements()
    bdpm = m1.variables_bdpm()
    panel = m1.construire_panel(sig, bdpm).dropna(subset=["cible"])
    atc = atc_par_molecule()
    panel["atc"] = panel["cle"].map(atc)
    panel["atc5"] = panel["atc"].str[:5]
    print(f"Molécules avec un code ATC : {panel.loc[panel['atc'].notna(), 'cle'].nunique()} sur "
          f"{panel['cle'].nunique()} ; lignes positives couvertes : {panel.loc[panel['cible'] == 1, 'atc'].notna().mean():.1%}")
    mois = pd.period_range("2019-01", "2025-12", freq="M")
    it7, it5 = variables_italie(mois)
    df = panel.join(it7, on=["atc", "mois"]).join(it5, on=["atc5", "mois"])
    for c in VAR_IT:
        df[c] = df[c].fillna(0)
    df = df[df["mois"] >= DEBUT_APP]

    # Est-ce que l'Italie précède la France ? Premier signalement français après 12 mois de calme
    calmes = df[(df["n_12"] == 0) & df["atc"].notna()]
    for col in ("it_atc_nouv_3", "it_atc_ouvertes"):
        avec = calmes[calmes[col] > 0]["cible"].mean()
        sans = calmes[calmes[col] == 0]["cible"].mean()
        print(f"Molécules calmes en France : signalement dans 3 mois = {avec:.1%} si {col} > 0, "
              f"{sans:.1%} sinon (x{avec / sans:.1f})")

    res = []
    for nom, var in (("Modèle 1 (même période)", m1.VARIABLES), ("Modèle 3 : + ruptures italiennes", m1.VARIABLES + VAR_IT)):
        r, mod = m2.entrainer_evaluer(df, var, nom)
        res.append(r)
    print()
    print(pd.DataFrame(res).round(3).to_string(index=False))
    imp = pd.Series(mod.booster_.feature_importance("gain"), index=m1.VARIABLES + VAR_IT)
    print("\nVariables les plus utiles, modèle 3 (gain) :")
    print((imp / imp.sum()).sort_values(ascending=False).round(3).head(12).to_string())


if __name__ == "__main__":
    main()
