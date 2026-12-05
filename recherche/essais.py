"""Banc d'essai : chaque idée est jugée sur les trois mêmes années, en n'apprenant que sur le passé.

PYTHONPATH=src:recherche python recherche/essais.py            (les matrices lourdes sont gardées dans resultats/essais.pkl)

Mesures, par mois puis en moyenne :
  justes   : part de justes parmi les 200 médicaments les plus à risque
  vues     : part des entrées sur la liste attrapées par ces 200
  mol 30   : part de justes parmi les 30 molécules les plus à risque (une molécule = une alerte)
  mol vues : part des molécules entrées sur la liste attrapées par ces 30
"""
import pickle
import re
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import modele1 as m1
import modele6 as m6
import modele7 as m7

CACHE = m1.SORTIE / "essais.pkl"


def base():
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    p, tous, cip2cis, ventes = m6.charger_produits()
    M = m6.matrice_signalements(p, tous, cip2cis)
    O, N = m7.matrices_page(p)
    dernier = int(np.where(~np.isnan(O).all(0))[0].max())
    L = max(11, dernier - (m6.T - 1))
    S = max(5, dernier - (pd.Period(ventes["mois"].max(), "M") - m7.MP[0]).n)
    x, xp = m6.construire(p, M, ventes, 12, L - S), m7.variables_page(p, O, N)
    b = {"p": p, "O": O, "N": N, "x": x, "xp": xp, "L": L, "S": S, "dernier": dernier, "ventes": ventes}
    CACHE.write_bytes(pickle.dumps(b, protocol=5))
    return b


def apprendre(X, y, **k):
    k = {"n_estimators": 300, "learning_rate": 0.04, "num_leaves": 31, "min_child_samples": 200, "subsample": 0.8, "subsample_freq": 1,
         "colsample_bytree": 0.7, "reg_lambda": 5, "verbose": -1, "random_state": 0, "n_jobs": 4} | k
    return lgb.LGBMClassifier(**k).fit(X, y)


def mesurer(s, y, t, cle, k=200, kmol=30):
    r = []
    for m in np.unique(t):
        j = np.where(t == m)[0]
        o = j[np.argsort(-s[j], kind="stable")]
        d = pd.DataFrame({"c": cle[j], "s": s[j], "y": y[j]}).groupby("c").max().sort_values("s", ascending=False)
        r.append((y[o[:k]].mean(), y[o[:k]].sum() / max(y[j].sum(), 1), d["y"].head(kmol).mean(), d["y"].head(kmol).sum() / max(d["y"].sum(), 1)))
    return [roc_auc_score(y, s), *np.mean(r, axis=0)]


def fenetres(b):
    for recul in (24, 12, 0):
        d2 = b["dernier"] - 3 - recul
        yield d2 - 11, d2


def jeux(b, plus=None, retard_page=0):
    """Pour chaque fenêtre : (X, y, X2, y2, t2, cle2). plus : {nom: matrice médicament x mois de la page}."""
    xp = {k: np.concatenate([np.repeat(v[:, :1] * np.nan, retard_page, 1), v[:, :v.shape[1] - retard_page]], 1) for k, v in b["xp"].items()} \
        if retard_page else b["xp"]
    cle = b["p"]["cle"].to_numpy()

    def tab(t0, t1):
        i, t, X = m7.tableau(b["p"], b["x"], xp, b["O"], t0, t1, b["L"])
        for k, v in (plus or {}).items():
            X[k] = v[i, t]
        return X, m7.cible_page(b["N"], i, t), t, cle[i]

    for d1, d2 in fenetres(b):
        X, y, _, _ = tab(m7.DEBUT, d1 - 3)
        X2, y2, t2, c2 = tab(d1, d2)
        yield X, y, X2, y2, t2, c2


def essai(nom, b, variables=None, plus=None, retard_page=0, graines=2, **k):
    L = []
    for X, y, X2, y2, t2, c2 in jeux(b, plus, retard_page):
        v = (variables or m7.TOUT) + list(plus or {})
        s = np.mean([m6.logit(apprendre(X[v], y, random_state=g, **k).predict_proba(X2[v])[:, 1]).ravel() for g in range(graines)], axis=0)
        L.append(mesurer(s, y2, t2, c2))
    m = np.mean(L, axis=0)
    print(f"{nom:46} AUC {m[0]:.3f} | justes {m[1]:.1%} vues {m[2]:.1%} | mol 30 {m[3]:.1%} mol vues {m[4]:.1%}   par année : "
          + " ; ".join(f"{a[0]:.2f}/{a[1]:.1%}/{a[3]:.0%}" for a in L), flush=True)
    return L


def main():
    b = base()
    print("médicaments", len(b["p"]), "; entrées sur la liste", int(np.nansum(b["N"])))
    essai("modèle actuel", b)
    essai("liste vieille d'un mois (au lieu du jour)", b, retard_page=1)
    essai("liste vieille de deux mois", b, retard_page=2)
    essai("moins de feuilles", b, num_leaves=8, min_child_samples=400, n_estimators=400)
    essai("plus lent, plus régulier", b, num_leaves=15, learning_rate=0.02, n_estimators=600, reg_lambda=30, colsample_bytree=0.4)
    essai("sans signalements annuels", b, variables=[v for v in m7.TOUT if not re.match("s_|mol_|sub|lab_|marche", v)])
    essai("sans ventes", b, variables=[v for v in m7.TOUT if not v.startswith("v_")])
    essai("page seule", b, variables=m7.VAR_PAGE + ["n_produits", "n_labos", "injectable", "mitm", "generique"])


if __name__ == "__main__":
    if "--refaire" in sys.argv:
        CACHE.unlink(missing_ok=True)
    main()
