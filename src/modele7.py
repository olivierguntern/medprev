"""Modèle 7 : prévoir les vraies ruptures et tensions, celles que l'ANSM affiche sur sa page publique.

Seuls 11 % des signalements annuels (modèles 1 à 6) finissent sur cette page : la cible change.
Page reconstituée depuis avril 2021 (copies archivées) et à jour. Au mois « maintenant » on connaît :
la page, les signalements annuels jusqu'à L mois avant (11, ou plus si la liste tarde), les ventes jusqu'à 5 mois
avant (ou plus). L'apprentissage utilise les mêmes retards.
Cible : le médicament, absent de la page, y apparaît dans les 3 mois.
"""
import json
import re
import sys

import numpy as np
import lightgbm as lgb
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import liens
import modele1 as m1
import modele6 as m6
from ansm import HISTORIQUE, RISQUES_DU_JOUR, lire_copie

T, MOIS = m6.T, m6.MOIS
MP = pd.period_range("2019-01", f"{pd.Timestamp.now().year + 1}-12", freq="M")   # mois de la page
VAR_PAGE = ["pg_passe", "pg_depuis", "pg_nouv_3", "pg_nouv_12", "pg_mol", "pg_mol_nouv_3", "pg_fam", "pg_fam_nouv_3", "pg_lab",
            "pg_total"]
DEBUT = (pd.Period("2021-10", "M") - MP[0]).n   # 6 mois après la première copie


def copies():
    """(date, liste de l'ANSM) pour chaque copie, la plus ancienne d'abord."""
    f = sorted(HISTORIQUE.glob("*.csv"))
    derniere = pd.Timestamp(f[-1].stem)
    for x in f:
        d = pd.Timestamp(x.stem)
        if x == f[-1] and d.day <= 15:   # en début de mois, la liste du jour vaut pour la fin du mois précédent
            d = d.replace(day=1) - pd.Timedelta(days=1)
        elif x != f[-1] and d.to_period("M") == derniere.to_period("M"):
            continue   # pour le mois en cours, seule la dernière compte
        t = lire_copie(x)
        if len(t) > 100:
            yield d, t


def relier(p, listes=None, motif="Rupture|Tension"):
    """(date, vecteur binaire : médicament sur la liste avec ce statut) pour chaque copie.

    Par les codes officiels quand la copie les contient (depuis décembre 2026), sinon d'après le nom.
    """
    cat, pos = liens.Catalogue(p), {c: i for i, c in enumerate(p["cis"])}
    memo, out = {}, []
    for date, t in listes or copies():
        v = np.zeros(len(p), bool)
        for s, nom, cle, cis in zip(t["statut"], t["nom"], t["cle"], t["cis"]):
            if not re.match(motif, s):
                continue
            k = (nom, cle, cis)
            if k not in memo:
                memo[k] = [pos[c] for x in cis.split() if (c := x.rstrip("*")) in pos] if cis else cat.relier(nom, cle)
            v[memo[k]] = True
        out.append((date, v))
    if not listes:
        print(f"Copies lues : {len(out)} ; lignes de la page reliées à un médicament : {np.mean([bool(x) for x in memo.values()]):.0%}")
    return out


def matrices_page(p):
    """O : en rupture/tension à la fin du mois ; N : apparu ce mois-ci. NaN avant la première copie."""
    c = relier(p)
    O = np.full((len(p), len(MP)), np.nan, np.float32)
    N = O.copy()
    for j, m in enumerate(MP):
        avant = [v for d, v in c if d <= m.end_time]
        if not avant or m > c[-1][0].to_period("M"):
            continue
        O[:, j] = avant[-1]
        prec = [v for d, v in c if d < m.start_time]
        N[:, j] = avant[-1] & ~prec[-1] if prec else 0
    return O, N


def glisse_nan(A, k):
    return m6.glisse(np.nan_to_num(A), k) + np.where(np.isnan(A), np.nan, 0)


def variables_page(p, O, N):
    un = np.ones((len(p), 1), np.float32)
    fam = p["atc"].str[:4].where(p["atc"].str.len() >= 4, "?" + p["cis"])

    def part(A, g):   # part des autres médicaments du groupe qui sont touchés
        return (m6.par_groupe(A, g) - A) / np.maximum(m6.par_groupe(un, g) - 1, 1)

    n3 = (glisse_nan(N, 3) > 0) + np.where(np.isnan(N), np.nan, 0)
    nan = np.where(np.isnan(O), np.nan, 0)
    dern = np.maximum.accumulate(np.where(np.nan_to_num(O) > 0, np.arange(len(MP)), -1), axis=1)
    x = {"pg_passe": np.cumsum(np.nan_to_num(O), 1) + nan,   # mois passés sur la page
         "pg_depuis": np.where(dern < 0, 99, np.arange(len(MP)) - dern) + nan,
         "pg_nouv_3": n3, "pg_nouv_12": glisse_nan(N, 12),
         "pg_mol": part(O, p["cle"]), "pg_mol_nouv_3": part(n3, p["cle"]),
         "pg_fam": part(O, fam), "pg_fam_nouv_3": part(n3, fam), "pg_lab": part(O, p["lab"]),
         "pg_total": np.repeat(O.sum(0)[None, :], len(p), 0)}
    return {k: v.astype(np.float32) for k, v in x.items()}


