"""Outils communs pour tester une source « en amont » de la liste de l'ANSM : épidémies, commerce extérieur, usines…

La liste de l'ANSM sert seulement de juge : une source compte si les médicaments qu'elle désigne entrent ensuite sur la liste.
- effet : à mois égal, les médicaments exposés entrent-ils plus souvent sur la liste dans les 3 mois quand le signal est allumé ?
  Rapport observé / attendu, l'attendu venant des médicaments non exposés le même mois : l'hiver, les grandes mises à jour de
  la liste, etc. touchent les deux groupes et s'annulent. Marge à 95 % en tirant au sort les molécules.
- gain : le modèle du site, avec et sans les variables de la source, sur les trois années de test ; écart et sa marge.
"""
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

import fiabilite
import modele7 as m7

CACHE = Path(__file__).resolve().parent.parent / "data" / "amont"
AGENT = "ruptures-medicaments/1.0"


def telecharger(url, nom, jours=7):
    """Copie locale d'une adresse, gardée quelques jours : ces séries ne changent qu'une fois par semaine ou par mois."""
    f = CACHE / nom
    if f.exists() and time.time() - f.stat().st_mtime < jours * 86400:
        return f.read_bytes()
    CACHE.mkdir(parents=True, exist_ok=True)
    for essai in range(5):   # serveurs qui limitent le nombre de requêtes : on attend et on réessaie
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"}), timeout=600) as r:
                b = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or essai == 4:
                raise
            time.sleep(30 * (essai + 1))
    time.sleep(5)
    f.write_bytes(b)
    return b


def contexte():
    """Situation du modèle ; cases éligibles (médicament × mois connu, pas sur la liste, n'y entrant pas ce mois-ci) ; entrées à 3 mois."""
    sit = m7.situation()
    O, N, dernier = sit[1], sit[2], sit[3]
    sur_liste, entre = np.nan_to_num(O) > 0, np.nan_to_num(N) > 0
    suite = np.zeros_like(entre)
    for k in (1, 2, 3):
        suite[:, :-k] |= entre[:, k:]
    connu = ~np.isnan(O)
    premier = int(np.where(connu.any(0))[0].min())
    fenetre = np.zeros_like(entre)
    fenetre[:, premier + 1:dernier - 2] = True
    return sit, fenetre & connu & ~sur_liste & ~entre, suite


def expose(p, prefixes):
    """Médicaments dont le code ATC commence par l'un de ces préfixes."""
    return p["atc"].fillna("").str.match("|".join(map(re.escape, prefixes))).to_numpy()


def mensuel(s):
    """Série mensuelle (index en mois) alignée sur les mois du modèle."""
    return s.reindex(m7.MP).to_numpy(float)


def effet(exp, signal, ok, suite, cles, n=500):
    """exp : médicaments exposés ; signal : allumé ou non, par mois ou par médicament et par mois."""
    signal = np.broadcast_to(signal, ok.shape)
    temoin = ok & ~exp[:, None]
    taux = suite.sum(0, where=temoin) / np.maximum(temoin.sum(0), 1)   # entrées à 3 mois des non exposés, mois par mois
    code, u = pd.factorize(pd.Series(cles).fillna("?"))
    t = np.zeros((len(u), 4))   # par molécule : observé et attendu, signal allumé puis éteint
    for j, s in enumerate((signal, ~signal)):
        ii, tt = np.where(ok & exp[:, None] & s)
        np.add.at(t[:, 2 * j], code[ii], suite[ii, tt])
        np.add.at(t[:, 2 * j + 1], code[ii], taux[tt])
    t = t[t[:, 1] + t[:, 3] > 0]

    def rapport(w):
        s = w @ t
        with np.errstate(divide="ignore", invalid="ignore"):
            return (s[0] / s[1]) / (s[2] / s[3])

    rng = np.random.default_rng(0)
    tirages = [rapport(np.bincount(rng.integers(0, len(t), len(t)), minlength=len(t))) for _ in range(n)]
    s = t.sum(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return {"entrées, allumé": int(s[0]), "obs/att allumé": s[0] / s[1], "entrées, éteint": int(s[2]), "obs/att éteint": s[2] / s[3],
                "rapport": rapport(np.ones(len(t))), "bas": np.nanpercentile(tirages, 2.5), "haut": np.nanpercentile(tirages, 97.5)}


def gain(sit, nouvelles, n=100):
    """Modèle du site avec et sans les nouvelles variables (tableaux médicament × mois), sur les trois années de test."""
    p, O, N, dernier, L, x, xp = sit
    cles, lignes = p["cle"].fillna("?").to_numpy(), []
    for recul in (24, 12, 0):
        d2 = dernier - 3 - recul
        d1 = d2 - 11
        i, t, X = m7.tableau(p, x, xp, O, m7.DEBUT, d1 - 3, L)
        i2, t2, X2 = m7.tableau(p, x, xp, O, d1, d2, L)
        for k, A in nouvelles.items():
            X[k], X2[k] = A[i, t], A[i2, t2]
        y, y2 = m7.cible_page(N, i, t), m7.cible_page(N, i2, t2)
        s = {nom: m7.apprendre(X[v], y).predict_proba(X2[v])[:, 1] for nom, v in (("sans", m7.RETENUES), ("avec", m7.RETENUES + list(nouvelles)))}
        un = np.ones(len(y2))
        a, b = (np.array(fiabilite.mesures(s[k], y2, t2, un)) for k in ("sans", "avec"))
        rng, (code, u) = np.random.default_rng(0), pd.factorize(cles[i2])
        ecarts = []
        for _ in range(n):   # mêmes molécules tirées pour les deux modèles : marge de l'écart lui-même
            w = np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)).astype(float)[code]
            g = w > 0
            ecarts.append(np.array(fiabilite.mesures(s["avec"][g], y2[g], t2[g], w[g])) - np.array(fiabilite.mesures(s["sans"][g], y2[g], t2[g], w[g])))
        bas, haut = np.percentile(ecarts, [2.5, 97.5], axis=0)
        lignes.append({"test": f"{m7.MP[d1]} à {m7.MP[d2]}", "AUC sans": a[0], "AUC avec": b[0], "justes sans": a[1], "justes avec": b[1],
                       "écart justes": b[1] - a[1], "bas": bas[1], "haut": haut[1], "vues sans": a[2], "vues avec": b[2],
                       "écart vues": b[2] - a[2], "bas ": bas[2], "haut ": haut[2]})
        print(lignes[-1], flush=True)
    return pd.DataFrame(lignes)
