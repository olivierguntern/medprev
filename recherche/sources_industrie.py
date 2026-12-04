"""Les problèmes de qualité chez les industriels annoncent-ils les ruptures françaises ?

PYTHONPATH=src python recherche/sources_industrie.py
- rappels de lots aux États-Unis (openFDA, depuis 2012), par molécule et par groupe pharmaceutique ;
- rappels de lots en France (ANSM, recherche/rappels_ansm.py), par médicament, molécule et laboratoire.
Même protocole que fiabilite.py : trois années de test, avec et sans ces variables, sur les mêmes molécules tirées au sort.
"""
import json
import re
import zipfile

import numpy as np
import pandas as pd

import modele6 as m6
import modele7 as m7
from fiabilite import mesures
from modele1 import sans_accent

DOSSIER = m7.m1.RACINE / "data" / "industrie"
GROUPES = {"mylan": "viatris", "arrow": "aurobindo", "hospira": "pfizer", "winthrop": "sanofi", "hexal": "sandoz", "genzyme": "sanofi",
           "janssen": "johnson", "ranbaxy": "sun", "actavis": "teva", "ratiopharm": "teva", "biogaran": "servier", "eg": "stada"}
VAR = ["fda_mol", "fda_lab", "fr_med", "fr_mol", "fr_lab"]


def groupe(nom):
    mots = [w for w in re.findall(r"[a-z]+", sans_accent(str(nom).lower())) if w not in
            ("laboratoire", "laboratoires", "labo", "les", "the", "pharma", "societe", "france", "dr", "l", "d", "de")]
    return GROUPES.get(mots[0], mots[0]) if mots else ""


def racine(m):
    return re.sub(r"(e|um|a)$", "", m)   # amoxicilline / amoxicillin


def compter(index, cles, mois):
    """Nombre d'événements par clé et par mois de la page."""
    A = np.zeros((len(index), len(m7.MP)), np.float32)
    for c, m in zip(cles, mois):
        if c in index and 0 <= (j := (m - m7.MP[0]).n) < A.shape[1]:
            A[index[c], j] += 1
    return m6.glisse(A, 12)


def par_ligne(p, cles_p, cles, mois):
    u = {c: i for i, c in enumerate(sorted(set(cles_p) - {""}))}
    A = compter(u, cles, mois)
    out = np.zeros((len(p), A.shape[1]), np.float32)
    ok = np.array([c in u for c in cles_p])
    out[ok] = A[[u[c] for c in np.array(cles_p)[ok]]]
    return out


def rappels_fda():
    z = zipfile.ZipFile(DOSSIER / "enf.zip")
    d = pd.DataFrame(json.loads(z.read(z.namelist()[0]))["results"])[["report_date", "recalling_firm", "product_description"]]
    d["mois"] = pd.to_datetime(d["report_date"]).dt.to_period("M")
    return d


def rappels_france():
    d = pd.read_csv(DOSSIER / "rappels_ansm.csv", keep_default_na=False)
    d = d[d["type"].str.contains("RAPPEL") & d["produit"].str.startswith("Médicament")].copy()
    d["mois"] = pd.to_datetime(d["date"], format="%d/%m/%Y", errors="coerce").dt.to_period("M")
    return d[d["mois"] > pd.Period("2021-04", "M")]   # avant : date du déménagement du site, pas du rappel


def variables(p):
    lab = [groupe(x) for x in p["lab"]]
    f = rappels_fda()
    roots = {racine(c.split()[0]): c for c in p["cle"] if "+" not in c and not c.startswith("?") and len(c) > 5}
    cles, mois = [], []
    for t, m in zip(f["product_description"].str[:120], f["mois"]):
        for c in {roots[r] for w in re.findall(r"[a-z]+", t.lower()) if (r := racine(w)) in roots}:
            cles.append(c); mois.append(m)
    x = {"fda_mol": par_ligne(p, list(p["cle"]), cles, mois), "fda_lab": par_ligne(p, lab, f["recalling_firm"].map(groupe), f["mois"])}
    r = rappels_france()
    noms = [m6.norme(n) for n in p["nom"]]
    prem, dos = pd.Series(range(len(p))).groupby([n.split()[0] for n in noms]).indices, [m7.doses(n) for n in noms]
    A, cles, mois, labs = np.zeros((len(p), len(m7.MP)), np.float32), [], [], []
    for nom, m in zip(r["nom"], r["mois"]):
        n = m6.norme(re.split(r"\s[–-]\s", nom)[0])
        cand = [i for i in prem.get((n.split() or [""])[0], []) if not m7.doses(n) or m7.doses(n) & dos[i]]
        if not cand:
            continue
        cand = m7.affiner(cand, n, noms)
        if 0 <= (j := (m - m7.MP[0]).n) < A.shape[1]:
            A[cand, j] = 1
        cles.append(p["cle"].iat[cand[0]]); mois.append(m); labs.append(lab[cand[0]])
    print(f"Rappels FDA : {len(f)} ; rappels ANSM : {len(r)} depuis {r['mois'].min()}, reliés à un médicament : {len(cles) / len(r):.0%}")
    x |= {"fr_med": m6.glisse(A, 12), "fr_mol": par_ligne(p, list(p["cle"]), cles, mois), "fr_lab": par_ligne(p, lab, labs, mois)}
    return x


