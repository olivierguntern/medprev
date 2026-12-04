"""Détecteur de pénuries non déclarées."""
import numpy as np
import pandas as pd

import detecteur as D

MOIS = [str(m) for m in pd.period_range("2024-01", periods=30, freq="M")]


def ventes(**lignes):
    return pd.DataFrame(lignes, index=MOIS).T.astype(float)


def flagues(v, **g):
    return set(D.effondrements(v, g or {c: c for c in v.index}).index)


def test_chute_reperee():
    assert flagues(ventes(a=[5000] * 27 + [100] * 3)) == {"a"}


def test_ventes_stables():
    assert flagues(ventes(a=[5000] * 30)) == set()


def test_saison_ignoree():
    """Chaque été les ventes tombent : ce n'est pas une pénurie."""
    ete = [300 if m[-2:] in ("04", "05", "06") else 5000 for m in MOIS]
    assert flagues(ventes(a=ete)) == set()


def test_changement_de_marque_ignore():
    """Une marque remplacée par une autre de la même molécule : personne ne manque."""
    v = ventes(a=[5000] * 27 + [0] * 3, b=[100] * 27 + [5000] * 3)
    assert flagues(v, a="m", b="m") == set()


def test_petits_volumes_ignores():
    assert flagues(ventes(a=[100] * 27 + [0] * 3)) == set()


def cas(risque=0.01, atc="H02AB01", cle="betamethasone", n=1):
    return pd.DataFrame({"cis": [str(i) for i in range(n)], "nom": ["CELESTENE 4 mg"] * n, "cle": cle, "atc": atc, "risque": [risque] * n})


def liste(*lignes):
    return pd.DataFrame(lignes, columns=["statut", "nom", "cle"])


CHUTE = {"mois": ["2026-04", "2026-06"], "liste": [{"cis": "0", "nom": "CELESTENE 4 mg", "cle": "betamethasone", "atc": "H02AB01",
                                                  "tous": ["0"], "avant": 14031, "apres": 4672}]}
VIDE = {"mois": [], "liste": []}


def test_deja_declare_exclu():
    d = cas()
    assert len(D.detecter(d, liste(), CHUTE, {})) == 1
    assert D.detecter(d, liste(["Rupture de stock", "Autre nom", "betamethasone"]), CHUTE, {}) == []
    assert D.detecter(d, liste(["Tension", "Célestène 4 mg", "autre cle"]), CHUTE, {}) == []      # même marque
    assert D.detecter(cas(risque=np.nan), liste(), CHUTE, {}) == []                                # déjà touché


def test_voisins():
    deux = {"H02AB01": {"Espagne": 1, "Italie": 2}}
    assert [x["pays"] for x in D.detecter(cas(), liste(), VIDE, deux)] == [["Espagne", "Italie"]]
    assert D.detecter(cas(), liste(), VIDE, {"H02AB01": {"Italie": 2}}) == []                       # un seul pays
    assert D.detecter(cas(n=6), liste(), VIDE, deux) == []                                         # assez de remplaçants


def test_raisons():
    x = {**CHUTE["liste"][0], "mois": CHUTE["mois"], "pays": ["Italie"]}
    r = D.raisons(x)
    assert "d'avril à juin 2026" in r[0] and "14 031" in r[0] and r[1].endswith("Italie")


def test_forme():
    assert D.forme("solution injectable", "intraveineuse") == "injectable"
    assert D.forme("comprimé pelliculé", "orale") == D.forme("gélule", "orale") == "oral"
