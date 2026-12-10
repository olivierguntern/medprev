"""Bilan des versions successives du modèle sur un seul banc d'essai : données du jour, mêmes trois années de test.

PYTHONPATH=src:recherche python recherche/bilan_versions.py

Les chiffres notés le 4 et le 5 décembre ont été mesurés sur des données qui changeaient d'un essai à l'autre
(copies de la liste, liens corrigés) : ils ne se comparent pas entre eux. Ici chaque version est rejouée sur les mêmes
lignes. Écarts entre versions : marge à 95 % en tirant au sort les molécules (le même tirage pour les deux versions).
Chaque version de LightGBM est apprise avec trois graines : l'écart entre graines montre le bruit de l'apprentissage seul.
"""
import pickle
import re

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import essais as E
import modele6 as m6
import modele7 as m7
from modele1 import SORTIE

E.CACHE = SORTIE / "bilan.pkl"
SCORES = SORTIE / "bilan_scores.pkl"
SIGNAL = re.compile("s_|mol_|sub|lab_|marche")
SANS_SIGNAL = [v for v in m7.TOUT if not SIGNAL.match(v)]
DEFAUT = {}                       # réglages du 4 décembre (ceux de modele6.apprendre)
FORT = m7.REGLAGES               # depuis le 5 décembre
VERSIONS = {                      # nom : (variables, réglages, retard de la liste en mois)
    "v1 modèle du 4/12 (36 variables)": (m7.TOUT, DEFAUT, 0),
    "v1b sans les signalements annuels": (SANS_SIGNAL, DEFAUT, 0),
    "v2 modèle du 5/12 14 h 50 (plus régulier)": (SANS_SIGNAL, FORT, 0),
    "v3 modèle du 5/12 17 h 50 (sans le catalogue)": (m7.RETENUES, FORT, 0),
    "v3 avec la liste d'il y a un mois": (m7.RETENUES, FORT, 1),
}
GRAINES = (0, 1, 2)


def regle(X):
    """Ce qu'on ferait à la main : une autre marque de la molécule vient d'entrer, ou est sur la liste, ou le médicament y était."""
    return (4 * (X["pg_mol_nouv_3"] > 0) + 2 * (X["pg_mol"] > 0) + (X["pg_depuis"] <= 12) + 0.5 * X["pg_fam"].fillna(0)).to_numpy(float)


def logistique(X, y, X2):
    v = m7.RETENUES

    def prep(A):
        A = A[v].copy()
        return pd.get_dummies(A.assign(atc1=A["atc1"].astype(str), mois_cible=A["mois_cible"].astype(str)), columns=["atc1", "mois_cible"])
    A, B = prep(X), prep(X2)
    B = B.reindex(columns=A.columns, fill_value=0)
    med, sd = A.median(), A.std().replace(0, 1)
    A, B = ((A.fillna(med) - med) / sd).astype(float), ((B.fillna(med) - med) / sd).astype(float)
    return LogisticRegression(C=0.1, max_iter=3000).fit(A, y).decision_function(B)


def lignes():
    """{nom: [(s, y, t, cle) par année]} : notes de chaque version sur les trois années."""
    if SCORES.exists():
        return pickle.loads(SCORES.read_bytes())
    b = E.base()
    print("médicaments", len(b["p"]), "; entrées sur la liste", int(np.nansum(b["N"])), flush=True)
    out = {}
    for nom, (v, k, retard) in VERSIONS.items():
        for g in GRAINES if retard == 0 else (0,):
            cle = f"{nom} | graine {g}"
            out[cle] = [(m6.logit(E.apprendre(X[v], y, random_state=g, **k).predict_proba(X2[v])[:, 1]).ravel(), y2, t2, c2)
                        for X, y, X2, y2, t2, c2 in E.jeux(b, retard_page=retard)]
            print(cle, "fait", flush=True)
    rng = np.random.default_rng(1)
    out["hasard"], out["règle simple (sans apprentissage)"], out["régression logistique (v3 sans arbres)"] = [], [], []
    for X, y, X2, y2, t2, c2 in E.jeux(b):
        out["hasard"].append((rng.random(len(y2)), y2, t2, c2))
        out["règle simple (sans apprentissage)"].append((regle(X2) + 1e-6 * rng.random(len(y2)), y2, t2, c2))
        out["régression logistique (v3 sans arbres)"].append((logistique(X, y, X2), y2, t2, c2))
    SCORES.write_bytes(pickle.dumps(out, protocol=5))
    return out


