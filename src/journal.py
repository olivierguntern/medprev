"""Journal des signaux : chaque source note ce qu'elle voit, avec la date, pour comparer les sources au fil du temps.

Une ligne par changement : un signal apparaît (« debut »), change de valeur pour l'ANSM (« change ») ou disparaît (« fin »).
Au tout premier passage, ce qui existe déjà est noté « deja » : on ne sait pas depuis quand, ces lignes ne comptent pas
dans la mesure de l'avance.

Fichiers : data/journal/AAAA-MM.csv (on ne fait qu'ajouter des lignes) et data/journal/etat.json (dernier état vu).
Chaque passage sur GitHub enregistre ces fichiers dans le dépôt : l'historique git date chaque ligne de façon vérifiable.
Lancé par construire.py --journal, après la construction du site : il relit exactement ce que le site affiche.

Sources :
  ansm               une ligne de la liste publique (valeur = statut ; debut et publie = dates données par l'ANSM)
  ventes             chute des ventes remboursées (détecteur)
  regle-voisins      molécule qui manque dans 2 pays voisins ou plus, avec peu de remplaçants en France (détecteur)
  voisins:<pays>     au moins une boîte de la molécule (code ATC) sur la liste de ce pays (valeur = nombre de boîtes)
  modele             risque de la molécule au-dessus du seuil affiché (valeur = risque le plus haut de ses médicaments)
  presse:<site>      article qui cite le médicament près des mots rupture, pénurie, tension (valeur = titre ; debut = date de
                     l'article). Un article ne « finit » pas : il est gardé 120 jours dans l'état, sans ligne « fin ».
  epidemie           alerte du site : syndromes grippaux en hausse rapide (valeur = cas des 4 dernières semaines contre les
                     4 précédentes ; debut = lundi de la dernière semaine publiée)
  fda-liste-rouge    usine bloquée à la frontière américaine (valeur = pays ; debut = date d'ajout donnée par la FDA). Pas de
                     molécule ici : le lien passe par les certificats EDQM, dans recherche/usines.py.
Une source ajoutée après l'ouverture du journal (AJOUTEES) note « deja » à son premier passage, comme au tout premier.
"""
import csv
import json
from datetime import datetime, timedelta

import ansm
import epidemie
import liste_rouge
import presse
import voisins
from chemins import PUBLIC, RACINE

DOSSIER = RACINE / "data" / "journal"
ETAT = DOSSIER / "etat.json"
COLONNES = ["vu_le", "source", "evenement", "id", "cle", "nom", "valeur", "debut", "publie", "lien"]
PRUDENCE = 20   # une source qui passe de 20 signaux ou plus à zéro n'a sans doute pas été lue : on ne note rien pour elle
ARTICLES = timedelta(days=120)
AJOUTEES = {"epidemie", "fda-liste-rouge",   # sources ajoutées le 6 décembre 2026
            "voisins:Belgique"}               # 10 décembre 2026 (son premier passage avait été noté « debut » par erreur)


