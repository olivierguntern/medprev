"""Quand une marque entre sur la liste de l'ANSM, les autres marques de la même molécule suivent-elles dans les 3 mois ?

PYTHONPATH=src python recherche/meme_molecule.py
Copies de la liste depuis 2021. Autres marques = médicaments de la même molécule (clé) pas encore sur la liste ce mois-là.
Comparaison : les mêmes médicaments les mois où aucune marque de leur molécule n'est entrée.
"""
import numpy as np
import pandas as pd
import scipy.sparse as sp

import modele7 as m7


def main():
    p, O, N, dernier, L, x, xp = m7.situation()
    codes, _ = pd.factorize(p["cle"])
    taille = np.bincount(codes)[codes]   # nombre de médicaments de la molécule
    sur_liste, entre = np.nan_to_num(O) > 0, np.nan_to_num(N) > 0
    suite = np.zeros_like(entre)   # entre sur la liste dans les 3 mois qui suivent
    for k in (1, 2, 3):
        suite[:, :-k] |= entre[:, k:]
    G = sp.csr_matrix((np.ones(len(codes)), (codes, np.arange(len(codes)))))
    declenche = (G @ entre.astype(np.float32) > 0)[codes]   # une marque de la molécule vient d'entrer ce mois-ci
    connu = ~np.isnan(O)
    premier = int(np.where(connu.any(0))[0].min())
    mois = np.zeros_like(sur_liste)
    mois[:, premier + 1:dernier - 2] = True
    ok = mois & connu & ~sur_liste & ~entre
    print("Mois observés :", m7.MP[premier + 1], "à", m7.MP[dernier - 3])
    for nom, filtre in (("toutes les molécules", taille > 1), ("molécules de 2 à 5 médicaments", (taille > 1) & (taille <= 5))):
        a, b = ok & declenche & filtre[:, None], ok & ~declenche & filtre[:, None]
        delai = [next(k for k in (1, 2, 3) if entre[i, t + k]) for i, t in zip(*np.where(a & suite))]
        print(f"{nom} : après l'entrée d'une marque {suite[a].mean():.1%} (sur {a.sum()}), en temps normal {suite[b].mean():.2%} "
              f"(sur {b.sum()}), soit x{suite[a].mean() / suite[b].mean():.1f} ; entrées au 1er, 2e, 3e mois : {np.bincount(delai, minlength=4)[1:]}")


if __name__ == "__main__":
    main()
