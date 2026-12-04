"""Quels indicateurs s'allument avant un signalement de rupture, et combien de mois avant ?

Médicaments sans signalement depuis 12 mois. Pour chaque indicateur observé au mois t :
risque quand il est allumé / risque attendu pour des médicaments comparables (même année,
même statut MITM, générique ou non). 1,0 = aucun effet. « années » = effet > 1,1 chaque année ?
"""
import numpy as np
import pandas as pd

import modele1 as m1
import modele3 as m3
import modele5 as m5
import modele6 as m6

T, MOIS = m6.T, m6.MOIS
FENETRES = {"1-3 mois": (1, 3), "4-6 mois": (4, 6), "7-9 mois": (7, 9), "12-14 mois": (12, 14)}


def temps_reel(a):
    """construire(retard=12) donne les ventes jusqu'à t+6 ; on revient à t."""
    r = np.full_like(a, np.nan)
    r[:, 6:] = a[:, :-6]
    return r


def prix_et_vendeurs(p, cip2cis):
    b = pd.read_csv(m1.RACINE / "data/medicam/boites_mensuelles.csv.gz", dtype={"cip13": str},
                    usecols=["cip13", "mois", "boites", "base"])
    b = b[(b["boites"] >= 20) & (b["base"] > 0)]
    b["cis"] = b["cip13"].map(cip2cis)
    g = b.dropna(subset=["cis"])
    g = g.assign(lp=np.log(g["base"] / g["boites"])).pivot_table(index="cip13", columns="mois", values="lp")
    g.columns = pd.PeriodIndex(g.columns, freq="M")
    g = g.reindex(columns=pd.period_range("2018-07", "2025-12", freq="M"))
    d = (g - g.shift(12, axis=1)).groupby(g.index.map(cip2cis)).mean()
    prix = d.reindex(index=p["cis"], columns=MOIS).to_numpy()
    w = b.dropna(subset=["cis"]).groupby(["cis", "mois"])["boites"].sum().unstack()
    w.columns = pd.PeriodIndex(w.columns, freq="M")
    vend = (w.reindex(index=p["cis"], columns=MOIS).fillna(0).to_numpy() > 0).astype(np.float32)
    n = m6.par_groupe(vend, p["cle"])
    perte = np.zeros_like(n)
    perte[:, 12:] = n[:, 12:] - n[:, :-12]
    return prix, perte


def main():
    p, tous, cip2cis, ventes = m6.charger_produits()
    M = m6.matrice_signalements(p, tous, cip2cis)
    x = m6.construire(p, M, ventes, 12)
    v_an, v_rec = temps_reel(x["v_an"]), temps_reel(x["v_recent"])
    prix, perte = prix_et_vendeurs(p, cip2cis)

    it7 = m3.variables_italie(list(MOIS))[0]["it_atc_nouv_3"].unstack().reindex(columns=MOIS)
    italie = it7.reindex(p["atc"]).to_numpy()
    cep = m5.variables_cep(MOIS)
    rac = [[r for r in m5.cle_fr_vers_racines(k) if r in cep] for k in p["cle"]]
    vide = np.full(T, np.nan)
    retrait = np.array([cep[r[0]][:, 3] if r else vide for r in rac])
    asie = np.array([cep[r[0]][:, 1] if r else vide for r in rac])

    ind = {
        "autre marque de la même molécule signalée (3 mois)": (x["mol_3"] > 0, x["n_produits"] > 1),
        "au moins 1/3 des marques de la molécule signalées (1 an)": (x["mol_part_12"] >= 1 / 3, x["n_produits"] > 2),
        "remplaçant signalé (3 mois)": (x["sub5_3"] > 0, x["homologue5"] > 0),
        "au moins 1/4 des remplaçants signalés (3 mois)": (x["sub5_3"] >= .25, x["homologue5"] > 0),
        "laboratoire : plus de 0,3 signalement par produit (3 mois)": (x["lab_3"] > .3, np.ones_like(M, bool)),
        "ventes du médicament en chute de 30 % (3 mois)": (v_rec < np.log(.7), np.isfinite(v_rec)),
        "ventes du médicament en hausse de 30 % (3 mois)": (v_rec > np.log(1.3), np.isfinite(v_rec)),
        "ventes en hausse de 30 % sur un an": (v_an > np.log(1.3), np.isfinite(v_an)),
        "un vendeur de la molécule a disparu en un an": (perte < 0, x["n_produits"] > 1),
        "prix en baisse de plus de 5 % sur un an": (prix < -.05, np.isfinite(prix)),
        "rupture en Italie, même molécule (3 mois)": (italie > 0, np.isfinite(italie)),
        "certificat d'usine retiré (1 an)": (retrait > 0, np.isfinite(retrait)),
        "plus de 75 % des usines en Inde/Chine": (asie > .75, np.isfinite(asie)),
        "signalé il y a 12 à 24 mois": (x["s_24"] > 0, np.ones_like(M, bool)),
    }
    deb = p["date_amm"].dt.to_period("M").map(lambda m: -999 if pd.isna(m) else (m - MOIS[0]).n).to_numpy()[:, None]
    t = np.arange(T)[None, :]
    base = (x["s_12"] == 0) & (deb <= t) & (t >= m6.rang("2022-01"))
    an = np.repeat(np.array([m.year for m in MOIS])[None, :], len(p), 0)
    strate = an * 4 + x["mitm"].astype(int) * 2 + x["generique"].astype(int)

    res = []
    for nom, (on, connu) in ind.items():
        l = {"indicateur": nom}
        for f, (a, b) in FENETRES.items():
            y = np.zeros_like(M, bool)
            for k in range(a, b + 1):
                y[:, :T - k] |= M[:, k:] > 0
            ok = base & connu & (t <= T - 1 - b)
            d = pd.DataFrame({"on": np.asarray(on)[ok], "y": y[ok], "s": strate[ok], "an": an[ok]})
            off = d[~d["on"]].groupby("s")["y"].mean()
            o = d[d["on"]]
            att = o["s"].map(off)
            l[f] = o["y"].sum() / att.sum() if att.sum() else np.nan
            if f == "1-3 mois":
                l["allumé"] = len(o) / max(len(d), 1)
                l["risque"] = o["y"].mean()
                par = o.assign(att=att).groupby("an")[["y", "att"]].sum()
                l["chaque année"] = "oui" if (par["y"] / par["att"] > 1.1).all() else "non"
        res.append(l)
    r = pd.DataFrame(res).sort_values("1-3 mois", ascending=False)
    r.to_csv(m1.SORTIE / "indicateurs.csv", index=False)
    print(r.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
