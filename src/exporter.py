"""Fabrique le site (dossier public/) : pages, données en JSON et flux RSS. Aucune donnée personnelle."""
import hashlib
import json
import os
import shutil
from datetime import datetime
from email.utils import format_datetime
from xml.sax.saxutils import escape

import pandas as pd

import ansm
import detecteur
import epidemie
import fiches
import notices
import pharmacies
import usages
from modele6 import charger_produits, retenue
from chemins import PAGE, PUBLIC


def ecrire(nom, lignes):
    tmp = PUBLIC / (nom + ".tmp")
    tmp.write_text("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in lignes) + "\n]\n", encoding="utf-8")
    tmp.replace(PUBLIC / nom)
    print(nom, len(lignes))


def declares(off):
    """{médicament: statut du jour}, par les codes officiels seulement : mieux vaut ne rien dire que se tromper de marque.

    Étoile après le statut : seulement certaines boîtes du médicament.
    """
    e = {}
    for s in ("Arrêt", "Tension", "Rupture"):   # le plus grave en dernier
        for codes in off["cis"][off["statut"].str.startswith(s)]:
            e |= {c.rstrip("*"): s + "*" * c.endswith("*") for c in codes.split()}
    return e


def par_le_nom(off, d, etats):
    """Entrées récentes de l'ANSM, encore sans codes officiels : le calcul les relie déjà par le nom (risque vide), le site
    doit donc les montrer aussi. Statut repris de la ligne de la même molécule, le plus grave s'il y en a plusieurs."""
    sans = off[(off["cis"].str.strip() == "") & off["statut"].str.match("Rupture|Tension")]
    grave = {}
    for s in ("Tension", "Rupture"):   # le plus grave en dernier
        grave |= dict.fromkeys(sans["cle"][sans["statut"].str.startswith(s)], s)
    return {r.cis: grave[r.cle] for r in d.itertuples() if pd.isna(r.risque) and r.cis not in etats and r.cle in grave}


def usages_propres():
    """{médicament: phrase de SA notice}. Jamais celle d'une autre marque : le même principe actif peut soigner autre chose."""
    vieux = json.loads(usages.CACHE.read_text(encoding="utf-8")) if usages.CACHE.exists() else {}
    return vieux | {c: x["usage"] for c, x in notices.lues().items() if x["usage"]}


def medicaments(d, etats, u):
    """Un enregistrement par médicament."""
    return [{"i": r.cis, "n": r.nom, "m": r.substance.lower().replace("|", " + "), "c": r.cle, "f": r.atc[:4], "s": etats.get(r.cis, ""),
             "r": None if pd.isna(r.risque) else round(r.risque, 4), "p": r.raisons, "u": u.get(r.cis, ""),
             **({"e": 1} if epidemie.expose(r.atc) else {})} for r in d.itertuples()]


def officielle(off, u, fi):
    """Liste de l'ANSM, avec sa fiche (retour prévu, cause...). Usage : notice d'un des médicaments cités, sinon domaine de l'ANSM."""
    out = []
    for r in off.itertuples():
        f = fi.get(r.lien.rsplit("/", 1)[-1], {})
        out.append({"s": r.statut.split()[0], "d": r.date, "n": r.nom, "c": retenue(r.cle), "l": r.lien,
                    "u": next((u[c] for x in r.cis.split() if u.get(c := x.rstrip("*"))), "") or r.domaine.lower(),
                    "dd": f.get("debut", ""), "dp": f.get("publie", ""), "rt": f.get("retour", ""), "vi": f.get("ville", ""),
                    "ho": f.get("hopital", ""), "ca": f.get("cause", "")})
    return out


# mots du site, compris par tout le monde
MOTS = {"Rupture": "En rupture", "Tension": "Difficile à trouver", "Arrêt": "Arrêt de vente", "Remise": "De nouveau disponible"}


