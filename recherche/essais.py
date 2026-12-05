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
import unicodedata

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




def arrets(b):
    """Arrêts de vente des autres marques de la molécule : annoncés sur la liste de l'ANSM, ou effectifs d'après la base publique."""
    p, T = b["p"], len(m7.MP)
    A = np.full((len(p), T), np.nan, np.float32)
    c = m7.relier(p, None, "Arrêt")
    for j, m in enumerate(m7.MP):
        avant = [v for d, v in c if d <= m.end_time]
        if avant and m <= c[-1][0].to_period("M"):
            A[:, j] = avant[-1]
    un = np.ones((len(p), 1), np.float32)

    def autres(X, g):
        return (m6.par_groupe(X, g) - X) / np.maximum(m6.par_groupe(un, g) - 1, 1)

    cip = m1.lire_bdpm("CIS_CIP_bdpm.txt", ["cis", "cip7", "lib", "st", "etat", "date", "cip13", "agr", "taux"] + list("abcd"))
    _, tous, _, _ = m6.charger_produits()
    compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code", "substance", "dosage", "ref", "nature", "lien"])
    sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].agg(lambda x: "|".join(sorted(set(x))))
    cle = dict(zip(tous["cis"], tous["cis"].map(sa).fillna("").map(m6.cle_mol).map(m6.retenue)))
    cip["cle"] = cip["cis"].map(cle)
    cip["m"] = pd.to_datetime(cip["date"], format="%d/%m/%Y", errors="coerce").dt.to_period("M")
    E = {}
    for nom, motif in (("arret", "arrêt"), ("lancement", "Déclaration de commercialisation")):
        ev = cip[cip["etat"].str.contains(motif, case=False) & cip["cle"].notna() & cip["m"].notna()].drop_duplicates(["cis", "m"])
        u = {k: i for i, k in enumerate(p["cle"].unique())}
        G = np.zeros((len(u), T), np.float32)
        for k, m in zip(ev["cle"], ev["m"]):
            if k in u and 0 <= (j := (m - m7.MP[0]).n) < T:
                G[u[k], j] += 1
        E[nom] = m6.glisse(G, 12)[[u[k] for k in p["cle"]]] / np.maximum(p["n_produits"].to_numpy()[:, None], 1)
    n = np.nan_to_num(np.diff(np.concatenate([np.zeros((len(p), 1)), np.nan_to_num(A)], 1)) > 0).astype(np.float32)
    return {"arret_annonce_mol": autres(np.nan_to_num(A), p["cle"]) + np.where(np.isnan(A), np.nan, 0),
            "arret_annonce_mol_nouv_3": autres(m6.glisse(n, 3), p["cle"]) + np.where(np.isnan(A), np.nan, 0),
            "arret_effectif_mol_12": E["arret"], "lancement_mol_12": E["lancement"]}


SIMPLE = [v for v in m7.TOUT if not re.match("s_|mol_|sub|lab_|marche", v)]
FORT = {"num_leaves": 8, "min_child_samples": 400, "n_estimators": 400}


def suite():
    b = base()
    plus = arrets(b)
    essai("simple et régulier (référence)", b, variables=SIMPLE, **FORT)
    essai("+ arrêts annoncés sur la liste", b, variables=SIMPLE, plus={k: v for k, v in plus.items() if "annonce" in k}, **FORT)
    essai("+ arrêts et lancements de la base", b, variables=SIMPLE, plus={k: v for k, v in plus.items() if "annonce" not in k}, **FORT)
    essai("+ tous les arrêts", b, variables=SIMPLE, plus=plus, **FORT)
    essai("simple, plus lent", b, variables=SIMPLE, num_leaves=15, learning_rate=0.02, n_estimators=600, reg_lambda=30, colsample_bytree=0.4)


MOTS_VIDES = {"les", "laboratoires", "laboratoire", "laboratorios", "laboratorio", "societe", "pharma", "pharmaceuticals", "pharmaceutical",
              "industries", "industrie", "france", "sas", "gmbh", "ltd", "limited", "spa"}


def cle_usine(bloc):
    """Société + code postal : « STADA ARZNEIMITTEL AG ... 61118 BAD VILBEL » -> « stada|61118 »."""
    t = unicodedata.normalize("NFKD", bloc).encode("ascii", "ignore").decode().lower()
    l = [x.strip() for x in t.split("\n") if x.strip()]
    mots = [w for w in re.findall(r"[a-z]+", l[0]) if len(w) > 2 and w not in MOTS_VIDES]
    cp = re.search(r"\b\d{4,5}\b|\b\d{2}-\d{3}\b|\b[a-z]\d{2}\s?[a-z0-9]{3,4}\b", t[len(l[0]):])
    return (mots[0] if mots else l[0][:12]) + "|" + (re.sub(r"\D", "", cp[0]) if cp else (l[-1][:15] if len(l) > 1 else ""))


def usines(b):
    """Part des AUTRES molécules sorties des mêmes usines qui sont sur la liste (ou y sont entrées depuis 3 mois)."""
    import notices
    p, O, N = b["p"], np.nan_to_num(b["O"]), np.nan_to_num(b["N"])
    fiches = notices.lues()
    lien = [(i, cle_usine(f)) for i, c in enumerate(p["cis"]) for f in fiches.get(c, {}).get("fab", [])]
    u = pd.DataFrame(lien, columns=["i", "u"]).drop_duplicates()
    u["c"] = p["cle"].to_numpy()[u["i"]]
    nouv3 = m6.glisse(N, 3)
    out = {}
    for nom, A in (("usine_part", O), ("usine_nouv_3", (nouv3 > 0).astype(np.float32))):
        tot = u.groupby("u")["i"].apply(lambda ix: A[ix.to_numpy()].sum(0))
        n_u = u.groupby("u").size()
        par_c = u.groupby(["u", "c"])["i"].apply(lambda ix: A[ix.to_numpy()].sum(0))
        n_c = u.groupby(["u", "c"]).size()
        V = np.full(A.shape, np.nan, np.float32)
        for r in u.itertuples():
            reste = n_u[r.u] - n_c[(r.u, r.c)]
            if reste > 0:
                v = (tot[r.u] - par_c[(r.u, r.c)]) / reste
                V[r.i] = np.fmax(V[r.i], v)
        out[nom] = V
    nb = u.groupby("i").size()
    connu = np.array([c in fiches for c in p["cis"]])
    out["usines_nombre"] = np.repeat(np.where(connu, nb.reindex(range(len(p))).fillna(0).to_numpy(), np.nan)[:, None], O.shape[1], 1).astype(np.float32)
    return out


def suite_usines():
    b = base()
    plus = usines(b)
    vu = ~np.isnan(plus["usine_part"])
    print(f"médicaments avec au moins une usine partagée : {vu[:, 0].mean():.0%}")
    _, _, X, y, _, _ = next(jeux(b, plus))
    for k in ("usine_part", "usine_nouv_3"):
        a = X[k] > 0
        print(f"  {k} > 0 : entrée dans les 3 mois {y[a.to_numpy()].mean():.2%} contre {y[(X[k] == 0).to_numpy()].mean():.2%} ({a.mean():.0%} des lignes)")
    essai("simple et régulier (référence)", b, variables=SIMPLE, **FORT)
    essai("+ usines", b, variables=SIMPLE, plus=plus, **FORT)


if __name__ == "__main__":
    if "--refaire" in sys.argv:
        CACHE.unlink(missing_ok=True)
    suite() if "--suite" in sys.argv else suite_usines() if "--usines" in sys.argv else main()
