"""Reconstitue l'historique des ruptures italiennes (AIFA) à partir des copies
archivées de la liste des médicaments en rupture (data/etranger/aifa/*.csv).
Chaque copie liste les ruptures ouvertes ce jour-là ; on les réunit.
Sortie : data/etranger/ruptures_italie.csv (aic, principe, atc, debut, vu_premiere, vu_derniere)."""
import csv
import gzip
import io
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
DOSSIER = RACINE / "data" / "etranger" / "aifa"

lignes = []
for f in sorted(DOSSIER.glob("*.csv")):
    brut = f.read_bytes()
    if brut[:2] == b"\x1f\x8b":
        brut = gzip.decompress(brut)
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        texte = brut.decode("cp1252", errors="replace")
    rows = list(csv.reader(io.StringIO(texte), delimiter=";"))
    try:
        i = next(k for k, r in enumerate(rows) if r and r[0].strip().lower().startswith("nome medicinale"))
    except StopIteration:
        print("ignoré (pas d'en-tête) :", f.name)
        continue
    entete = [h.strip().lower() for h in rows[i]]
    col = lambda mot: next((k for k, h in enumerate(entete) if h.startswith(mot)), None)
    c_aic, c_pa, c_deb, c_atc = col("codice aic"), col("principio attivo"), col("data inizio"), col("codice atc")
    jour = pd.Timestamp(f.name[:8])
    n = 0
    for r in rows[i + 1:]:
        if len(r) <= max(c_aic, c_pa, c_deb) or not r[c_aic].strip():
            continue
        lignes.append({"aic": r[c_aic].strip(), "principe": r[c_pa].strip().lower(),
                       "atc": r[c_atc].strip().upper() if c_atc is not None and len(r) > c_atc else "",
                       "debut": pd.to_datetime(r[c_deb].strip(), dayfirst=True, errors="coerce"), "copie": jour})
        n += 1
    print(f.name[:8], n, "ruptures ouvertes", "(ATC présent)" if c_atc is not None else "(sans ATC)")

d = pd.DataFrame(lignes).dropna(subset=["debut"])
# l'ATC manque dans certaines copies : on le reprend d'une autre copie du même produit
atc = d[d["atc"] != ""].groupby("aic")["atc"].agg(lambda x: x.mode().iat[0])
d["atc"] = d["aic"].map(atc).fillna(d["atc"])
# sinon, par le principe actif (ATC le plus fréquent pour ce principe dans les autres copies)
atc_pa = d[d["atc"] != ""].groupby("principe")["atc"].agg(lambda x: x.mode().iat[0])
vide = d["atc"] == ""
d.loc[vide, "atc"] = d.loc[vide, "principe"].map(atc_pa).fillna("")
r = d.groupby(["aic", "debut"]).agg(principe=("principe", "first"), atc=("atc", "first"),
                                    vu_premiere=("copie", "min"), vu_derniere=("copie", "max")).reset_index()
r.to_csv(RACINE / "data" / "etranger" / "ruptures_italie.csv", index=False)
print(f"\n{len(r)} ruptures italiennes distinctes ; début de {r['debut'].min().date()} à {r['debut'].max().date()} ;"
      f" ATC connu : {(r['atc'] != '').mean():.1%}")
print(r.groupby(r["debut"].dt.year).size().to_string())
