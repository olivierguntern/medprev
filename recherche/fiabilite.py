"""Contrôle de fiabilité du modèle 7 : plusieurs années de test, marges d'erreur, recherche de fuites.

PYTHONPATH=src python recherche/fiabilite.py
- essais glissants : on apprend seulement sur ce qui était connu avant chaque période de test ;
- marges d'erreur à 95 % : tirage au sort des molécules avec remise (les médicaments d'une molécule vont ensemble) ;
- fuite possible : le catalogue est une photo de 2026. On réessaie sans les variables qui en viennent.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import modele6 as m6
import modele7 as m7

PHOTO = ["n_produits", "n_labos", "generique", "mitm", "homologue5", "amm"]   # tirées du catalogue d'aujourd'hui


def mesures(s, y, t, poids, k=200):
    """AUC, part de justes parmi les k premiers de chaque mois, part des ruptures attrapées par ces k premiers."""
    just = att = tot = pris = 0.0
    for m in np.unique(t):
        j = np.where(t == m)[0]
        j = j[np.argsort(-s[j], kind="stable")]
        c = np.cumsum(poids[j])
        h = j[c <= k]
        just += (y[h] * poids[h]).sum(); pris += poids[h].sum()
        att += (y[h] * poids[h]).sum(); tot += (y[j] * poids[j]).sum()
    return roc_auc_score(y, s, sample_weight=poids), just / pris, att / tot


def marge(s, y, t, cles, n=200):
    rng, (code, u) = np.random.default_rng(0), pd.factorize(cles)
    r = []
    for _ in range(n):
        w = np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)).astype(float)[code]
        r.append(mesures(s[w > 0], y[w > 0], t[w > 0], w[w > 0]))
    return np.percentile(r, [2.5, 97.5], axis=0)


def main():
    p, tous, cip2cis, ventes = m6.charger_produits()
    M = m6.matrice_signalements(p, tous, cip2cis)
    O, N = m7.matrices_page(p)
    dernier = int(np.where(~np.isnan(O).all(0))[0].max())
    L = max(11, dernier - (m6.T - 1))
    S = max(5, dernier - (pd.Period(ventes["mois"].max(), "M") - m7.MP[0]).n)
    x, xp = m6.construire(p, M, ventes, 12, L - S), m7.variables_page(p, O, N)
    cles, lignes = p["cle"].to_numpy(), []
    for recul in (24, 12, 0):
        d2 = dernier - 3 - recul
        d1 = d2 - 11
        i, t, X = m7.tableau(p, x, xp, O, m7.DEBUT, d1 - 3, L)
        i2, t2, X2 = m7.tableau(p, x, xp, O, d1, d2, L)
        y, y2 = m7.cible_page(N, i, t), m7.cible_page(N, i2, t2)
        un = np.ones(len(y2))
        essais = {"hasard": np.random.default_rng(1).random(len(y2)), "règle : déjà passé sur la page": X2["pg_passe"].to_numpy()}
        for nom, v in (("modèle", m7.TOUT), ("modèle sans la photo du catalogue", [c for c in m7.TOUT if c not in PHOTO])):
            essais[nom] = m6.apprendre(X[v], y).predict_proba(X2[v])[:, 1]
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
