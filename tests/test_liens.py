"""Relier une ligne de l'ANSM aux bons médicaments, ni plus ni moins. Cas tirés du fichier officiel."""
import pandas as pd
import pytest

import liens

NOMS = [
    ("NOZINAN 25 mg, comprimé pelliculé sécable", "levomepromazine"),                        # 0
    ("NOZINAN 100 mg, comprimé pelliculé sécable", "levomepromazine"),                       # 1
    ("NOZINAN 25 mg/1 ml, solution injectable en ampoule", "levomepromazine"),               # 2
    ("CREON 5 000 U, granulés gastro-résistants", "pancreatine"),                            # 3
    ("CREON 25 000 U, gélule gastro-résistante", "pancreatine"),                             # 4
    ("ROPINIROLE EG 2 mg, comprimé pelliculé", "ropinirole"),                                # 5
    ("ROPINIROLE TEVA 2 mg, comprimé pelliculé", "ropinirole"),                              # 6
    ("ROPINIROLE TEVA LP 2 mg, comprimé à libération prolongée", "ropinirole"),              # 7
    ("REQUIP 2 mg, comprimé pelliculé", "ropinirole"),                                       # 8
    ("PALIPERIDONE EG 100 mg, suspension injectable", "paliperidone"),                       # 9
    ("ATROPINE 0,5 POUR CENT ALCON, collyre", "atropine"),                                   # 10
    ("ATROPINE 1 POUR CENT ALCON, collyre", "atropine"),                                     # 11
    ("MOVIPREP, poudre pour solution buvable", "macrogol"),                                  # 12
    ("MOVIPREP ORANGE, poudre pour solution buvable", "macrogol"),                           # 13
    ("LUDIOMIL 25 mg, comprimé pelliculé", "maprotiline"),                                   # 14
    ("LUDIOMIL 75 mg, comprimé pelliculé", "maprotiline"),                                   # 15
]


@pytest.fixture(scope="module")
def cat():
    p = pd.DataFrame(NOMS, columns=["nom", "cle"])
    return liens.Catalogue(p.assign(forme=p["nom"].str.split(", ").str[-1], voie="", procedure="Procédure nationale"))


@pytest.mark.parametrize("nom, cle, attendu", [
    ("Nozinan 25 mg, comprimé pelliculé sécable", "levomepromazine", [0]),
    ("Creon 5 000 U, granulés gastro-résistants", "pancreatine", [3]),
    ("Ropinirole EG 2 mg, comprimé pelliculé", "ropinirole", [5]),
    ("Ropinirole 2 mg, comprimé pelliculé", "ropinirole", [5, 6, 8]),            # sans laboratoire : toutes les marques, pas la forme LP
    ("Ropinirole LP 2 mg, 4 mg et 8 mg comprimé", "ropinirole", [7]),
    ("Palipéridone Biogaran 100 mg, suspension injectable", "paliperidone", []),  # marque disparue : surtout pas les autres
    ("Atropine 0,5 %, collyre", "atropine", [10]),
    ("Moviprep, poudre pour solution buvable", "macrogol", [12]),
    ("Ludiomil 25 et 75 mg, comprimé pelliculé", "maprotiline", [14, 15]),
])
def test_liens(cat, nom, cle, attendu):
    assert cat.relier(nom, cle) == attendu


@pytest.mark.parametrize("t, attendu", [
    ("25 µg, comprimé", {(0.025, "mg")}), ("1 g", {(1000.0, "mg")}), ("25 000 UI/mL", {(25000.0, "ui")}),
    ("1, 2, 3 et 4 mg", {(1.0, "mg"), (2.0, "mg"), (3.0, "mg"), (4.0, "mg")}), ("4 pour cent", {(4.0, "%")}), ("1 mg/3 g, gel", {(1.0, "mg")}),
])
def test_doses(t, attendu):
    assert liens.doses(t)[0] == attendu
