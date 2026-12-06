import csv

import journal


def etat(**sources):
    return {s: {i: {"cle": i, "nom": i, "valeur": v} for i, v in d.items()} for s, d in sources.items()}


def lire(dossier):
    return [r for f in sorted(dossier.glob("*.csv")) for r in csv.DictReader(f.open(encoding="utf-8"))]


def test_journal(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "DOSSIER", tmp_path)
    monkeypatch.setattr(journal, "ETAT", tmp_path / "etat.json")
    # premier passage : ce qui existe déjà est « deja », on ne sait pas depuis quand
    assert journal.noter(etat(ansm={"a": "Tension"}, ventes={"1": "x"}), "2026-12-06T07:23:00+01:00") == 2
    assert {r["evenement"] for r in lire(tmp_path)} == {"deja"}
    # rien de neuf : rien d'écrit
    assert journal.noter(etat(ansm={"a": "Tension"}, ventes={"1": "x"}), "2026-12-06T12:47:00+01:00") == 0
    # nouvelle entrée, statut qui change, signal qui disparaît ; la valeur d'un autre signal qui bouge ne compte pas
    n = journal.noter(etat(ansm={"a": "Rupture", "b": "Tension"}, modele={"m": "0.0600"}), "2027-01-02T07:23:00+01:00")
    r = lire(tmp_path)[2:]
    assert n == 4 and {(x["source"], x["id"], x["evenement"]) for x in r} == {
        ("ansm", "a", "change"), ("ansm", "b", "debut"), ("modele", "m", "debut"), ("ventes", "1", "fin")}
    assert (tmp_path / "2027-01.csv").exists() and all(x["vu_le"].startswith("2027-01-02") for x in r)
    assert journal.noter(etat(ansm={"a": "Rupture", "b": "Tension"}, modele={"m": "0.0700"}), "2027-01-03T07:23:00+01:00") == 0


def test_source_non_lue(tmp_path, monkeypatch):
    """Une source qui tombe d'un coup à zéro n'a sans doute pas été lue : pas de « fin » en masse."""
    monkeypatch.setattr(journal, "DOSSIER", tmp_path)
    monkeypatch.setattr(journal, "ETAT", tmp_path / "etat.json")
    plein = {str(i): "3" for i in range(journal.PRUDENCE)}
    journal.noter(etat(**{"voisins:Espagne": plein}), "2026-12-06T07:23:00+01:00")
    assert journal.noter(etat(**{"voisins:Espagne": {}}), "2026-12-06T12:47:00+01:00") == 0
    # au retour de la source, rien ne recommence non plus
    assert journal.noter(etat(**{"voisins:Espagne": plein}), "2026-12-06T17:17:00+01:00") == 0


def test_source_ajoutee_apres_coup(tmp_path, monkeypatch):
    """Une source ajoutée au journal après son ouverture : « deja » à son premier passage, puis « debut » comme les autres."""
    monkeypatch.setattr(journal, "DOSSIER", tmp_path)
    monkeypatch.setattr(journal, "ETAT", tmp_path / "etat.json")
    journal.noter(etat(ansm={"a": "Tension"}), "2026-12-06T07:23:00+01:00")
    rouge = {"u1": "IN", "u2": "CN"}
    assert journal.noter(etat(ansm={"a": "Tension"}, **{"fda-liste-rouge": rouge}), "2026-12-06T12:47:00+01:00") == 2
    assert {r["evenement"] for r in lire(tmp_path)[1:]} == {"deja"}
    assert journal.noter(etat(ansm={"a": "Tension"}, **{"fda-liste-rouge": {**rouge, "u3": "IN"}}), "2026-12-07T07:23:00+01:00") == 1
    assert lire(tmp_path)[-1]["evenement"] == "debut"
