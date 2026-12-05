"""Contrôle de fiabilité du modèle 7 : plusieurs années de test, marges d'erreur, recherche de fuites.

PYTHONPATH=src python recherche/fiabilite.py
- le modèle mesuré est celui du site : mêmes variables (RETENUES), mêmes réglages (modele7.apprendre) ;
- essais glissants : on apprend seulement sur ce qui était connu avant chaque période de test ;
- justes et vues comptés mois par mois, comme dans modele7.qualite : sans les marges, ce sont les chiffres du site ;
- marges d'erreur à 95 % : tirage au sort des molécules avec remise (les médicaments d'une molécule vont ensemble) ;
- fuite : le catalogue est une photo d'aujourd'hui et le modèle du site n'en prend rien. On le réessaie avec ses
  6 variables pour voir de combien elles flattent les tests.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import modele7 as m7

ESSAIS = {"modèle du site": m7.RETENUES, "modèle avec la photo du catalogue": m7.RETENUES + m7.CATALOGUE}


def mesures(s, y, t, poids, k=200):
    """AUC, puis en moyenne sur les mois : part de justes parmi les k premiers, part des entrées attrapées par ces k premiers.
    Les poids viennent du tirage au sort des marges (1 partout pour le chiffre lui-même)."""
    justes, vues = [], []
    for m in np.unique(t):
        j = np.where(t == m)[0]
        j = j[np.argsort(-s[j], kind="stable")]
        h = j[np.cumsum(poids[j]) <= k]
        bons = (y[h] * poids[h]).sum()
        justes.append(bons / poids[h].sum())
        vues.append(bons / max((y[j] * poids[j]).sum(), 1))
    return roc_auc_score(y, s, sample_weight=poids), np.mean(justes), np.mean(vues)


def marge(s, y, t, cles, n=200):
    rng, (code, u) = np.random.default_rng(0), pd.factorize(cles)
    r = []
    for _ in range(n):
        w = np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)).astype(float)[code]
        r.append(mesures(s[w > 0], y[w > 0], t[w > 0], w[w > 0]))
    return np.percentile(r, [2.5, 97.5], axis=0)


def main():
    p, O, N, dernier, L, x, xp = m7.situation()
    cles, lignes = p["cle"].to_numpy(), []
    for recul in (24, 12, 0):
        d2 = dernier - 3 - recul
        d1 = d2 - 11
        i, t, X = m7.tableau(p, x, xp, O, m7.DEBUT, d1 - 3, L)
        i2, t2, X2 = m7.tableau(p, x, xp, O, d1, d2, L)
        y, y2 = m7.cible_page(N, i, t), m7.cible_page(N, i2, t2)
        un = np.ones(len(y2))
        essais = {"hasard": np.random.default_rng(1).random(len(y2)), "règle : déjà passé sur la page": X2["pg_passe"].to_numpy()}
        for nom, v in ESSAIS.items():
            essais[nom] = m7.apprendre(X[v], y).predict_proba(X2[v])[:, 1]
        for nom, s in essais.items():
            a, b = mesures(s, y2, t2, un), marge(s, y2, t2, cles[i2]) if nom.startswith("modèle") else np.full((2, 3), np.nan)
            lignes.append({"test": f"{m7.MP[d1]} à {m7.MP[d2]}", "méthode": nom, "ruptures": int(y2.sum()), "base": y2.mean(),
                           "AUC": a[0], "AUC bas": b[0][0], "AUC haut": b[1][0], "justes top 200": a[1], "justes bas": b[0][1],
                           "justes haut": b[1][1], "ruptures vues": a[2], "vues bas": b[0][2], "vues haut": b[1][2]})
            print(lignes[-1], flush=True)
    d = pd.DataFrame(lignes)
    d.to_csv(m7.m1.SORTIE / "fiabilite.csv", index=False)
    print(d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
