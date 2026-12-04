"""À quoi sert un médicament : phrase tirée telle quelle de la notice officielle (sans LLM)."""
import html
import json
import re
import urllib.request

from chemins import RACINE

CACHE = RACINE / "data" / "usages.json"
PAGE = "https://base-donnees-publique.medicaments.gouv.fr/medicament/{}/extrait"
FORT = re.compile(r"(est|sont) (principalement |aussi |également )?(indiqu|utilis|préconis)|pour traiter|"
                  r"(^|dans le |pour le )(traitement|prévention) (d|symptomatique|préventif|curatif)", re.I)
FAIBLE = re.compile(r"utilis|indiqu|traite|prévent|prévenir|soulag|permet|diagnosti|contraste", re.I)
# repli quand la notice n'est pas sur le site français : famille officielle (code ATC)
FAMILLES = {"A02": "acidité de l'estomac", "A10": "diabète", "B01": "prévention des caillots de sang", "B03": "anémie",
            "C01": "maladies du cœur", "C10": "cholestérol", "H03": "maladies de la thyroïde", "J01": "infections bactériennes",
            "J04": "tuberculose", "J05": "infections virales", "J07": "vaccin", "L01": "cancers", "L04": "greffes et maladies auto-immunes",
            "N03": "épilepsie", "N04": "maladie de Parkinson", "R03": "asthme et maladies des bronches", "S01": "maladies des yeux",
            "V08": "produit de contraste pour la radiologie"}


def lire(cis):
    q = urllib.request.Request(PAGE.format(cis), headers={"User-Agent": "ruptures-medicaments/1.0"})
    h = urllib.request.urlopen(q, timeout=20).read().decode("utf-8", "replace")
    t = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S)
    t = html.unescape(re.sub("<[^>]+>", " ", re.sub(r"</(p|li|h\d|div)>", "\n", t)))
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\r\xa0]+", " ", t))


def phrase(t):
    """Section « Indications » de la fiche, sinon paragraphe 4.1 du RCP."""
    for debut, fin in ((r"Indications thérapeutiques\nRedirection vers le haut de page\n", r"\nGroupe\(s\) générique"),
                       (r"\n4\.1\. ?Indications thérapeutiques\n(?!4\.2)(?:Redirection[^\n]*\n)?", r"\n4\.2\.")):
        m = re.search(debut + r"(.*?)" + fin, t, re.S)
        if not m or "Vous trouverez les indications" in m[1]:
            continue
        lignes = [l.strip() for l in m[1].split("\n") if len(l.strip()) > 8 and not re.match(
            r"Classe pharmaco|Redirection|\(?[A-Z] ?:|code ATC", l.strip())]
        lignes = [l for l in lignes if not l.endswith("?")]
        k = next((i for c in (FORT, FAIBLE) for i, l in enumerate(lignes) if c.search(l)), 0 if lignes else None)
        if k is None:
            continue
        # dans un paragraphe, partir de la première phrase qui parle d'usage
        ph = re.split(r"(?<=[.]) (?=[A-ZÉÀL])", lignes[k])
        j = next((i for c in (FORT, FAIBLE) for i, x in enumerate(ph) if c.search(x)), 0)
        s = ph[j] if not lignes[k].endswith(":") else " ".join(ph[j:])
        if s.endswith(":"):
            s += " " + " ; ".join(re.sub(r"^[·•\-o] *", "", l).rstrip(" ;,.") for l in lignes[k + 1:k + 4])
        s = re.sub(r"^[·•\-] *", "", s).strip(" ;")
        s = re.sub(r"^.{2,90}? (est|sont) (?=indiqu|utilis|préconis)", "", s)   # « X est indiqué dans » -> « Indiqué dans »
        s = s[:1].upper() + s[1:]
        return s if len(s) <= 170 else s[:170].rsplit(" ", 1)[0] + "…"
    return ""


def usage(cis, atc=""):
    return notice(cis) or FAMILLES.get(atc[:3], "")


def notice(cis):
    if not cis:
        return ""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if cis not in cache:
        try:
            cache[cis] = phrase(lire(cis))
        except OSError:
            return ""   # pas de réseau : on réessaiera la prochaine fois
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0))
    return cache[cis]
