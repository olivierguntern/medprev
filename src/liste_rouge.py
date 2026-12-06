"""Liste rouge de la FDA (alerte à l'importation 66-40) : usines dont les médicaments sont bloqués à la frontière américaine
parce qu'elles ne respectent pas les bonnes pratiques de fabrication.

Notée dans le journal des signaux pour vérifier avec le temps si une usine bloquée annonce une rupture en France. Mesure du
6 décembre 2026 (recherche/usines.py) : deux usines indiennes bloquées ont précédé une pénurie de toute la molécule en France
(sertraline en 2025, quétiapine en 2026), mais deux cas ne prouvent rien.
Lue une fois par jour au plus (page d'environ 2 Mo). Fichier : resultats/liste_rouge.json.
"""
import json
import re
import unicodedata
import urllib.request
from datetime import datetime

from chemins import RACINE

URL = "https://www.accessdata.fda.gov/cms_ia/importalert_189.html"
SORTIE = RACINE / "resultats" / "liste_rouge.json"
PAYS = {"india": "IN", "china": "CN", "spain": "ES", "italy": "IT", "germany": "DE", "france": "FR", "portugal": "PT", "poland": "PL",
        "netherlands": "NL", "hungary": "HU", "slovenia": "SI", "czech republic": "CZ", "czechia": "CZ", "korea, republic of": "KR",
        "republic of korea": "KR", "korea (the republic of)": "KR", "korea": "KR", "taiwan": "TW", "taiwan, province of china": "TW",
        "japan": "JP", "united states": "US", "canada": "CA", "switzerland": "CH", "israel": "IL", "turkey": "TR", "turkiye": "TR",
        "mexico": "MX", "brazil": "BR", "argentina": "AR", "pakistan": "PK", "bangladesh": "BD", "united kingdom": "GB", "ireland": "IE",
        "belgium": "BE", "austria": "AT", "greece": "GR", "malta": "MT", "cyprus": "CY", "croatia": "HR", "romania": "RO", "bulgaria": "BG",
        "denmark": "DK", "sweden": "SE", "finland": "FI", "slovakia": "SK", "lithuania": "LT", "latvia": "LV", "estonia": "EE",
        "jordan": "JO", "egypt": "EG", "vietnam": "VN", "viet nam": "VN", "singapore": "SG", "thailand": "TH", "indonesia": "ID",
        "malaysia": "MY", "south africa": "ZA", "ukraine": "UA", "russian federation": "RU", "belarus": "BY", "armenia": "AM",
        "georgia": "GE", "iran": "IR", "saudi arabia": "SA", "hong kong": "HK", "sri lanka": "LK", "aruba": "AW",
        "dominican republic": "DO", "colombia": "CO", "chile": "CL", "peru": "PE", "australia": "AU", "new zealand": "NZ"}


def simple(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def lire(h):
    """Usines d'une copie de la page : nom, adresse, code du pays, date d'ajout (première date publiée de ses produits)."""
    out = []
    for b in re.split(r'<div class="div-info">', h)[1:]:
        nom = re.search(r'div-name floatleft">\s*(.*?)\s*</div>', b, re.S)
        adr = re.search(r'<div class="clear">(.*?)</div>', b, re.S)
        dates = [datetime.strptime(d, "%m/%d/%Y").date() for d in re.findall(r"Date Published\s*:\s*(\d\d/\d\d/\d{4})", b)]
        a = re.sub(r"\s+", " ", simple(adr.group(1))).strip(" ,") if adr else ""
        pays = max((k for k in PAYS if a.endswith(k)), key=len, default=None)
        if nom and dates:
            out.append({"usine": re.sub(r"\s+", " ", nom.group(1)).strip(), "adresse": a, "code_pays": PAYS.get(pays, "?"),
                        "date": min(dates).isoformat()})
    return out


def cle(u):
    return re.sub(r"[^a-z0-9]", "", simple(u["usine"])) + "|" + u["code_pays"]


def mettre_a_jour(maintenant=None):
    """Relit la page si la dernière lecture date de plus de 20 heures. Rend la liste des problèmes."""
    maintenant = maintenant or datetime.now().astimezone()
    try:
        if (maintenant - datetime.fromisoformat(json.loads(SORTIE.read_text(encoding="utf-8"))["lu"])).total_seconds() < 20 * 3600:
            return []
    except (OSError, ValueError, KeyError):
        pass
    try:
        q = urllib.request.Request(URL, headers={"User-Agent": "ruptures-medicaments/1.0"})
        usines = lire(urllib.request.urlopen(q, timeout=120).read().decode("utf-8", "replace"))
    except (OSError, ValueError) as e:
        return [f"liste rouge de la FDA, {e}"]
    if len(usines) < 50:   # page changée ou incomplète : on garde la lecture précédente
        return [f"liste rouge de la FDA, {len(usines)} usines lues seulement"]
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps({"lu": maintenant.isoformat(timespec="seconds"), "usines": {cle(u): u for u in usines}},
                       ensure_ascii=False, sort_keys=True, indent=0)
    SORTIE.write_text(texte + "\n", encoding="utf-8")
    return []
