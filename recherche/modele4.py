"""Modèle 4 : le modèle 1 + le prix français des boîtes (Medic'AM).

Hypothèse : quand la France paie peu ou baisse ses prix, les fabricants servent
d'abord les pays qui paient mieux, et la France manque plus souvent.
Pour chaque boîte (CIP), prix = base de remboursement / nombre de boîtes ;
on suit son évolution sur 12 et 24 mois, puis on fait la moyenne par molécule,
pondérée par les volumes.
"""
import numpy as np
import pandas as pd

import modele1 as m1
import modele2 as m2

RACINE = m1.RACINE


def variables_prix(decalage):
    b = pd.read_csv(RACINE / "data" / "medicam" / "boites_mensuelles.csv.gz", dtype={"cip13": str})
    b = b[(b["boites"] >= 20) & (b["base"] > 0)]
    corr = m2.correspondance_cip()
    b["cle"] = b["cip13"].map(corr)
    manque = b["cle"].isna()
    b.loc[manque, "cle"] = b.loc[manque, "classe_atc"].map(m1.cle_dci)
    b = b.dropna(subset=["cle"])
    b["mois"] = pd.PeriodIndex(b["mois"], freq="M")
    b["lp"] = np.log(b["base"] / b["boites"])
    mois = pd.period_range("2018-07", "2025-12", freq="M")
    lp = b.pivot_table(index="cip13", columns="mois", values="lp", aggfunc="mean").reindex(columns=mois)
    vol = b.pivot_table(index="cip13", columns="mois", values="boites", aggfunc="sum").reindex(columns=mois)
    cle = b.groupby("cip13")["cle"].first()

    def par_molecule(delta, nom):
        w = vol.where(delta.notna())
        num = (delta * w).groupby(cle).sum(min_count=1)
        den = w.groupby(cle).sum(min_count=1)
        return (num / den).rename_axis(index="cle")

    d12 = lp - lp.shift(12, axis=1)
    d24 = lp - lp.shift(24, axis=1)
    baisse = (d12 < -0.05).astype(float).where(d12.notna())
    v = {
        "prix_evol_12m": par_molecule(d12, "d12"),
        "prix_evol_24m": par_molecule(d24, "d24"),
        "prix_part_baisse_12m": par_molecule(baisse, "baisse"),
        # prix moyen d'une boîte de la molécule (log), pondéré par les volumes
        "prix_niveau": par_molecule(lp, "niveau"),
    }
    sortie = []
    for nom, df in v.items():
        s = df.shift(decalage, axis=1).stack(future_stack=True).rename(nom)
        sortie.append(s)
    out = pd.concat(sortie, axis=1)
    out.index.names = ["cle", "mois"]
    return out


VAR_PRIX = ["prix_evol_12m", "prix_evol_24m", "prix_part_baisse_12m", "prix_niveau"]


def main():
    sig = m1.charger_signalements()
    bdpm = m1.variables_bdpm()
    panel = m1.construire_panel(sig, bdpm).dropna(subset=["cible"])
    res = [m2.entrainer_evaluer(panel, m1.VARIABLES, "Modèle 1 (sans prix)")[0]]
    for dec in (0, 6):
        df = panel.join(variables_prix(dec), on=["cle", "mois"])
        if dec == 0:
            calmes = df[(df["n_12"] == 0) & df["prix_evol_12m"].notna()]
            for seuil in (-0.05, -0.10):
                a = calmes[calmes["prix_evol_12m"] < seuil]["cible"].mean()
                s = calmes[calmes["prix_evol_12m"] >= seuil]["cible"].mean()
                print(f"Molécules calmes : signalement dans 3 mois = {a:.1%} si le prix a baissé de plus de "
                      f"{-seuil:.0%} sur un an, {s:.1%} sinon (x{a / s:.1f})")
        r, mod = m2.entrainer_evaluer(df, m1.VARIABLES + VAR_PRIX, f"Modèle 4 : + prix, décalé de {dec} mois")
        res.append(r)
    print()
    print(pd.DataFrame(res).round(3).to_string(index=False))
    imp = pd.Series(mod.booster_.feature_importance("gain"), index=m1.VARIABLES + VAR_PRIX)
    print("\nPart des variables de prix dans le gain :", round(imp[VAR_PRIX].sum() / imp.sum(), 3))


if __name__ == "__main__":
    main()