def par_mois(s, y, t, w, k=200):
    """Justes et vues parmi les k premiers, mois par mois (poids = tirage au sort des molécules)."""
    j, v = [], []
    for m in np.unique(t):
        o = np.where(t == m)[0]
        o = o[np.argsort(-s[o], kind="stable")]
        wo = w[o]
        h = o[np.cumsum(wo) <= k]
        bons = (y[h] * w[h]).sum()
        j.append(bons / max(w[h].sum(), 1))
        v.append(bons / max((y[o] * w[o]).sum(), 1))
    return np.array(j), np.array(v)


def mol30(s, y, t, cle, k=30):
    d = pd.DataFrame({"t": t, "c": cle, "s": s, "y": y}).groupby(["t", "c"])[["s", "y"]].max()
    return d.groupby(level=0, group_keys=False).apply(lambda g: g.nlargest(k, "s")["y"].mean()).mean()


def tableau(out):
    r = []
    for nom, L in out.items():
        j = [par_mois(s, y, t, np.ones(len(y))) for s, y, t, _ in L]
        r.append({"version": nom, "AUC": np.mean([roc_auc_score(y, s) for s, y, _, _ in L]),
                  "justes": np.mean([a.mean() for a, _ in j]), "vues": np.mean([b.mean() for _, b in j]),
                  "mol 30": np.mean([mol30(*x) for x in L]),
                  **{f"justes {i + 1}": a.mean() for i, (a, _) in enumerate(j)}})
    return pd.DataFrame(r)


def ecart(A, B, n=300, k=200):
    """Écart moyen de justes et de vues (B - A) et marge à 95 %, avec le même tirage de molécules pour les deux."""
    rng = np.random.default_rng(0)
    annees = []
    for (sa, y, t, c), (sb, _, _, _) in zip(A, B):   # tris et codes faits une fois : seul le tirage change
        code, u = pd.factorize(c)
        mois = [np.where(t == m)[0] for m in np.unique(t)]
        annees.append((y, code, len(u), [(o, o[np.argsort(-sa[o], kind="stable")], o[np.argsort(-sb[o], kind="stable")]) for o in mois]))
    res = []
    for r in range(n + 1):
        dj, dv = [], []
        for y, code, nu, mois in annees:
            w = np.ones(len(y)) if r == 0 else np.bincount(rng.integers(0, nu, nu), minlength=nu).astype(float)[code]
            for o, oa, ob in mois:
                tot = max((y[o] * w[o]).sum(), 1)
                (ja, va), (jb, vb) = [(((y[h] * w[h]).sum() / max(w[h].sum(), 1)), (y[h] * w[h]).sum() / tot)
                                      for h in (x[np.cumsum(w[x]) <= k] for x in (oa, ob))]
                dj.append(jb - ja)
                dv.append(vb - va)
        res.append((np.mean(dj), np.mean(dv)))
    res = np.array(res)
    return res[0], np.percentile(res[1:], [2.5, 97.5], axis=0)


def main():
    out = lignes()
    pd.set_option("display.width", 250)
    t = tableau(out)
    print(t.round(4).to_string(index=False))
    t.to_csv(SORTIE / "bilan_versions.csv", index=False)
    g0 = {n.split(" | ")[0]: L for n, L in out.items() if n.endswith("graine 0") or " | " not in n}
    etapes = [("hasard", "règle simple (sans apprentissage)"),
              ("règle simple (sans apprentissage)", "v3 modèle du 5/12 17 h 50 (sans le catalogue)"),
              ("régression logistique (v3 sans arbres)", "v3 modèle du 5/12 17 h 50 (sans le catalogue)"),
              ("v1 modèle du 4/12 (36 variables)", "v1b sans les signalements annuels"),
              ("v1b sans les signalements annuels", "v2 modèle du 5/12 14 h 50 (plus régulier)"),
              ("v2 modèle du 5/12 14 h 50 (plus régulier)", "v3 modèle du 5/12 17 h 50 (sans le catalogue)"),
              ("v1 modèle du 4/12 (36 variables)", "v3 modèle du 5/12 17 h 50 (sans le catalogue)"),
              ("v3 avec la liste d'il y a un mois", "v3 modèle du 5/12 17 h 50 (sans le catalogue)")]
    print("\nÉcarts (points de pourcentage), marge à 95 % en tirant au sort les molécules :")
    for a, b in etapes:
        (dj, dv), m = ecart(g0[a], g0[b])
        print(f"  {a}  ->  {b}\n      justes {100 * dj:+.2f} [{100 * m[0][0]:+.2f} ; {100 * m[1][0]:+.2f}]"
              f"   vues {100 * dv:+.2f} [{100 * m[0][1]:+.2f} ; {100 * m[1][1]:+.2f}]", flush=True)


if __name__ == "__main__":
    main()