def tableau(p, x, xp, O, t0, t1, L):
    """Médicaments absents de la page, pour les mois « maintenant » t0..t1 (indices de MP)."""
    i, t, X = m6.lignes(p, x, t0 - L, t1 - L, L)
    t = t + L
    X["mois_cible"] = [(MP[k].month % 12) + 1 for k in t]
    for k in VAR_PAGE:
        X[k] = xp[k][i, t]
    ok = O[i, t] == 0
    return i[ok], t[ok], X[ok].reset_index(drop=True)


def cible_page(N, i, t):
    return np.nan_to_num(np.stack([N[i, t + k] for k in (1, 2, 3)])).max(0) > 0


def mesurer(s, y, t, cle):
    """Chaque mois : part de justes parmi les 200 médicaments, et les 50 molécules, les plus à risque."""
    d = pd.DataFrame({"s": s, "y": y, "t": t, "cle": cle})
    m = d.groupby(["t", "cle"], as_index=False)[["s", "y"]].max()
    haut = lambda a, k: np.mean([g.nlargest(k, "s")["y"].mean() for _, g in a.groupby("t")])
    return {"AUC": roc_auc_score(y, s), "top 200 médicaments": haut(d, 200), "moyenne médic.": y.mean(),
            "top 50 molécules": haut(m, 50), "moyenne moléc.": m["y"].mean()}


FAM = {f: l for f, l in m6.FAMILLES.items() if f not in ("période", "type de médicament")}
FAM["déjà en rupture ces dernières années"] = ["pg_passe", "pg_depuis", "pg_nouv_3", "pg_nouv_12"]
FAM["autre marque de la même molécule en rupture"] = ["pg_mol", "pg_mol_nouv_3"]
FAM["médicaments de la même famille en rupture"] = ["pg_fam", "pg_fam_nouv_3"]
FAM["autres produits du laboratoire en rupture"] = ["pg_lab"]
TOUT = m6.VARIABLES + VAR_PAGE


# variables tirées du catalogue d'aujourd'hui (marques, laboratoires, générique, MITM, date d'autorisation, équivalents) :
# sur une année passée, elles connaissent déjà une partie de la suite, et leur apport fond quand l'année de test
# se rapproche de nous ; sans elles, le classement reste aussi bon (essai du 5 décembre 2026)
CATALOGUE = ["n_produits", "n_labos", "generique", "mitm", "homologue5", "amm"]

# choix validés par recherche/essais.py (trois années de test) : les signalements annuels arrivent avec un an de retard
# et n'apportent rien ; un modèle plus petit et plus régulier se trompe moins d'une année sur l'autre
RETENUES = [v for v in TOUT if not re.match("s_|mol_|sub|lab_|marche", v) and v not in CATALOGUE]
REGLAGES = {"num_leaves": 8, "min_child_samples": 400, "n_estimators": 400}
# appris une fois par mois (--ecrire), quand un mois de plus est complet ; servent à chaque passage (--prevoir)
MODELE, REGLAGE = m1.SORTIE / "modele7.txt", m1.SORTIE / "modele7.json"


def apprendre(X, y):
    return lgb.LGBMClassifier(**({"learning_rate": 0.04, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.7, "reg_lambda": 5,
                                  "verbose": -1, "random_state": 0, "n_jobs": 4} | REGLAGES)).fit(X, y)


def caler(s, y):
    """Pourcentages calés sur les années de test : risque = c × sigmoïde(a × logit(note) + b). Renvoie (a, b, logit(c)).

    Une régression logistique, avec un plafond c en plus : dans les tests, même les médicaments les mieux notés
    n'entraient sur la liste qu'environ une fois sur vingt, alors que la régression seule leur donnait jusqu'à 20 %.
    """
    x, y = m6.logit(s)[:, 0], np.asarray(y, float)

    def perte(q):
        r = np.clip(expit(q[2]) * expit(q[0] * x + q[1]), 1e-9, 1 - 1e-9)
        return -np.mean(y * np.log(r) + (1 - y) * np.log(1 - r))

    d = LogisticRegression(C=1e6).fit(x[:, None], y)   # point de départ : la régression sans plafond
    q = minimize(perte, [d.coef_[0][0], d.intercept_[0], -1.0], method="Nelder-Mead",
                 options={"maxiter": 4000, "xatol": 1e-6, "fatol": 1e-10}).x
    print(f"Calage : les risques plafonnent à {expit(q[2]):.1%}")
    return [float(v) for v in q]


def calibrer(q, s):
    return expit(q[2]) * expit(q[0] * m6.logit(s)[:, 0] + q[1])