def lire_json(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def signaux():
    """{source: {id: {cle, nom, valeur, debut, publie, lien}}} d'après les fichiers du site et des sources."""
    meds = lire_json(PUBLIC / "medicaments.json", [])
    cle_de = {m["i"]: m.get("c", "") for m in meds}
    out = {"ansm": {}, "ventes": {}, "regle-voisins": {}, "modele": {}}
    for x in lire_json(PUBLIC / "liste.json", []):
        lien = x.get("l", "")
        out["ansm"][lien.rsplit("/", 1)[-1] or x["n"]] = {
            "cle": x.get("c", ""), "nom": x["n"], "valeur": x["s"], "debut": x.get("dd", ""), "publie": x.get("dp", ""),
            "lien": "https://ansm.sante.fr" + lien if lien.startswith("/") else lien}
    for x in lire_json(PUBLIC / "possibles.json", []):
        # le plus petit code de la molécule, et non le premier affiché : l'ordre suit les risques, qui changent
        # à chaque passage, et la même alerte était notée « fin » puis « debut » sous un autre code
        cis = min(x.get("t") or [""])
        out["ventes" if x.get("v") else "regle-voisins"][cis] = {
            "cle": cle_de.get(cis, ""), "nom": x["n"], "valeur": " ; ".join(x.get("r", []))}
    infos = (lire_json(PUBLIC / "infos.json", [{}]) or [{}])[0]
    seuil = infos.get("seuil", ansm.SEUIL)
    for m in meds:
        if m.get("c") and isinstance(m.get("r"), (int, float)) and m["r"] >= seuil:
            v = out["modele"].setdefault(m["c"], {"cle": m["c"], "nom": m["n"], "valeur": 0})
            if m["r"] > v["valeur"]:
                v.update(nom=m["n"], valeur=m["r"])
    for v in out["modele"].values():
        v["valeur"] = f"{v['valeur']:.4f}"
    # les listes des pays voisins sont rangées par code ATC : on retrouve la molécule française correspondante
    try:
        r = ansm.lire_risques()
        cle_atc = r[r["atc"] != ""].groupby("atc")["cle"].agg(lambda s: s.value_counts().index[0]).to_dict()
    except (OSError, KeyError, ValueError):
        cle_atc = {}
    for atc, pays in lire_json(voisins.SORTIE, {}).get("atc", {}).items():
        for p, n in pays.items():
            if n:
                out.setdefault("voisins:" + p, {})[atc] = {"cle": cle_atc.get(atc, ""), "nom": atc, "valeur": str(n)}
    if epidemie.SORTIE.exists():
        e, alerte = lire_json(epidemie.SORTIE, {}), epidemie.alerte()
        out["epidemie"] = {"syndromes-grippaux": {"cle": "", "nom": "Syndromes grippaux en hausse rapide", "valeur": f"{e['recent']} contre {e['avant']}",
                                                  "debut": e["semaine"], "lien": "https://www.sentiweb.fr"}} if alerte else {}
    if usines := lire_json(liste_rouge.SORTIE, {}).get("usines"):
        out["fda-liste-rouge"] = {i: {"cle": "", "nom": u["usine"], "valeur": u["code_pays"], "debut": u["date"], "lien": liste_rouge.URL}
                                  for i, u in usines.items()}
    for lien, a in lire_json(presse.SORTIE, {}).items():
        x = {"valeur": a["titre"], "debut": a["date"], "lien": lien}
        for cle, nom in a["cles"] or [("", "")]:   # article sans médicament reconnu : gardé pour améliorer la recherche
            out.setdefault("presse:" + a["site"], {})[lien + ("#" + cle if cle else "")] = {"cle": cle, "nom": nom, **x}
    return out


def comparer(avant, maintenant, vu_le, premier):
    """Lignes du journal entre deux états. Pour l'ANSM, un changement de statut est noté ; ailleurs, seuls début et fin."""
    lignes = []
    for source in sorted(set(avant) | set(maintenant)):
        a, m = avant.get(source, {}), maintenant.get(source, {})
        if source.startswith("presse:"):   # un article reste vrai : pas de « fin », on l'oublie au bout de 120 jours
            limite = datetime.fromisoformat(vu_le) - ARTICLES
            a = {i: x for i, x in a.items() if not x.get("debut") or datetime.fromisoformat(x["debut"]) >= limite}
            maintenant[source] = m = {**a, **m}
        elif len(a) >= PRUDENCE and not m:
            print(f"Journal : source « {source} » vide ce passage, rien n'est noté pour elle")
            maintenant[source] = a
            continue
        nouvelle = source in AJOUTEES and source not in avant
        for i in sorted(set(a) | set(m)):
            if i in m and i not in a:
                ev = "deja" if premier or nouvelle else "debut"
            elif i in a and i not in m:
                ev = "fin"
            elif source == "ansm" and a[i]["valeur"] != m[i]["valeur"]:
                ev = "change"
            else:
                continue
            x = m.get(i) or a[i]
            lignes.append({"vu_le": vu_le, "source": source, "evenement": ev, "id": i, **{k: x.get(k, "") for k in COLONNES[4:]}})
    return lignes


def noter(maintenant=None, vu_le=None):
    """Compare au dernier passage, ajoute les changements au fichier du mois, garde le nouvel état. Rend le nombre de lignes."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    vu_le = vu_le or datetime.now(ansm.PARIS).isoformat(timespec="seconds")
    maintenant = signaux() if maintenant is None else maintenant
    premier = not ETAT.exists()
    lignes = comparer(lire_json(ETAT, {}), maintenant, vu_le, premier)
    if lignes:
        f = DOSSIER / (vu_le[:7] + ".csv")
        neuf = not f.exists()
        with f.open("a", newline="", encoding="utf-8") as sortie:
            w = csv.DictWriter(sortie, COLONNES)
            if neuf:
                w.writeheader()
            w.writerows(lignes)
    tmp = ETAT.with_suffix(".tmp")
    tmp.write_text(json.dumps(maintenant, ensure_ascii=False, sort_keys=True, indent=0), encoding="utf-8")
    tmp.replace(ETAT)
    return len(lignes)


if __name__ == "__main__":
    print("Journal :", noter(), "lignes ajoutées")
