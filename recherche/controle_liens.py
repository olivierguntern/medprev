"""Nos liens « ligne de l'ANSM -> médicament » sont-ils justes ? Corrigé : CIS_CIP_Dispo_Spec.txt (codes CIS officiels)."""
import sys
from pathlib import Path

import pandas as pd

import ansm
import modele6 as m6
import modele7 as m7

RACINE = Path(__file__).resolve().parents[1]


def officiel():
    b = (RACINE / "data/controle/dispo.txt").read_bytes()
    r = [l.split("\t") for l in b.decode("latin-1").splitlines() if l.strip()]
    d = pd.DataFrame([x[:8] for x in r], columns=["cis", "cip", "code", "statut", "debut", "maj", "remise", "lien"])
    d["page"] = d["lien"].str.rsplit("/", n=1).str[-1]
    return d


def main():
    off = ansm.situation_officielle(age_max=10**9)[0]
    d, p = officiel(), m6.charger_produits()[0]
    off["page"] = off["lien"].str.rsplit("/", n=1).str[-1]
    vrai = d.groupby("page")["cis"].agg(set)
    connus = set(p["cis"])
    print("statuts du fichier officiel :", d["statut"].value_counts().to_dict())
    print("lignes ANSM :", len(off), "; trouvées dans le fichier officiel :", off["page"].isin(vrai.index).sum())
    r = m7.relier(p, [(i, off.iloc[[i]]) for i in range(len(off))], ".")
    tp = fp = fn = 0
    cas = []
    for i, v in r:
        if off["page"].iat[i] not in vrai.index:
            continue
        a, b = set(p["cis"][v]), vrai[off["page"].iat[i]] & connus
        tp, fp, fn = tp + len(a & b), fp + len(a - b), fn + len(b - a)
        if a != b:
            cas.append((len(a - b) + len(b - a), off["statut"].iat[i][:8], off["nom"].iat[i][:60], len(a), len(b), len(a & b)))
    print(f"justesse {tp / (tp + fp):.1%} (faux liens : {fp}) ; couverture {tp / (tp + fn):.1%} (oubliés : {fn}) ; lignes parfaites {1 - len(cas) / len(r):.0%}")
    for c in sorted(cas, reverse=True)[:int(sys.argv[1]) if len(sys.argv) > 1 else 25]:
        print(c)


if __name__ == "__main__":
    main()
