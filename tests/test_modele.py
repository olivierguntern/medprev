"""Le modèle ne doit jamais voir le futur, et sa cible doit être la bonne."""
import numpy as np
import pandas as pd
import pytest

import modele6 as m6
import modele7 as m7

N_MED, N_MOIS = 12, len(m7.MP)


@pytest.fixture
def p():
    return pd.DataFrame({"cis": [str(60000000 + i) for i in range(N_MED)], "cle": ["a", "a", "b", "b", "c", "d"] * 2,
                         "atc": ["A01AA01", "A01AA01", "A01AB02", "A01AB02", "B01AA01", ""] * 2, "lab": ["X", "Y", "Z"] * 4})


def hasard(graine=0):
    return (np.random.default_rng(graine).random((N_MED, N_MOIS)) < 0.15).astype(np.float32)


def test_variables_page_sans_futur(p):
    """On change tout ce qui se passe après le mois t : les variables jusqu'à t ne doivent pas bouger."""
    O, N, t = hasard(1), hasard(2), 40
    avant = m7.variables_page(p, O, N)
    O2, N2 = O.copy(), N.copy()
    O2[:, t + 1:], N2[:, t + 1:] = 1 - O2[:, t + 1:], 1 - N2[:, t + 1:]
    apres = m7.variables_page(p, O2, N2)
    for k in avant:
        np.testing.assert_array_equal(avant[k][:, :t + 1], apres[k][:, :t + 1], err_msg=k)


def test_variables_signalements_sans_futur(p):
    T, t = m6.T, 40
    p = p.assign(n_produits=2, n_labos=2, injectable=0, generique=0, mitm=0, amm=2000.0, atc1=1)
    mois = pd.period_range("2018-07", "2026-06", freq="M").astype(str)
    v = pd.DataFrame([{"cis": c, "mois": m, "boites": 100 + i} for i, c in enumerate(p["cis"]) for m in mois])
    M = (np.random.default_rng(3).random((N_MED, T)) < 0.1).astype(np.float32)
    avant = m6.construire(p, M, v, 12, 0)
    M2, v2 = M.copy(), v.copy()
    M2[:, t + 1:] += 5
    v2.loc[v2["mois"] > str(m6.MOIS[t]), "boites"] *= 10
    apres = m6.construire(p, M2, v2, 12, 0)
    for k in avant:
        np.testing.assert_allclose(avant[k][:, :t + 1], apres[k][:, :t + 1], err_msg=k)


def test_cible():
    """1 si le médicament apparaît dans les 3 mois APRÈS le mois t, pas pendant."""
    N = np.zeros((1, 10), np.float32)
    N[0, 5] = 1
    y = [int(m7.cible_page(N, np.array([0]), np.array([t]))[0]) for t in range(7)]
    assert y == [0, 0, 1, 1, 1, 0, 0]


def test_calage_plafonne():
    """Le vrai risque monte avec la note puis reste à 5 % : le calage retrouve ce plafond sans changer l'ordre."""
    rng = np.random.default_rng(0)
    s = rng.uniform(0.001, 0.5, 200_000)
    y = rng.random(len(s)) < 0.05 * np.minimum(s / 0.1, 1)
    r = m7.calibrer(m7.caler(s, y), np.sort(s))
    assert np.all(np.diff(r) >= 0)
    assert 0.04 < r[-1] < 0.06
