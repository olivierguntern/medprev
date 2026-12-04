"""Liste des pharmacies de France (data/pharmacies.json) : fichier officiel FINESS.

Les sites web et les horaires viennent d'OpenStreetMap (ODbL).
"""
import json
import re
import time
import urllib.parse
import urllib.request

from chemins import RACINE

SORTIE = RACINE / "data" / "pharmacies.json"
FINESS = "https://www.data.gouv.fr/api/1/datasets/finess-extraction-du-fichier-des-etablissements/"
OVERPASS = "https://overpass-api.de/api/interpreter"
REQUETE = '[out:json][timeout:250];area["ISO3166-1"="FR"][admin_level=2]->.f;nwr[amenity=pharmacy](area.f);out tags;'
ATTENTE = 60
VOIES = {"R": "rue", "AV": "avenue", "BD": "boulevard", "PL": "place", "RTE": "route", "CHE": "chemin", "IMP": "impasse",
         "ALL": "allée", "CRS": "cours", "QU": "quai", "SQ": "square", "FG": "faubourg", "CCAL": "centre commercial"}
JOURS = {"Mo": "lun", "Tu": "mar", "We": "mer", "Th": "jeu", "Fr": "ven", "Sa": "sam", "Su": "dim", "PH": "jours fériés",
         "SH": "vacances scolaires", "off": "fermé", "closed": "fermé"}

# registre officiel en retard ou site inconnu ; clé : numéro de téléphone
CORRECTIONS = {"0562623010": {"n": "Pharmacie Fabre", "w": "https://www.pharmaciedesamatan.fr/",
                              "h": "lun 09:00-19:30; mar-ven 09:00-12:30,15:00-19:30; sam 09:00-12:30"}}


def lire(url, donnees=None):
    q = urllib.request.Request(url, donnees, {"User-Agent": "ruptures-medicaments/1.0"})
    return urllib.request.urlopen(q, timeout=300).read()


def web_de(t):
    w = (t.get("website") or t.get("contact:website") or t.get("url") or "").split(";")[0].strip()
    return w if w.startswith(("http://", "https://")) else "https://" + w if re.fullmatch(r"(www\.)?[\w-]+\.\w{2,}(/\S*)?", w) else ""


def horaires(h):
    return re.sub(r"\b(Mo|Tu|We|Th|Fr|Sa|Su|PH|SH|off|closed)\b", lambda m: JOURS[m[1]], h)[:200]


def telephone(t):
    n = re.sub(r"\D", "", re.split("[;,/]", t.get("phone") or t.get("contact:phone") or "")[0])
    return "0" + n[-9:] if len(n) >= 9 else ""


def construire(finess, osm):
    tags = {}
    for e in osm:
        t = e["tags"]
        tags[t.get("ref:FR:FINESS", "").strip()] = t
    lignes = {}
    for l in finess.splitlines():
        c = l.split(";")
        if c[0] == "structureet" and c[18] == "620":
            t = tags.get(c[1], {})
            rue = " ".join(x for x in (c[7], VOIES.get(c[8], c[8].lower()), c[9].title()) if x) or c[11].title()
            lignes[c[1]] = {"n": (t.get("name") or c[4] or c[3]).strip().title() if not t.get("name") else t["name"].strip(),
                            "a": rue, "v": re.sub(r" CEDEX.*", "", c[15]).strip(), "t": re.sub(r"\D", "", c[16]),
                            "w": web_de(t), "h": horaires(t.get("opening_hours", ""))}
        elif c[0] == "geolocalisation" and c[1] in lignes and c[2] and c[3]:
            lignes[c[1]] |= {"x": round(float(c[2]) / 1000, 1), "y": round(float(c[3]) / 1000, 1)}   # en km
    par_tel = {telephone(e["tags"]): web_de(e["tags"]) for e in osm if web_de(e["tags"])}
    for x in lignes.values():
        x["w"] = x["w"] or par_tel.get(x["t"] or "-", "")
    return list(lignes.values())


def mettre_a_jour():
    r = next(r for r in json.loads(lire(FINESS))["resources"] if "cs1100507-stock" in r["url"] and r["url"].endswith(".csv"))
    for essai in range(6):   # serveur bénévole, souvent saturé quelques minutes
        try:
            osm = json.loads(lire(OVERPASS, urllib.parse.urlencode({"data": REQUETE}).encode()))["elements"]
            break
        except OSError:
            if essai == 5:
                raise
            time.sleep(ATTENTE)
    ecrire(construire(lire(r["url"]).decode("utf-8"), osm))


def ecrire(l):
    if len(l) < 15000:
        raise ValueError(f"liste incomplète ({len(l)} pharmacies)")
    l = [x | CORRECTIONS.get(x["t"], {}) for x in l]
    SORTIE.parent.mkdir(exist_ok=True)
    tmp = SORTIE.with_suffix(".tmp")
    tmp.write_text("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in l) + "\n]\n")
    tmp.replace(SORTIE)