def main():
    p, tous, cip2cis, ventes = m6.charger_produits()
    M = m6.matrice_signalements(p, tous, cip2cis)
    O, N = m7.matrices_page(p)
    dernier = int(np.where(~np.isnan(O).all(0))[0].max())
    L = max(11, dernier - (m6.T - 1))
    S = max(5, dernier - (pd.Period(ventes["mois"].max(), "M") - m7.MP[0]).n)
    x, xp, xi = m6.construire(p, M, ventes, 12, L - S), m7.variables_page(p, O, N), variables(p)
    cles = p["cle"].to_numpy()

    def tab(a, b):
        i, t, X = m7.tableau(p, x, xp, O, a, b, L)
        for k in VAR:
            X[k] = xi[k][i, t]
        return i, t, X, m7.cible_page(N, i, t)

    i, t, X, y = tab(m7.DEBUT, dernier - 3)
    print("\nEffet seul, comparé aux médicaments de même niveau de ventes et de même type (moyenne pondérée) :")
    strate = pd.Series(pd.qcut(X["v_niveau"].fillna(-1), 5, labels=False, duplicates="drop")).astype(str) + X["injectable"].astype(str).to_numpy() + X["mitm"].astype(str).to_numpy()
    for k in VAR:
        a = pd.DataFrame({"s": strate.to_numpy(), "e": X[k].to_numpy() > 0, "y": y}).groupby(["s", "e"])["y"].agg(["mean", "size"]).unstack()
        a = a.dropna()
        w = a[("size", True)]
        print(f"  {k:8} x{(a[('mean', True)] * w).sum() / (a[('mean', False)] * w).sum():.2f}  ({(X[k] > 0).mean():.0%} des lignes)")

    res = []
    for recul in (24, 12, 0):
        d2 = dernier - 3 - recul
        d1 = d2 - 11
        _, _, X, y = tab(m7.DEBUT, d1 - 3)
        i2, t2, X2, y2 = tab(d1, d2)
        jeux = {"sans": m7.TOUT, "+ FDA": m7.TOUT + VAR[:2], "+ ANSM": m7.TOUT + VAR[2:], "+ les deux": m7.TOUT + VAR}
        s = {k: m6.apprendre(X[v], y).predict_proba(X2[v])[:, 1] for k, v in jeux.items()}
        code, u = pd.factorize(cles[i2])
        rng = np.random.default_rng(0)
        tirages = [np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)).astype(float)[code] for _ in range(100)]
        ref = [mesures(s["sans"][w > 0], y2[w > 0], t2[w > 0], w[w > 0]) for w in tirages]
        for k in jeux:
            m = mesures(s[k], y2, t2, np.ones(len(y2)))
            e = np.array([mesures(s[k][w > 0], y2[w > 0], t2[w > 0], w[w > 0]) for w in tirages]) - ref
            res.append({"test": f"{m7.MP[d1]} à {m7.MP[d2]}", "variables": k, "AUC": m[0], "justes": m[1], "vues": m[2],
                        "écart AUC": f"[{np.percentile(e[:, 0], 2.5):+.3f} ; {np.percentile(e[:, 0], 97.5):+.3f}]",
                        "écart justes": f"[{np.percentile(e[:, 1], 2.5):+.3f} ; {np.percentile(e[:, 1], 97.5):+.3f}]"})
            print(res[-1], flush=True)
    d = pd.DataFrame(res)
    d.to_csv(m7.m1.SORTIE / "sources_industrie.csv", index=False)
    print(d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
