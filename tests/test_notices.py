"""Lecture des fiches officielles."""
import notices

FICHE = """
Titulaire de l’autorisation de mise sur le marché
X
Fabricant
ZYDUS FRANCE
92000 NANTERRE
ou
CENTRE SPECIALITES PHARMACEUTIQUES
63450 SAINT-AMANT-TALLENDE
Ou
MISOM LABS LTD.
MALTE
Noms du médicament dans les Etats membres de l'Espace Economique Européen
Sans objet.
"""


def test_fabricants():
    assert [f.split("\n")[0] for f in notices.fabricants(FICHE)] == ["ZYDUS FRANCE", "CENTRE SPECIALITES PHARMACEUTIQUES", "MISOM LABS LTD."]


def test_sans_fabricant():
    assert notices.fabricants("\nFabricant\n[à compléter ultérieurement]\nAutres\n") == []


def test_reprise(tmp_path, monkeypatch):
    """Relancée, la collecte ne relit pas ce qui est fait."""
    monkeypatch.setattr(notices, "FICHIER", tmp_path / "n.jsonl")
    monkeypatch.setattr(notices, "PAUSE", 0)
    vus = []
    monkeypatch.setattr(notices, "telecharger", lambda c: vus.append(c) or FICHE)
    notices.collecter(["1", "2"])
    notices.collecter(["1", "2", "3"])
    assert sorted(vus) == ["1", "2", "3"] and len(notices.lues()["3"]["fab"]) == 3


def test_fichier_abime(tmp_path, monkeypatch):
    monkeypatch.setattr(notices, "FICHIER", tmp_path / "n.jsonl")
    notices.FICHIER.write_text('{"cis": "1", "usage": "a\u2028b", "fab": []}\n{"cis": "2", "usa', encoding="utf-8")
    assert list(notices.lues()) == ["1"]
