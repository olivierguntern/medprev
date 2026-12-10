"""Médicaments en rupture en ce moment dans les pays voisins.

Listes officielles, ramenées au code ATC de la molécule (7 signes), le même dans toute l'Europe.
Résultat : resultats/voisins.json {code ATC: {pays: nombre de boîtes différentes qui manquent}}.
Un pays en panne garde ses derniers chiffres pendant 10 jours.
"""
import csv
import io
import json
import time
import urllib.request

import pandas as pd

from chemins import RACINE

# Espagne : reproduction autorisée en citant la source et la date. Italie : CC-BY 4.0.
# Belgique : réutilisation libre, sans condition (réponse écrite de l'AFMPS du 7 décembre 2026).
# Allemagne : accord écrit du BfArM nécessaire, à ajouter ici une fois obtenu (docs/DONNEES.md).
AUTORISES = ("Belgique", "Espagne", "Italie")
SORTIE = RACINE / "resultats" / "voisins.json"
CACHE = RACINE / "data" / "etranger" / "atc_espagne.json"   # le code ATC n'est pas dans la liste espagnole
CIMA = "https://cima.aemps.es/cima/rest/"
SITES = {"Allemagne": "https://anwendungen.pharmnet-bund.de/lieferengpassmeldungen/public/csv",
         "Italie": "https://www.aifa.gov.it/documents/20142/847339/elenco_medicinali_carenti.csv",
         "Belgique": "https://pharmastatus.be/api/notifications/export/public?language=fr&usage=human"}


def lire(url):
    q = urllib.request.Request(url, headers={"User-Agent": "ruptures-medicaments/1.0"})
    return urllib.request.urlopen(q, timeout=120).read()


def texte(brut):
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252", "replace")


def en_cours(debut, fin):
    auj = pd.Timestamp.now().normalize()
    return (debut.isna() | (debut <= auj)) & (fin.isna() | (fin >= auj))


def allemagne():
    d = pd.read_csv(io.StringIO(texte(lire(SITES["Allemagne"]))), sep=";", dtype=str)
    j = lambda c: pd.to_datetime(d[c], format="%d.%m.%Y", errors="coerce")
    d = d[en_cours(j("Beginn"), j("Ende"))]
    return d.drop_duplicates(["Arzneimittlbezeichnung", "Atc Code"])["Atc Code"]


def italie():
    L = list(csv.reader(io.StringIO(texte(lire(SITES["Italie"]))), delimiter=";"))
    i = next(k for k, r in enumerate(L) if r and r[0].strip().lower().startswith("nome medicinale"))
    d = pd.DataFrame([r[:len(L[i])] for r in L[i + 1:] if len(r) >= len(L[i])], columns=[h.strip().lower() for h in L[i]])
    col = lambda m: next(c for c in d.columns if c.startswith(m))
    j = lambda m: pd.to_datetime(d[col(m)], format="%d/%m/%Y", errors="coerce")
    arret = d[col("motivazioni")].str.contains("definitiva", case=False)   # retiré de la vente pour de bon
    return d[~arret & en_cours(j("data inizio"), j("fine presunta"))].drop_duplicates(col("codice aic"))[col("codice atc")]


def belgique():
    d = pd.read_excel(io.BytesIO(lire(SITES["Belgique"])), dtype={"ATC": str})
    s = d["Statut de la notification"].astype(str)
    d = d[s.str.contains("indisponible|limit", case=False) & en_cours(pd.to_datetime(d["À partir de"], errors="coerce"),
                                                                     pd.to_datetime(d["Jusque"], errors="coerce"))]
    return d.drop_duplicates("Médicament")["ATC"]


def espagne():
    L, page = [], 1
    while True:
        r = json.loads(lire(f"{CIMA}psuministro?pagina={page}"))
        L += [x for x in r["resultados"] if x["activo"]]
        if page * r["tamanioPagina"] >= r["totalFilas"]:
            break
        page += 1
    memo = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    for x in L:
        if x["cn"] not in memo:
            m = json.loads(lire(f"{CIMA}medicamento?cn={x['cn']}") or b"{}")
            memo[x["cn"]] = next((a["codigo"] for a in m.get("atcs", []) if a["nivel"] == 5), "")
            time.sleep(0.1)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(memo))
    return pd.Series([memo[x["cn"]] for x in L if x["fini"] / 1000 <= time.time()])


def mettre_a_jour():
    """Problèmes rencontrés, en français."""
    avant = json.loads(SORTIE.read_text()) if SORTIE.exists() else {"lu": {}, "atc": {}}
    lu, compte, pb = {}, {}, []
    lecteurs = {"Allemagne": allemagne, "Belgique": belgique, "Espagne": espagne, "Italie": italie}
    for pays, f in ((p, lecteurs[p]) for p in AUTORISES):
        try:
            atc = f().astype(str).str.strip().str.upper().str.extract(r"^([A-Z]\d\d[A-Z]{2}\d\d)\b")[0].dropna()
            if len(atc) < 50:
                raise ValueError("liste presque vide, présentation changée ?")
            n, lu[pays] = atc.value_counts().to_dict(), time.time()
        except Exception as e:   # un pays en panne ne doit pas bloquer les autres
            pb.append(f"ruptures en {pays} : {e!r}")
            if time.time() - avant["lu"].get(pays, 0) > 10 * 86400:
                continue
            n, lu[pays] = {a: c[pays] for a, c in avant["atc"].items() if pays in c}, avant["lu"][pays]
        for a, k in n.items():
            compte.setdefault(a, {})[pays] = int(k)
    if lu:
        tmp = SORTIE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"lu": lu, "atc": compte}, ensure_ascii=False))
        tmp.replace(SORTIE)
    return pb


if __name__ == "__main__":
    print("\n".join(mettre_a_jour()) or "Listes des pays voisins à jour.")
