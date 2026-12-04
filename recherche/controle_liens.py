"""Nos liens « ligne de l'ANSM -> médicament » sont-ils justes ? Corrigé : fichier officiel CIS_CIP_Dispo_Spec (codes exacts).

PYTHONPATH=src:recherche python recherche/controle_liens.py [0|1]   une moitié des lignes pour mettre au point, l'autre pour juger
"""
import sys
import zlib

import pandas as pd

import ansm
import liens
import modele6 as m6


def officiel():
    r = [l.split("\t") for l in ansm.CODES.read_bytes().decode("latin-1").splitlines() if l.strip()]
    d = pd.DataFrame([x[:8] for x in r], columns=["cis", "cip", "code", "statut", "debut", "maj", "remise", "lien"])
    d["page"] = d["lien"].str.strip().str.rsplit("/", n=1).str[-1]
    return d


def main():
    off, p = ansm.situation_officielle(age_max=10**9)[0], m6.charger_produits()[0]
    connus, c = set(p["cis"]), liens.Catalogue(p)
    moitie = sys.argv[1] if len(sys.argv) > 1 else ""
    tp = fp = fn = n = 0
    cas = []
    for r in off[off["cis"] != ""].itertuples():
        if moitie and str(zlib.crc32(r.nom.encode()) % 2) != moitie:
            continue
        n += 1
        a, b = {p["cis"].iat[i] for i in c.relier(r.nom, r.cle)}, {x.rstrip("*") for x in r.cis.split()} & connus
        tp, fp, fn = tp + len(a & b), fp + len(a - b), fn + len(b - a)
        if a != b:
            cas.append((len(a - b) + len(b - a), r.statut[:8], r.nom[:75], f"trouvés {len(a)}", f"officiels {len(b)}", f"communs {len(a & b)}"))
    print(f"lignes {n} ; justesse {tp / (tp + fp):.1%} (faux liens : {fp}) ; couverture {tp / (tp + fn):.1%} (oubliés : {fn}) ; lignes parfaites {1 - len(cas) / n:.0%}")
    for x in sorted(cas, reverse=True)[:28]:
        print(x)


if __name__ == "__main__":
    main()
