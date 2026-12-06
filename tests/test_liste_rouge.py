import json
from datetime import datetime, timedelta

import liste_rouge

USINE = """<div class="div-info">
		<div class="div-name floatleft">ALMON HEALTHCARE PRIVATE LIMITED{n}
		</div>
		<div class="div-name floatright">Date Published : 06/09/2026</div>
		<div class="clear">Plot 1, GIDC
			, Ahmedabad, Gujarat
			INDIA
		</div>
	</div>
		<div><div class="floatleft"><em>56 - - - -- </em> Antibiotics</div>
			<div class="floatright marginsmall">Date Published: 06/09/2026</div></div>
		<div><div class="floatleft"><em>62 - - - -- </em> Human and Animal Drugs</div>
			<div class="floatright marginsmall">Date Published: 05/30/2026</div></div>
"""


def test_lire():
    u = liste_rouge.lire(USINE.format(n="") + '<div class="div-info"><div class="div-name floatleft">Sans date</div></div>')
    assert u == [{"usine": "ALMON HEALTHCARE PRIVATE LIMITED", "adresse": "plot 1, gidc , ahmedabad, gujarat india", "code_pays": "IN",
                  "date": "2026-05-30"}]
    assert liste_rouge.cle(u[0]) == "almonhealthcareprivatelimited|IN"


class Reponse:
    def __init__(self, texte):
        self.texte = texte

    def read(self):
        return self.texte.encode()


def test_mise_a_jour(tmp_path, monkeypatch):
    monkeypatch.setattr(liste_rouge, "SORTIE", tmp_path / "liste_rouge.json")
    pages = []
    monkeypatch.setattr(liste_rouge.urllib.request, "urlopen", lambda q, timeout: Reponse(pages.pop(0)))
    t = datetime(2026, 12, 6, 7, 23).astimezone()
    pages.append(USINE.format(n=" 1"))   # page incomplète : rien n'est remplacé
    assert liste_rouge.mettre_a_jour(t) and not (tmp_path / "liste_rouge.json").exists()
    pages.append("".join(USINE.format(n=f" {i}") for i in range(60)))
    assert liste_rouge.mettre_a_jour(t) == [] and len(json.loads((tmp_path / "liste_rouge.json").read_text())["usines"]) == 60
    assert liste_rouge.mettre_a_jour(t + timedelta(hours=5)) == [] and not pages   # relue au plus une fois par jour
