"""Pénuries possibles que personne n'a déclarées à l'ANSM, pour tous les médicaments. Sans LLM, sans saisie.

Deux indices :
- ventes : les boîtes remboursées de toute la France, toutes marques réunies, ont chuté de moitié ou plus
  (par rapport à l'année d'avant et aux mêmes mois un an plus tôt). Publiées avec 2 à 8 mois de retard ;
- voisins : la molécule manque en ce moment dans au moins 2 pays parmi la Belgique, l'Espagne et l'Italie, et la France n'a que 5 médicaments ou moins pour la remplacer.
"""
import json
import re

import numpy as np
import pandas as pd

import modele1 as m1
import modele6 as m6
import voisins
from chemins import RACINE

CHUTES = RACINE / "resultats" / "chutes.json"
CHUTE = 0.5          # ventes divisées par 2 ou plus
BOITES = 500         # par mois, en temps normal
PEU = 5
EPIDEMIES = ("J05", "J07", "J06")   # antiviraux, vaccins, anticorps : les ventes suivent les épidémies
FORMES = {"collyre": "collyre", "suppositoire": "suppositoire", "comprime": "oral", "gelule": "oral", "capsule": "oral",
          "sirop": "buvable", "suspension": "buvable", "solution": "buvable", "granule": "buvable", "poudre": "buvable",
          "creme": "peau", "gel": "peau", "pommade": "peau"}


def forme(f, voie):
    f, voie = m6.norme(f), m6.norme(voie)
    if re.search("inject|vein|perfusion|cutanee|muscul", f + " " + voie) and "pommade" not in f and "creme" not in f and "gel" not in f.split():
        return "injectable"
    return next((v for k, v in FORMES.items() if k in f), f[:12])


def effondrements(ventes, groupe):
    """Groupes dont les 3 derniers mois de ventes sont tombés sous CHUTE.

    ventes : boîtes par médicament (lignes) et par mois (colonnes, au moins 15) ; groupe : médicament -> groupe.
    On compare à l'année d'avant ET aux mêmes mois un an plus tôt, pour ne pas confondre avec la saison.
    """
    B = ventes.groupby(ventes.index.map(groupe)).sum()
    s3 = B.T.rolling(3).sum().T.to_numpy()
    normal = np.median(s3[:, -13:-3], axis=1)   # 3 mois glissants
    r = np.maximum(s3[:, -1] / np.maximum(normal, 1), s3[:, -1] / np.maximum(s3[:, -13], 1))
    t = pd.DataFrame({"avant": np.round(normal / 3).astype(int), "apres": np.round(s3[:, -1] / 3).astype(int)}, index=B.index)
    return t[(normal >= 3 * BOITES) & (r < CHUTE)]


def explication(boites, cip, fin):
    """Pourquoi les ventes d'un groupe ont chuté, si ce n'est pas une pénurie. Chaîne vide si rien ne l'explique.

    boites : ventes de l'année d'avant par boîte (code CIP13) ; cip : lignes de CIS_CIP_bdpm du groupe ; fin : dernier mois connu.
    """
    actif = cip["etat"].eq("Déclaration de commercialisation")
    rembourse = cip["taux"].fillna("").str.contains(r"\d")
    recent = (fin - pd.to_datetime(cip["date"], format="%d/%m/%Y", errors="coerce")).dt.days.between(-180, 550)
    if not (actif & rembourse).any():
        return "plus remboursé"
    if (actif & ~rembourse & recent).any():
        return "nouvelle boîte non remboursée"   # les boîtes sortent du comptage, sans manquer pour autant
    if boites.reindex(cip.loc[~actif, "cip13"]).sum() > 0.5 * boites.sum():
        return "boîte remplacée ou arrêtée"
    return ""


