"""Audit de la liste publique de l'ANSM : avec combien de retard une pénurie y apparaît-elle ?

Début : « date de début » du fichier officiel CIS_CIP_Dispo_Spec, c'est-à-dire le début du statut (fiches créées depuis le 06/10/2023).
Publication : entre la dernière de nos copies où le médicament est absent et la date écrite sur la ligne à sa première apparition.
On ne garde que les médicaments jamais vus avant sur la liste (marque + molécule) et dont le statut n'a pas changé depuis.
"""
import numpy as np
import pandas as pd

import ansm
import modele6 as m6
from controle_liens import officiel

copies = [(pd.Timestamp(x.stem), ansm.lire_copie(x)) for x in sorted(ansm.HISTORIQUE.glob("*.csv"))]
d = officiel()
d["debut"] = pd.to_datetime(d["debut"], format="%d/%m/%Y", errors="coerce")
g = d.groupby("page").agg(debut=("debut", "min"), statut=("statut", "first"))


def marque(nom, cle):
    return (m6.norme(nom).split() or [""])[0], cle


vues, L = set(), []
for k, (jour, t) in enumerate(copies):
    nouvelles = set()
    for r in t.itertuples():
        m = marque(r.nom, r.cle)
        p = r.lien.rsplit("/", 1)[-1]
        if m not in vues and k and p in g.index and jour >= pd.Timestamp("2023-11-15") and g.at[p, "statut"][:5] == r.statut[:5]:
            L.append({"page": p, "statut": r.statut, "debut": g.at[p, "debut"], "absent_le": copies[k - 1][0], "vu_le": jour,
                      "date_ligne": pd.to_datetime(r.date, format="%d/%m/%Y", errors="coerce")})
        nouvelles.add(m)
    vues |= nouvelles
t = pd.DataFrame(L).drop_duplicates("page").dropna(subset=["debut", "date_ligne"])
t = t[t["statut"].str.startswith(("Rupture", "Tension"))]
t["publie_au_plus_tard"] = t[["date_ligne", "vu_le"]].min(axis=1)
t["min"] = (t["absent_le"] - t["debut"]).dt.days.clip(lower=0)
t["max"] = (t["publie_au_plus_tard"] - t["debut"]).dt.days
print("nouvelles pénuries mesurables :", len(t), "; publiées avant leur début :", int((t["max"] < 0).sum()))
for nom, c in (("au moins", "min"), ("au plus", "max")):
    print(f"retard {nom} (jours) :", t[c].quantile([.25, .5, .75, .9]).round(0).astype(int).to_dict())
for s in (0, 7, 14, 30, 60):
    print(f"  plus de {s:2} jours : sûr pour {np.mean(t['min'] > s):.0%}, possible pour {np.mean(t['max'] > s):.0%}")
print(t.sort_values("max").tail(10)[["page", "statut", "debut", "absent_le", "date_ligne"]].to_string())
t.to_csv(ansm.RACINE / "resultats" / "audit_ansm.csv", index=False)
