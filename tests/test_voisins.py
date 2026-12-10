"""Listes étrangères : chaque présentation est différente, et une panne ne doit rien effacer."""
import io
import json
import time

import pandas as pd
import pytest

import voisins as V

AUJ = pd.Timestamp.now().normalize()
HIER, DEMAIN = (AUJ - pd.Timedelta(days=9)).strftime("%d/%m/%Y"), (AUJ + pd.Timedelta(days=9)).strftime("%d/%m/%Y")


def test_italie(monkeypatch):
    tete = "Nome medicinale;Codice AIC;Principio attivo;Data inizio;Fine presunta;Motivazioni;Codice ATC"
    csv = "\n".join(["Aggiornato;;;;;;", tete, f"A;1;X;{HIER};;Problemi produttivi;A01AA01", f"B;2;X;{DEMAIN};;Problemi;A01AA02",
                     f"C;3;X;{HIER};;Cessata commercializzazione definitiva;A01AA03", f"D;4;X;{HIER};{HIER};Problemi;A01AA04"])
    monkeypatch.setattr(V, "lire", lambda u: csv.encode("cp1252"))
    assert list(V.italie()) == ["A01AA01"]      # ni le futur, ni l'arrêt définitif, ni le terminé


def test_belgique(monkeypatch):
    j = lambda n: AUJ + pd.Timedelta(days=n)
    d = pd.DataFrame({"Médicament": ["A", "A", "B", "C", "D"], "ATC": ["N07CA01 Betahistine"] * 2 + ["N07CA02 X", "N07CA03 Y", "N07CA04 Z"],
                      "Statut de la notification": ["Indisponible", "Indisponible", "Disponibilité limitée", "Indisponible", "Disponible"],
                      "À partir de": [j(-5), j(-5), j(-5), j(5), j(-5)], "Jusque": [None, None, j(5), None, None]})
    b = io.BytesIO(); d.to_excel(b, index=False)
    monkeypatch.setattr(V, "lire", lambda u: b.getvalue())
    assert list(V.belgique()) == ["N07CA01 Betahistine", "N07CA02 X"]   # une fois par médicament, ni le futur ni le disponible


def test_espagne(tmp_path, monkeypatch):
    ms = lambda j: int((time.time() + j * 86400) * 1000)
    pages = {"psuministro?pagina=1": {"totalFilas": 3, "pagina": 1, "tamanioPagina": 200, "resultados": [
        {"cn": "1", "activo": True, "fini": ms(-3)}, {"cn": "2", "activo": False, "fini": ms(-3)}, {"cn": "3", "activo": True, "fini": ms(5)}]},
        "medicamento?cn=1": {"atcs": [{"codigo": "C09", "nivel": 2}, {"codigo": "C09BB07", "nivel": 5}]}, "medicamento?cn=3": {}}
    monkeypatch.setattr(V, "CACHE", tmp_path / "atc.json")
    monkeypatch.setattr(V, "lire", lambda u: json.dumps(pages[u.removeprefix(V.CIMA)]).encode())
    assert list(V.espagne()) == ["C09BB07"]


@pytest.fixture
def sortie(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "SORTIE", tmp_path / "voisins.json")
    monkeypatch.setattr(V, "italie", lambda: pd.Series([f"A01AA{i:02}" for i in range(60)]))
    return V.SORTIE


def panne():
    raise OSError("site coupé")


@pytest.mark.parametrize("age, garde", [(2, True), (20, False)])
def test_pays_en_panne(sortie, monkeypatch, age, garde):
    sortie.write_text(json.dumps({"lu": {"Espagne": time.time() - age * 86400}, "atc": {"B01AA01": {"Espagne": 3}}}))
    monkeypatch.setattr(V, "espagne", panne)
    assert len(V.mettre_a_jour()) == 1
    t = json.loads(sortie.read_text())["atc"]
    assert ("B01AA01" in t) is garde and "A01AA00" in t


def test_liste_presque_vide_refusee(sortie, monkeypatch):
    monkeypatch.setattr(V, "espagne", lambda: pd.Series(["A01AA01"]))
    assert "presque vide" in V.mettre_a_jour()[0]


def test_pays_autorises():
    """Ajouter un pays ici demande un accord écrit de son agence (docs/DONNEES.md)."""
    assert set(V.AUTORISES) == {"Belgique", "Espagne", "Italie"}