def flux(liste, n=60):
    """Flux RSS des derniers changements de la liste officielle."""
    jour = lambda x: datetime.strptime(x["d"], "%d/%m/%Y").astimezone()
    items = []
    for x in sorted((x for x in liste if x["d"]), key=jour, reverse=True)[:n]:
        guid = hashlib.sha256(f"{x['s']}|{x['n']}|{x['d']}".encode()).hexdigest()[:20]
        lien = "https://ansm.sante.fr" + x["l"] if x["l"].startswith("/") else ansm.URL
        items.append(f"<item><title>{escape(MOTS.get(x['s'], x['s']) + ' : ' + x['n'])}</title><link>{escape(lien)}</link>"
                     f"<guid isPermaLink=\"false\">{guid}</guid><pubDate>{format_datetime(jour(x))}</pubDate>"
                     f"<description>{escape('Usage : ' + x['u'] if x['u'] else '')}</description></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>MedPrev</title>'
            f"<link>{escape(os.environ.get('RUPTURES_URL') or ansm.URL)}</link><description>Ruptures, tensions, arrêts et retours de médicaments en France</description>"
            "<language>fr</language>\n" + "\n".join(items) + "\n</channel></rss>\n")


def calcul_le():
    """Date du calcul des risques affichés : ce passage, ou à défaut le dernier apprentissage du mois."""
    if ansm.RISQUES_DU_JOUR.exists():
        d = datetime.fromtimestamp(ansm.RISQUES_DU_JOUR.stat().st_mtime, ansm.PARIS)
    elif (f := ansm.RISQUES.with_name("previsions_le.txt")).exists():
        d = datetime.fromisoformat(f.read_text().strip())
    else:
        return None
    return f"{d:%d/%m/%Y à %H h %M}"


def main():
    shutil.copytree(PAGE, PUBLIC, dirs_exist_ok=True)
    p = charger_produits()[0].set_index("cis")
    d, off = ansm.lire_risques(), ansm.situation_officielle()[0]
    for c in ("cle", "atc"):   # les prévisions peuvent dater d'un mois : molécules et familles selon les règles du jour
        d[c] = d["cis"].map(p[c]).fillna(d[c])
    u = usages_propres()
    liste = officielle(off, u, fiches.lire())
    ecrire("liste.json", liste)
    etats = declares(off)
    ecrire("medicaments.json", medicaments(d, etats | par_le_nom(off, d, etats), u))
    possibles = detecteur.detecter(d, off, detecteur.lire_chutes(), detecteur.voisins_par_atc())
    ecrire("possibles.json", [{"n": x["nom"], "t": x["tous"], "u": u.get(x["cis"], ""), "r": detecteur.raisons(x), "v": "avant" in x}
                              for x in possibles])
    q = json.loads((ansm.RISQUES.parent / "qualite.json").read_text()) if (ansm.RISQUES.parent / "qualite.json").exists() else []
    ecrire("infos.json", [{"q": [min(round(200 * x["justes"]) for x in q), max(round(200 * x["justes"]) for x in q),
                                 min(round(100 * x["vues"]) for x in q), max(round(100 * x["vues"]) for x in q)] if q else None,
                           "periode": d["periode"].iat[0], "moyenne": round(float(d["risque"].mean()), 4), "seuil": ansm.SEUIL,
                           "lu": ansm.lue_le().isoformat(), "calcul": calcul_le(),
                           "releve": f"{ansm.lue_le():%d/%m/%Y à %H h %M}", "epi": epidemie.alerte()}])
    if (ansm.RISQUES.parent / "qualite.json").exists():
        shutil.copy(ansm.RISQUES.parent / "qualite.json", PUBLIC / "qualite.json")
    if pharmacies.SORTIE.exists():
        shutil.copy(pharmacies.SORTIE, PUBLIC / "pharmacies.json")
    (PUBLIC / "flux.xml").write_text(flux(liste), encoding="utf-8")


if __name__ == "__main__":
    main()
