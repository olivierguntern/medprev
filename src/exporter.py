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
import pharmacies
from chemins import PAGE, PUBLIC
from usages import usage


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


def medicaments(d, etats):
    """Un enregistrement par médicament ; l'usage est le même pour toute une molécule."""
    fort, u, out = set(d[d["risque"] >= ansm.SEUIL]["cle"]), {}, []
    for r in d.sort_values("risque", ascending=False).itertuples():
        if r.cle not in u:   # notice pour les molécules à risque, famille officielle pour les autres
            u[r.cle] = usage(r.cis if r.cle in fort else "", r.atc)
    for r in d.itertuples():
        out.append({"i": r.cis, "n": r.nom, "m": r.substance.lower().replace("|", " + "), "c": r.cle, "f": r.atc[:4], "s": etats.get(r.cis, ""),
                    "r": None if pd.isna(r.risque) else round(r.risque, 4), "p": r.raisons, "u": u[r.cle]})
    return out


def flux(liste, n=60):
    """Flux RSS des derniers changements de la liste officielle."""
    jour = lambda x: datetime.strptime(x["d"], "%d/%m/%Y").astimezone()
    items = []
    for x in sorted((x for x in liste if x["d"]), key=jour, reverse=True)[:n]:
        guid = hashlib.sha256(f"{x['s']}|{x['n']}|{x['d']}".encode()).hexdigest()[:20]
        lien = "https://ansm.sante.fr" + x["l"] if x["l"].startswith("/") else ansm.URL
        items.append(f"<item><title>{escape(x['s'] + ' : ' + x['n'])}</title><link>{escape(lien)}</link>"
                     f"<guid isPermaLink=\"false\">{guid}</guid><pubDate>{format_datetime(jour(x))}</pubDate>"
                     f"<description>{escape('Usage : ' + x['u'] if x['u'] else '')}</description></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>MedPrev</title>'
            f"<link>{escape(os.environ.get('RUPTURES_URL') or ansm.URL)}</link><description>Ruptures, tensions, arrêts et retours de médicaments en France</description>"
            "<language>fr</language>\n" + "\n".join(items) + "\n</channel></rss>\n")


def main():
    shutil.copytree(PAGE, PUBLIC, dirs_exist_ok=True)
    d, off = ansm.lire_risques(), ansm.situation_officielle()[0]
    avec = dict(zip(off["nom"], ansm.avec_usage(d, off, off["nom"]), strict=True))
    liste = [{"s": r.statut.split()[0], "d": r.date, "n": r.nom, "c": r.cle, "u": avec[r.nom].partition("\n   Usage : ")[2], "l": r.lien}
             for r in off.itertuples()]
    ecrire("liste.json", liste)
    ecrire("medicaments.json", medicaments(d, declares(off)))
    possibles = detecteur.detecter(d, off, detecteur.lire_chutes(), detecteur.voisins_par_atc())
    ecrire("possibles.json", [{"n": x["nom"], "t": x["tous"], "u": usage(x["cis"], x["atc"]), "r": detecteur.raisons(x), "v": "avant" in x}
                              for x in possibles])
    ecrire("infos.json", [{"periode": d["periode"].iat[0], "moyenne": round(float(d["risque"].mean()), 4), "seuil": ansm.SEUIL,
                           "lu": ansm.lue_le().isoformat(),
                           "releve": f"{ansm.lue_le():%d/%m/%Y à %H h %M}"}])
    if pharmacies.SORTIE.exists():
        shutil.copy(pharmacies.SORTIE, PUBLIC / "pharmacies.json")
    (PUBLIC / "flux.xml").write_text(flux(liste), encoding="utf-8")


if __name__ == "__main__":
    main()