def qualite(s, y, t, cle, k=200):
    """Justes parmi les k premiers de chaque mois, part des entrées vues, et la même chose au hasard."""
    j = v = h = 0.0
    mois = np.unique(t)
    for m in mois:
        o = np.where(t == m)[0]
        top = o[np.argsort(-s[o], kind="stable")[:k]]
        j, v, h = j + y[top].mean(), v + y[top].sum() / max(y[o].sum(), 1), h + y[o].mean()
    return {"auc": round(float(roc_auc_score(y, s)), 3), "justes": round(j / len(mois), 4), "vues": round(v / len(mois), 4),
            "hasard": round(h / len(mois), 4)}


def situation():
    """Tout ce que le modèle sait au mois « maintenant », celui de la dernière copie de la liste de l'ANSM."""
    p, tous, cip2cis, ventes = m6.charger_produits()
    M = m6.matrice_signalements(p, tous, cip2cis)
    O, N = matrices_page(p)
    dernier = int(np.where(~np.isnan(O).all(0))[0].max())
    L = max(11, dernier - (T - 1))
    S = max(5, dernier - (pd.Period(ventes["mois"].max(), "M") - MP[0]).n)
    print(f"Retards : signalements {L} mois, ventes {S} mois")
    x, xp = m6.construire(p, M, ventes, 12, L - S), variables_page(p, O, N)
    print("Mois courant :", MP[dernier], "; médicaments en rupture/tension :", int(np.nansum(O[:, dernier])))
    return p, O, N, dernier, L, x, xp


def ecrire_risques(sortie, arbres, q, p, O, dernier, L, x, xp):
    """Risque de chaque médicament absent de la liste, avec ses deux raisons principales."""
    i, t, X = tableau(p, x, xp, O, dernier, dernier, L)
    out = p.loc[i, ["cis", "nom", "substance", "lab", "cle", "atc"]].reset_index(drop=True)
    out["risque"] = calibrer(q, arbres.predict(X[RETENUES]))
    c = pd.DataFrame(arbres.predict(X[RETENUES], pred_contrib=True)[:, :-1], columns=RETENUES)
    cf = pd.DataFrame({f: c[[v for v in l if v in RETENUES]].sum(axis=1) for f, l in FAM.items() if set(l) & set(RETENUES)})
    out["raisons"] = [" ; ".join(r[r > 0.15].nlargest(2).index) for _, r in cf.iterrows()]
    # déjà en rupture : pas de prévision, on le dit
    deja = p[O[:, dernier] == 1][["cis", "nom", "substance", "lab", "cle", "atc"]].assign(risque=np.nan, raisons="")
    out = pd.concat([out.sort_values("risque", ascending=False), deja])
    out["periode"] = f"{MP[dernier + 1].strftime('%m/%Y')} à {MP[dernier + 3].strftime('%m/%Y')}"
    out.to_csv(sortie, index=False)
    print(f"{len(out)} médicaments, dont {len(deja)} déjà en rupture ou tension")


def prevoir():
    """À chaque passage : les arbres appris dans le mois, appliqués à la liste du jour."""
    reglage = json.loads(REGLAGE.read_text())
    arbres = lgb.Booster(model_file=str(MODELE))
    if arbres.feature_name() != RETENUES or reglage["variables"] != RETENUES:
        sys.exit("Le modèle enregistré ne correspond plus au code : relancer avec --ecrire.")
    p, O, _, dernier, L, x, xp = situation()
    ecrire_risques(RISQUES_DU_JOUR, arbres, reglage["calage"], p, O, dernier, L, x, xp)


def main():
    if "--prevoir" in sys.argv:
        return prevoir()
    p, O, N, dernier, L, x, xp = situation()
    # trois années de test, chacune apprise sur ce qui était connu avant elle ; elles servent aussi à caler les pourcentages
    notes, sc, yc = [], [], []
    for recul in (24, 12, 0):
        d2 = dernier - 3 - recul
        d1 = d2 - 11
        i, t, X = tableau(p, x, xp, O, DEBUT, d1 - 3, L)
        i2, t2, X2 = tableau(p, x, xp, O, d1, d2, L)
        y2 = cible_page(N, i2, t2)
        s = apprendre(X[RETENUES], cible_page(N, i, t)).predict_proba(X2[RETENUES])[:, 1]
        notes.append({"annee": f"{MP[d1].strftime('%m/%Y')} à {MP[d2].strftime('%m/%Y')}", **qualite(s, y2, t2, p["cle"].to_numpy()[i2])})
        sc.append(s)
        yc.append(y2)
        print(notes[-1])
    if "--ecrire" not in sys.argv:
        return
    q = caler(np.concatenate(sc), np.concatenate(yc))
    i, t, X = tableau(p, x, xp, O, DEBUT, dernier - 3, L)
    arbres = apprendre(X[RETENUES], cible_page(N, i, t)).booster_
    arbres.save_model(str(MODELE))
    REGLAGE.write_text(json.dumps({"variables": RETENUES, "calage": q, "appris_le": f"{pd.Timestamp.now():%Y-%m-%d}"}, indent=1))
    ecrire_risques(m1.SORTIE / "risques.csv", arbres, q, p, O, dernier, L, x, xp)
    (m1.SORTIE / "qualite.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