def chutes():
    """Écrit les groupes (molécule + forme) dont les ventes se sont effondrées sur les 3 derniers mois connus."""
    p, tous, _, v = m6.charger_produits()
    compo = m1.lire_bdpm("CIS_COMPO_bdpm.txt", ["cis", "element", "code", "substance", "dosage", "ref", "nature", "lien"])
    sa = compo[compo["nature"] == "SA"].groupby("cis")["substance"].agg(lambda x: "|".join(sorted(set(x))))
    cle = tous["cis"].map(sa).fillna("").map(m6.cle_mol).map(m6.retenue).fillna("?" + tous["cis"])
    g = dict(zip(tous["cis"], cle + "/" + [forme(a, b) for a, b in zip(tous["forme"], tous["voie"])]))
    cip = m1.lire_bdpm("CIS_CIP_bdpm.txt", ["cis", "cip7", "lib", "st", "etat", "date", "cip13", "agr", "taux"] + list("abcd"))
    cip["g"] = cip["cis"].map(g)

    mois = pd.period_range(v["mois"].min(), v["mois"].max(), freq="M").astype(str)
    w = v.groupby(["cis", "mois"])["boites"].sum().unstack().reindex(columns=mois).fillna(0).clip(lower=0)
    bas, fin = effondrements(w, g), pd.Period(mois[-1], "M").end_time
    p["g"], av = p["cis"].map(g), w.iloc[:, -15:-3].sum(axis=1)
    par_boite = v[v["mois"].isin(mois[-15:-3])].groupby("cip13")["boites"].sum()
    out = []
    for k, l in p[p["g"].isin(bas.index)].groupby("g"):
        c = cip[cip["g"] == k]
        if l["atc"].str.startswith(EPIDEMIES).any() or explication(par_boite.reindex(c["cip13"]).dropna(), c, fin):
            continue
        tete = l.loc[l["cis"].map(av).fillna(0).idxmax()]
        out.append({"cis": tete["cis"], "nom": tete["nom"], "cle": tete["cle"], "atc": tete["atc"], "tous": list(l["cis"]),
                    "avant": int(bas.loc[k, "avant"]), "apres": int(bas.loc[k, "apres"])})
    CHUTES.write_text(json.dumps({"mois": [mois[-3], mois[-1]], "liste": out}, ensure_ascii=False))


def voisins_par_atc():
    return json.loads(voisins.SORTIE.read_text())["atc"] if voisins.SORTIE.exists() else {}


def lire_chutes():
    if not CHUTES.exists():   # refait chaque mois par construire.py
        chutes()
    return json.loads(CHUTES.read_text())


def detecter(d, off, c, v):
    """d : lire_risques(), off : liste de l'ANSM, c : lire_chutes(), v : voisins_par_atc(). Indices les plus forts d'abord."""
    declare = set(off["cle"].map(m6.retenue)) | set(d[d["risque"].isna()]["cle"])
    out = {}
    for x in c["liste"]:
        if x["cle"] not in declare:
            out[x["cle"]] = {**x, "pays": sorted(v.get(x["atc"], {})), "mois": c["mois"]}
    for atc, l in d[d["atc"].str.len() == 7].groupby("atc"):
        pays, t = sorted(v.get(atc, {})), l.iloc[0]
        if len(pays) >= 2 and len(l) <= PEU and not set(l["cle"]) & (declare | set(out)):
            out[t["cle"]] = {"cis": t["cis"], "nom": t["nom"], "cle": t["cle"], "atc": atc, "tous": list(l["cis"]), "pays": pays}
    # la même marque peut figurer sur la liste sous un autre nom de molécule
    marques = {m6.norme(n).split()[0] for n in off["nom"] if m6.norme(n)}
    out = {k: x for k, x in out.items() if m6.norme(x["nom"]).split()[0] not in marques}
    return sorted(out.values(), key=lambda x: (-("avant" in x), -len(x["pays"]), x["nom"]))


MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def raisons(x):
    out = []
    if "avant" in x:
        (_, m1_), (b, m2_) = (k.split("-") for k in x["mois"])
        de = lambda m: ("d'" if m[0] in "ao" else "de ") + m
        nb = lambda n: f"{n:,}".replace(",", " ")
        out.append(f"Ventes en France : {nb(x['apres'])} boîtes par mois {de(MOIS[int(m1_) - 1])} à {MOIS[int(m2_) - 1]} {b}, "
                   f"contre {nb(x['avant'])} d'habitude")
    if x["pays"]:
        out.append("Manque aussi en ce moment : " + ", ".join(x["pays"]))
    return out


if __name__ == "__main__":
    import ansm
    for x in detecter(ansm.lire_risques(), ansm.situation_officielle()[0], lire_chutes(), voisins_par_atc()):
        print(f"{x['nom'][:62]:62}", f"{x['avant']} -> {x['apres']} boîtes/mois" if "avant" in x else "", ", ".join(x["pays"]))
