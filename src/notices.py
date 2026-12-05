"""Lit la fiche officielle de chaque médicament : son usage et les usines qui le fabriquent (data/notices.jsonl).

python src/notices.py   lit les fiches manquantes, quelques-unes par seconde ; peut être relancé sans refaire ce qui est fait.
"""
import concurrent.futures
import gzip
import html
import json
import re
import threading
import time
import urllib.error
import urllib.request

from chemins import RACINE
from usages import phrase

FICHIER = RACINE / "data" / "notices.jsonl"
PAGE = "https://base-donnees-publique.medicaments.gouv.fr/medicament/{}/extrait"
PAUSE = 0.4      # par fil ; 3 fils : environ 3 lectures par seconde
verrou = threading.Lock()


def texte(h):
    h = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.DOTALL)
    t = html.unescape(re.sub("<[^>]+>", " ", re.sub(r"</(p|li|h\d|div|tr)>|<br */?>", "\n", h)))
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\r\xa0]+", " ", t))


def fabricants(t):
    """Blocs d'adresse de la rubrique « Fabricant », séparés par « ou »."""
    m = re.findall(r"\nFabricants?\n(.*?)\n(?:Noms? du médicament dans|La dernière date|Autres\n|Haut de page)", t, re.DOTALL)
    if not m:
        return []
    blocs = re.split(r"\n(?:et ?/ ?)?(?:ou|et)(?: ?/ ?(?:ou|et))?\n", m[-1], flags=re.IGNORECASE)
    return [b.strip() for b in blocs if b.strip() and not re.match(r"\[|sans objet|conform", b.strip(), re.IGNORECASE)]


def telecharger(cis):
    q = urllib.request.Request(PAGE.format(cis), headers={"User-Agent": "ruptures-medicaments/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(q, timeout=40) as r:
        b = r.read()
    return (gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b).decode("utf-8", "replace")


def lues():
    if not FICHIER.exists():
        return {}
    out = {}
    for l in FICHIER.read_text(encoding="utf-8").split("\n"):   # pas splitlines : certaines notices contiennent d'autres fins de ligne
        try:
            x = json.loads(l)
            out[x["cis"]] = x
        except ValueError:   # dernière ligne coupée par un arrêt : la fiche sera relue
            continue
    return out


def collecter(cis):
    """Lit les fiches manquantes. S'arrête après trop d'échecs de suite : le site est en panne ou nous refuse."""
    faites, echecs = lues(), [0]

    def une(c):
        if echecs[0] > 20:
            return
        try:
            t = texte(telecharger(c))
            x = {"cis": c, "usage": phrase(t), "fab": fabricants(t)}
            echecs[0] = 0
        except urllib.error.HTTPError as e:
            if e.code != 404:
                echecs[0] += 1
                time.sleep(20)
                return
            x = {"cis": c, "usage": "", "fab": []}
        except OSError:
            echecs[0] += 1
            time.sleep(20)
            return
        with verrou, FICHIER.open("a", encoding="utf-8") as f:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
        time.sleep(PAUSE)

    reste = [c for c in cis if c not in faites]
    with concurrent.futures.ThreadPoolExecutor(3) as ex:
        list(ex.map(une, reste))
    return len(reste)


if __name__ == "__main__":
    import modele6
    p = modele6.charger_produits()[0]
    print("fiches à lire :", collecter(p["cis"].tolist()), "; lues :", len(lues()))
