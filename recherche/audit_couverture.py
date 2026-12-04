"""L'ANSM signale-t-elle les pénuries visibles dans les ventes ? Et ses ruptures se voient-elles dans les ventes ?

Pénurie visible : ventes France (molécule + forme, toutes marques) sous la moitié du niveau attendu pendant 2 mois ou plus,
puis retour à plus de 80 % dans l'année. Niveau attendu : médiane des 12 mois d'avant, corrigée de la saison de l'année passée.
"""
import re

import numpy as np
import pandas as pd

import detecteur as D
import modele1 as m1
import modele6 as m6
import modele7 as m7

p, tous, _, v = m6.charger_produits()
compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code", "substance", "dosage", "ref", "nature", "lien"])
sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].agg(lambda x: "|".join(sorted(set(x))))
cle = tous["cis"].map(sa).fillna("").map(m6.cle_mol).fillna("?" + tous["cis"])
g = dict(zip(tous["cis"], cle + "/" + [D.forme(a, b) for a, b in zip(tous["forme"], tous["voie"])]))
mois = pd.period_range(v["mois"].min(), v["mois"].max(), freq="M")
w = v.groupby(["cis", "mois"])["boites"].sum().unstack().reindex(columns=mois.astype(str)).fillna(0).clip(lower=0)
B = w.groupby(w.index.map(g)).sum()
A, T = B.to_numpy(float), len(mois)

O, _ = m7.matrices_page(p)
dec = (mois[0] - m7.MP[0]).n
p["g"] = p["cis"].map(g)
pos = {k: i for i, k in enumerate(B.index)}
OG = np.full(A.shape, np.nan)
for k, ix in p.dropna(subset=["g"]).groupby("g").indices.items():
    if k in pos:
        for t in range(T):
            if 0 <= t + dec < O.shape[1] and not np.isnan(O[0, t + dec]):
                OG[pos[k], t] = O[ix, t + dec].mean()      # part des médicaments du groupe sur la liste

med = np.full(A.shape, np.nan)
for t in range(13, T):
    med[:, t] = np.median(A[:, t - 12:t], axis=1)
saison = np.ones(A.shape)
for t in range(25, T):
    saison[:, t] = np.clip(A[:, t - 12] / np.maximum(np.median(A[:, t - 24:t - 12], axis=1), 1), 0.5, 1.5)
r = A / np.maximum(med * saison, 1)
atc = p.groupby("g")["atc"].first()
epid = np.array([str(atc.get(k, "")).startswith(D.EPIDEMIES) for k in B.index])

ev = []
for i in np.where(~epid)[0]:
    t = 25
    while t < T - 12:
        if med[i, t] >= 1000 and r[i, t] < 0.5 and r[i, t + 1] < 0.5:
            niveau, fin = med[i, t], t + 1
            while fin < T - 1 and A[i, fin] < 0.5 * niveau:
                fin += 1
            if fin - t <= 12 and A[i, fin:fin + 4].max(initial=0) > 0.8 * niveau:
                ev.append((i, t, fin, niveau, A[i, t:fin].mean() / niveau))
            t = fin + 6
        else:
            t += 1
e = pd.DataFrame(ev, columns=["i", "debut", "fin", "niveau", "reste"])
e["groupe"] = B.index[e["i"]]
e["mois"] = mois[e["debut"]].astype(str)
e["duree"] = e["fin"] - e["debut"]
e = e[[not np.isnan(OG[i, t]) for i, t in zip(e["i"], e["debut"])]]
e["ansm"] = [np.nanmax(OG[i, max(0, a - 1):b + 2]) for i, a, b in zip(e["i"], e["debut"], e["fin"])]
hasard = np.nanmean(np.nanmax(np.stack([OG[:, 40 + k] for k in range(4)]), 0)[np.median(A[:, 30:], 1) >= 1000] > 0)
print(f"\npénuries visibles dans les ventes depuis avril 2021 : {len(e)} ; signalées par l'ANSM : {(e['ansm'] > 0).mean():.0%} "
      f"(au hasard : {hasard:.0%})")
pd.set_option("display.width", 200)
print(e.sort_values("niveau", ascending=False).head(45)[["groupe", "mois", "duree", "niveau", "reste", "ansm"]].round(2).to_string())

# sens inverse : une rupture de l'ANSM qui touche la plupart des marques se voit-elle ?
n = 0
vus = {s: 0 for s in (0.5, 0.7, 0.8)}
for i in range(len(B)):
    for t in range(27, T - 3):
        if OG[i, t] >= 0.5 and OG[i, t - 1] < 0.5 and med[i, t] >= 1000:
            n += 1
            m = np.nanmin(r[i, t - 2:t + 4])
            for s in vus:
                vus[s] += m < s
print(f"\nruptures ou tensions ANSM touchant au moins la moitié des marques : {n} ; ventes sous 50 % : {vus[0.5] / n:.0%}, sous 70 % : {vus[0.7] / n:.0%}, sous 80 % : {vus[0.8] / n:.0%}")

# vérification : la molécule ou une de ses marques apparaît-elle dans le texte de la liste pendant l'événement, même mal reliée ?
import ansm
copies = [(pd.Timestamp(x.stem), ansm.lire_copie(x)) for x in sorted(ansm.HISTORIQUE.glob("*.csv"))]
textes = [(j, [(s, m6.norme(n + " " + c)) for s, n, c in zip(t["statut"], t["nom"], t["cle"])]) for j, t in copies]
marques = tous.assign(g=tous["cis"].map(g)).dropna(subset=["g"]).groupby("g")["nom"].agg(
    lambda x: {m6.norme(n).split()[0] for n in x if len(m6.norme(n).split()[0]) > 3} - {"acide", "chlorure", "vitamine", "sodium", "solution"})
e["trouve"] = ""
for k, l in e.iterrows():
    a, b = mois[l["debut"]].start_time - pd.Timedelta(days=45), mois[l["fin"]].end_time + pd.Timedelta(days=45)
    mots = marques.get(l["groupe"], set()) | {w for w in re.findall(r"[a-z]+", l["groupe"].split("/")[0].split("+")[0]) if len(w) > 5}
    for j, lignes in textes:
        if a <= j <= b:
            x = [(s, n) for s, n in lignes if mots & set(n.split())]
            if x:
                e.at[k, "trouve"] = f"{x[0][0][:8]} {x[0][1][:60]}"
                break
print("\nMême recherche, dans le texte :", f"{(e['trouve'] != '').mean():.0%} des pénuries visibles ont au moins une ligne sur la molécule ou la marque")
print(e.sort_values("niveau", ascending=False)[["groupe", "mois", "duree", "ansm", "trouve"]].round(2).to_string())
e.to_csv(ansm.RACINE / "resultats" / "audit_couverture.csv", index=False)
