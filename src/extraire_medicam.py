"""Extrait des fichiers Medic'AM semestriels (data/medicam/xls) le nombre de boîtes remboursées
par boîte (CIP13) et par mois, tous prescripteurs confondus.

python extraire_medicam.py             relit tous les semestres
python extraire_medicam.py 2026-07-a-12   ajoute ce semestre à ce qui existe déjà
Sortie : data/medicam/boites_mensuelles.csv.gz (cip13, produit, atc, classe_atc, mois, boites, base)."""
import re
import sys

import pandas as pd

from chemins import RACINE

MEDICAM = RACINE / "data" / "medicam"
SORTIE = MEDICAM / "boites_mensuelles.csv.gz"
CLES = ["cip13", "produit", "atc", "classe_atc", "mois"]

blocs = []
for f in sorted((MEDICAM / "xls").glob(f"{sys.argv[1] if len(sys.argv) > 1 else '*'}/*.xls")):
    xl = pd.ExcelFile(f)
    feuille = next(s for s in xl.sheet_names if s.lower().endswith("tous_presc"))
    df = pd.read_excel(f, sheet_name=feuille, dtype={"CIP13": str})
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    cols = [c for c in df.columns if c.startswith("Nombre de boites")]
    base = df[["CIP13", "PRODUIT", "Code ATC", "Classe ATC"]].rename(
        columns={"CIP13": "cip13", "PRODUIT": "produit", "Code ATC": "atc", "Classe ATC": "classe_atc"})
    for c in cols:
        mois = re.search(r"(\d{4}-\d{2})", c).group(1)
        b = base.copy()
        b["mois"] = mois
        b["boites"] = pd.to_numeric(df[c], errors="coerce").fillna(0)
        cb = next(x for x in df.columns if x.startswith("Base de remboursement") and mois in x)
        b["base"] = pd.to_numeric(df[cb], errors="coerce").fillna(0)
        blocs.append(b[b["boites"] != 0])
    print(f.parent.name, feuille, len(df), "boîtes,", len(cols), "mois")

tout = pd.concat(blocs, ignore_index=True).groupby(CLES, as_index=False)[["boites", "base"]].sum()
if len(sys.argv) > 1 and SORTIE.exists():
    avant = pd.read_csv(SORTIE, dtype={"cip13": str})
    tout = pd.concat([avant[~avant["mois"].isin(set(tout["mois"]))], tout], ignore_index=True)
tmp = SORTIE.with_name("nouveau.csv.gz")
tout.to_csv(tmp, index=False)
tmp.replace(SORTIE)
print("lignes :", len(tout), "| mois :", tout["mois"].min(), "->", tout["mois"].max(),
      "| CIP distincts :", tout["cip13"].nunique())
