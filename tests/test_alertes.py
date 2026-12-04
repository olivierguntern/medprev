"""Calcul des alertes, fait dans le navigateur (page/alertes.js), essayé ici avec Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = (Path(__file__).resolve().parents[1] / "page" / "alertes.js").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="Node absent")
CONCERTA = {"cis": "1", "c": "methylphenidate"}
RUPTURE = {"s": "Rupture", "n": "Concerta 18 mg", "c": "methylphenidate"}
RETOUR = {**RUPTURE, "s": "Remise"}
AUTRE = {"s": "Tension", "n": "Autre", "c": "autre"}


def calcul(suivis, vu, liste, possibles=()):
    appel = f"nouveautes({json.dumps(suivis)}, {json.dumps(vu)}, {json.dumps(liste)}, {json.dumps(list(possibles))})"
    r = subprocess.run(["node", "-e", JS + f"\nconsole.log(JSON.stringify({appel}))"], capture_output=True, text=True, check=True)
    r = json.loads(r.stdout)
    return [(a["s"], a["n"]) for a in r["alertes"]], r["vu"]


def test_medicament_ajoute_sans_alerte():
    assert calcul([CONCERTA], {}, [RUPTURE]) == ([], {"1": ["Rupture|Concerta 18 mg"]})


def test_nouvelle_rupture_puis_retour():
    a, vu = calcul([CONCERTA], {"1": []}, [RUPTURE, AUTRE])
    assert a == [("Rupture", "Concerta 18 mg")] and vu == {"1": []}      # pas encore lue : l'alerte reste
    assert calcul([CONCERTA], {"1": ["Rupture|Concerta 18 mg"]}, [RUPTURE])[0] == []
    assert calcul([CONCERTA], {"1": ["Rupture|Concerta 18 mg"]}, [RETOUR]) == ([("Remise", "Concerta 18 mg")], {"1": []})


def test_penurie_possible():
    assert calcul([CONCERTA], {"1": []}, [], [{"n": "Concerta", "t": ["1"]}])[0] == [("Possible", "Concerta")]


def test_tous_les_medicaments():
    """« Tous » annonce les pénuries, pas les retours."""
    assert calcul([{"cis": "*"}], {"*": []}, [RUPTURE, AUTRE, RETOUR])[0] == [("Rupture", "Concerta 18 mg"), ("Tension", "Autre")]


def test_molecule_inconnue():
    """Un médicament sans molécule connue ne doit pas recevoir les alertes des autres."""
    assert calcul([{"cis": "2", "c": ""}], {"2": []}, [{**RUPTURE, "c": ""}])[0] == []
