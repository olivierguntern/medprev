"""Deux médicaments différents ne doivent jamais partager la même clé de molécule."""
import pytest

from modele6 import cle_mol, norme


@pytest.mark.parametrize("a, b", [
    ("CHLORHYDRATE DE METFORMINE", "metformine (chlorhydrate de)"),
    ("AMLODIPINE (BÉSILATE D')", "BÉSILATE D'AMLODIPINE"),
    ("INDAPAMIDE|PÉRINDOPRIL ARGININE", "périndopril arginine, indapamide"),
    ("SODIUM (VALPROATE DE)", "VALPROATE DE SODIUM"),
    ("CHLORURE DE SODIUM", "SODIUM (CHLORURE DE)"),
])
def test_memes_molecules(a, b):
    assert cle_mol(a) == cle_mol(b) is not None


@pytest.mark.parametrize("a, b", [
    ("ACIDE FOLIQUE", "ACIDE VALPROÏQUE"),
    ("INSULINE ASPARTE", "INSULINE GLARGINE"),
    ("CHLORURE DE SODIUM", "CHLORURE DE POTASSIUM"),
    ("FACTEUR VIII DE COAGULATION", "FACTEUR IX DE COAGULATION"),
])
def test_molecules_differentes(a, b):
    assert cle_mol(a) != cle_mol(b)


def test_vide():
    assert cle_mol("") is None


def test_norme():
    assert norme("Lévothyrox 25 µg, comprimé") == "levothyrox 25 microgrammes comprime"
