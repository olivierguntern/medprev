"""Le détecteur de chutes de ventes, rejoué chaque mois depuis 2022 : combien de ses alertes étaient des pénuries passagères ?

Pénurie passagère : les ventes du groupe repassent au-dessus de 80 % de leur niveau d'avant dans les 12 mois.
Sinon : arrêt définitif, remplacement par une autre boîte, déremboursement ou baisse durable.
"""
import pandas as pd

import detecteur as D
import modele1 as m1
import modele6 as m6

p, tous, _, v = m6.charger_produits()
compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code", "substance", "dosage", "ref", "nature", "lien"])
sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].agg(lambda x: "|".join(sorted(set(x))))
cle = tous["cis"].map(sa).fillna("").map(m6.cle_mol).map(m6.retenue).fillna("?" + tous["cis"])
g = dict(zip(tous["cis"], cle + "/" + [D.forme(a, b) for a, b in zip(tous["forme"], tous["voie"])]))
cip = m1.lire_bdpm("CIS_CIP_bdpm.txt", ["cis", "cip7", "lib", "st", "etat", "date", "cip13", "agr", "taux"] + list("abcd"))
cip["g"] = cip["cis"].map(g)
mois = pd.period_range(v["mois"].min(), v["mois"].max(), freq="M").astype(str)
w = v.groupby(["cis", "mois"])["boites"].sum().unstack().reindex(columns=mois).fillna(0).clip(lower=0)
B = w.groupby(w.index.map(g)).sum()
atc = p.groupby(p["cis"].map(g))["atc"].first()
L = []
for fin in range(len(mois) - 13, 41, -1):           # alerte au mois « fin », suivie pendant 12 mois
    bas = D.effondrements(w.iloc[:, :fin + 1], g)
    if bas.empty:
        continue
    f = pd.Period(mois[fin], "M").end_time
    par_boite = v[v["mois"].isin(mois[fin - 14:fin - 2])].groupby("cip13")["boites"].sum()
    for k, r in bas.iterrows():
        c = cip[cip["g"] == k]
        if str(atc.get(k, "")).startswith(D.EPIDEMIES) or D.explication(par_boite.reindex(c["cip13"]).dropna(), c, f):
            continue
        apres = B.loc[k].iloc[fin + 1:fin + 13].to_numpy()
        L.append({"groupe": k, "mois": mois[fin], "avant": r["avant"], "retour": bool((apres > 0.8 * r["avant"]).any())})
d = pd.DataFrame(L).sort_values("mois").drop_duplicates("groupe")     # une alerte par groupe : la première
print(f"alertes (premières par groupe) : {len(d)} ; revenues à la normale dans l'année : {d['retour'].mean():.0%}")
print(d.groupby(d["mois"].str[:4])["retour"].agg(["size", "mean"]).round(2).to_string())
print(d.sort_values("avant", ascending=False).head(25).to_string(index=False))
