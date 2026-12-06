"""Alerte épidémie : les syndromes grippaux (grippe, Covid et autres virus respiratoires) progressent vite en France.

Source : réseau Sentinelles (Inserm, Sorbonne Université, https://www.sentiweb.fr), cas vus en médecine générale chaque
semaine pour 100 000 habitants, depuis 1984. Publié environ une semaine après la fin de la semaine.

Mesure (recherche/epidemies.py, 6 décembre 2026) : les mois où les syndromes grippaux montent de moitié par rapport au mois
d'avant, en restant au-dessus de leur niveau habituel (médiane des mois depuis 1984), 1 médicament respiratoire sur 20 est
entré sur la liste de l'ANSM dans les 3 mois suivants, contre 1 sur 90 les autres mois (2021 à 2026, 16 mois de hausse).
Pour les autres médicaments, presque aucun écart : 1 sur 126 contre 1 sur 144.
Au jour le jour, le mois est remplacé par les 4 dernières semaines publiées, comparées aux 4 précédentes.
"""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import date, datetime

import pandas as pd

from chemins import RACINE

URL = "https://www.sentiweb.fr/api/v1/datasets/rest/incidence?indicator=3&geo=PAY&span=all"
SORTIE = RACINE / "resultats" / "epidemie.json"
HAUSSE = 1.5   # les 4 dernières semaines valent au moins 1,5 fois les 4 précédentes
VIEILLE = 21   # jours depuis le lundi de la dernière semaine publiée : au-delà, plus d'alerte
SUR_N = {"hausse": 20, "sinon": 90}   # 1 médicament respiratoire sur N entre sur la liste dans les 3 mois
FOIS = 4   # à mois égal, comparé aux autres médicaments : x3,9 (marge 2,0 à 6,9)
# médicaments demandés pendant ces épidémies, choisis d'après leur usage et non d'après les données (codes ATC)
RESPIRATOIRE = ["J01CA", "J01CE", "J01CR", "J01DB", "J01DC", "J01DD", "J01FA", "J01FF", "J01FG", "J01MA12", "J01MA14",   # antibiotiques
                "J05AH",   # oseltamivir (Tamiflu)
                "N02BE01", "N02BE51", "N02BE71", "M01AE01", "M01AE51",   # paracétamol, ibuprofène
                "R03AC02", "R03AC03", "R05",   # salbutamol, terbutaline, toux
                "H02AB01", "H02AB02", "H02AB06", "H02AB07"]   # cortisone par la bouche
_RESPIRATOIRE = re.compile("|".join(map(re.escape, RESPIRATOIRE)))


def expose(atc):
    """Vrai pour un médicament de ce groupe (code ATC complet)."""
    return isinstance(atc, str) and bool(_RESPIRATOIRE.match(atc))


def semaines(brut):
    """Réponse de Sentinelles -> série hebdomadaire : lundi de la semaine -> cas pour 100 000 habitants."""
    d = json.loads(brut)["data"]
    s = pd.Series({date.fromisocalendar(x["week"] // 100, x["week"] % 100, 1): x["inc100"] for x in d if x.get("inc100") is not None},
                  dtype=float)
    return s.sort_index()


def etat(s):
    """Hausse rapide : 4 dernières semaines >= 1,5 fois les 4 précédentes, et au-dessus du niveau habituel."""
    s = s.dropna()
    mois = s.groupby(pd.PeriodIndex(pd.to_datetime(s.index), freq="M")).mean()
    habituel = float(mois.median())
    recent, avant = float(s.iloc[-4:].mean()), float(s.iloc[-8:-4].mean())
    return {"hausse": bool(avant > 0 and recent / avant >= HAUSSE and recent >= habituel), "semaine": s.index[-1].isoformat(),
            "recent": round(recent), "avant": round(avant), "habituel": round(habituel)}


def mettre_a_jour():
    """Lit Sentinelles et garde l'état ; si le site ne répond pas, l'état précédent reste. Rend la liste des problèmes."""
    q = urllib.request.Request(URL, headers={"User-Agent": "ruptures-medicaments/1.0", "Accept": "*/*"})
    for essai in range(2):
        try:
            e = etat(semaines(urllib.request.urlopen(q, timeout=60).read()))
            break
        except urllib.error.HTTPError as x:   # 429 : trop de demandes, on réessaie une fois
            if x.code != 429 or essai:
                return [f"Sentinelles, {x}"]
            time.sleep(20)
        except (OSError, ValueError, KeyError, IndexError) as x:
            return [f"Sentinelles, {x}"]
    e["lu"] = datetime.now().astimezone().isoformat(timespec="seconds")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(e, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return []


def alerte(aujourdhui=None):
    """Ce que le site affiche, ou None : hausse rapide d'après une semaine publiée il y a moins de 3 semaines."""
    try:
        e = json.loads(SORTIE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not e.get("hausse") or ((aujourdhui or date.today()) - date.fromisoformat(e["semaine"])).days > VIEILLE:
        return None
    return {"semaine": e["semaine"], "recent": e["recent"], "avant": e["avant"], "n": SUR_N["hausse"], "n0": SUR_N["sinon"], "x": FOIS}
