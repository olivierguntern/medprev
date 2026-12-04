"""Liste publique des ruptures et tensions de l'ANSM, et prévisions du mois."""
import html
import re
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from chemins import RACINE
from modele6 import cle_mol, norme
from usages import usage

URL = "https://ansm.sante.fr/disponibilites-des-produits-de-sante/medicaments"
CODES_URL = "https://base-donnees-publique.medicaments.gouv.fr/download/file/CIS_CIP_Dispo_Spec.txt"
CODES = RACINE / "data" / "ansm" / "codes.txt"   # fichier officiel : page de l'ANSM -> codes exacts des médicaments
LECTURE = RACINE / "data" / "ansm" / "lecture.txt"
HISTORIQUE = RACINE / "data" / "ansm" / "historique"
RISQUES = RACINE / "resultats" / "risques.csv"
PARIS = ZoneInfo("Europe/Paris")
AGENT = "ruptures-medicaments/1.0"
SEUIL = 0.05   # risque à partir duquel une molécule est affichée « à risque » (environ 10 fois la moyenne)


def lire_risques():
    d = pd.read_csv(RISQUES, dtype={"cis": str}, keep_default_na=False)
    d["risque"] = pd.to_numeric(d["risque"])   # vide = déjà en rupture ou tension
    d["nom_n"] = d["nom"].map(norme)
    d["texte"] = (d["nom"] + " " + d["substance"]).map(norme)
    return d


def lire_page(h):
    """Page ANSM -> tableau statut, date, nom, molécule."""
    L = []
    for tr in re.findall(r'<tr class="product-item".*?</tr>', h, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", x))).strip()
             for x in re.findall(r"<td.*?</td>", tr, re.S)]
        nom = c[2].replace("[MAJ]", "").strip() if len(c) > 2 else ""
        # « nom – [molécule] » aujourd'hui, « nom (molécule) » avant 2023
        m = re.match(r"(.*?)\s*[–-]?\s*\[(.*?)\]", nom) or re.match(
            r"(.*?)\s*[–-]?\s*\(((?:[^()]|\([^()]*\))*)\)?\s*$", nom)
        if nom:   # avant 2023, souvent le nom seul, ou « Spécialités à base de X »
            base = re.match(r"Spécialités à base d[e'’]\s*([^\d,(]+)", nom)
            mol = m[2] if m and m[2] else base[1] if base else ""
            L.append({"statut": c[0], "date": c[1], "nom": m[1] if m and m[1] else nom, "cle": cle_mol(mol) or "",
                      "domaine": c[4] if len(c) > 4 else "", "lien": (re.findall(r'data-href="([^"]+)"', tr) or [""])[0]})
    return pd.DataFrame(L, columns=["statut", "date", "nom", "cle", "domaine", "lien"])


def lue_le():
    """Date de la dernière lecture réussie (la date du fichier ne vaut rien après un git clone)."""
    return datetime.fromisoformat(LECTURE.read_text().strip()) if LECTURE.exists() else datetime(2000, 1, 1, tzinfo=PARIS)


def lire_copie(f):
    t = pd.read_csv(f, keep_default_na=False, dtype=str)
    return t if "cis" in t else t.assign(cis="")


def lire_codes():
    """{page de l'ANSM: "cis cis*"}. Une étoile : seulement certaines boîtes de ce médicament."""
    if not CODES.exists():
        return {}
    out = {}
    for l in CODES.read_bytes().decode("latin-1").splitlines():
        c = l.split("\t")
        if len(c) >= 8 and re.fullmatch(r"\d{8}", c[0]):
            out.setdefault(c[7].strip().rsplit("/", 1)[-1], {})[c[0]] = bool(c[1].strip())
    return {k: " ".join(cis + "*" * boite for cis, boite in sorted(v.items())) for k, v in out.items()}


def codes_du_jour():
    try:
        q = urllib.request.Request(CODES_URL, headers={"User-Agent": AGENT})
        brut = urllib.request.urlopen(q, timeout=30).read()
        if brut.count(b"\n") > 200 and b"ansm.sante.fr" in brut:
            CODES.write_bytes(brut)
    except OSError:
        pass
    return lire_codes()


def situation_officielle(age_max=6 * 3600):
    """Liste ANSM des ruptures et tensions, et True si elle est à jour."""
    auj = datetime.now(PARIS)
    frais = (auj - lue_le()).total_seconds() < age_max
    if not frais:
        try:
            q = urllib.request.Request(URL, headers={"User-Agent": AGENT})
            t = lire_page(urllib.request.urlopen(q, timeout=30).read().decode("utf-8", errors="replace"))
            if len(t) > 100:   # sinon : page d'erreur ou page modifiée
                # une copie par jour : l'ANSM ne publie l'historique que l'année suivante
                HISTORIQUE.mkdir(parents=True, exist_ok=True)
                codes = codes_du_jour()
                t["cis"] = [codes.get(x.rsplit("/", 1)[-1], "") for x in t["lien"]]
                t.to_csv(HISTORIQUE / f"{auj:%Y-%m-%d}.csv", index=False)
                LECTURE.write_text(auj.isoformat(timespec="seconds"))
                frais = True
        except OSError:
            pass
    copies = sorted(HISTORIQUE.glob("*.csv"))
    return lire_copie(copies[-1]) if copies else lire_page("").assign(cis=""), frais


def avec_usage(d, off, textes):
    """Ajoute à chaque ligne « statut : nom » à quoi sert le médicament."""
    out = []
    for t in textes:
        nom = t.split(" : ", 1)[-1]
        l = off[off["nom"] == nom]
        cle, domaine = (l["cle"].iat[0], l["domaine"].iat[0]) if len(l) else ("", "")
        c = d[d["nom_n"].str.split().str[0] == norme(nom).split()[0]] if norme(nom) else d.iloc[:0]
        c = pd.concat([c[c["cle"] == cle], d[d["cle"] == cle], c] if cle else [c])["cis"].drop_duplicates()
        atc = next((a for a in d[d["cis"].isin(c)]["atc"] if a), "")
        u = next((x for x in map(usage, c.head(3)) if x), "") or usage("", atc) or domaine.lower()
        out.append(t + (f"\n   Usage : {u}" if u else ""))
    return out
