"""Met le site à jour. À lancer une fois par jour sur le serveur.

  python src/construire.py              lit les listes du jour et refait public/
  python src/construire.py --en-ligne   pareil, mais refuse si les mentions légales ne sont pas remplies
  python src/construire.py --journal    note aussi les signaux du jour dans data/journal (passage officiel seulement)

Recalcule les risques avec la liste du jour. Une fois par mois, télécharge aussi les données de fond et réapprend (environ 5 minutes).
Code de sortie 1 si la liste de l'ANSM n'a pas pu être lue depuis 3 jours : le site ne serait plus fiable.
"""
import subprocess
import sys
from datetime import datetime

import ansm
import detecteur
import epidemie
import exporter
import fiches
import journal
import liste_rouge
import maj_donnees
import pharmacies
import presse
import voisins
from chemins import CODE, PAGE, PUBLIC

FAITES = ansm.RISQUES.with_name("previsions_le.txt")


def mentions_manquantes():
    return [f.name for f in PAGE.glob("*.html") if "À COMPLÉTER" in f.read_text(encoding="utf-8")]


def previsions():
    """Une fois par mois : données de fond et nouvel apprentissage. À chaque passage : risques recalculés avec la liste du jour."""
    ansm.RISQUES_DU_JOUR.unlink(missing_ok=True)
    pb = []
    if not FAITES.exists() or (datetime.now(ansm.PARIS) - datetime.fromisoformat(FAITES.read_text().strip())).days >= 30:
        pb = maj_donnees.mettre_a_jour()
        if subprocess.run([sys.executable, str(CODE / "modele7.py"), "--ecrire"], check=False).returncode:
            pb.append("les prévisions du mois n'ont pas pu être refaites")
        else:
            detecteur.chutes()
            FAITES.write_text(datetime.now(ansm.PARIS).isoformat(timespec="seconds"))
            return pb   # les risques viennent d'être calculés avec la liste du jour
    if subprocess.run([sys.executable, str(CODE / "modele7.py"), "--prevoir"], check=False).returncode:
        pb.append("les risques n'ont pas pu être recalculés avec la liste du jour")
    return pb


def main():
    if "--en-ligne" in sys.argv and (f := mentions_manquantes()):
        sys.exit(f"À remplir avant la mise en ligne : {', '.join(f)}")
    PUBLIC.mkdir(parents=True, exist_ok=True)
    off = ansm.situation_officielle(age_max=0)[0]
    try:
        fiches.mettre_a_jour(off)
    except OSError as e:
        print("Problème : fiches de l'ANSM,", e)
    for p in previsions() + voisins.mettre_a_jour() + epidemie.mettre_a_jour():
        print("Problème :", p)
    if not pharmacies.SORTIE.exists():
        try:
            pharmacies.mettre_a_jour()
        except OSError as e:
            print("Problème : liste des pharmacies,", e)
    exporter.main()
    if "--journal" in sys.argv:   # seulement le passage officiel (GitHub) : un seul journal, daté par git
        for p in liste_rouge.mettre_a_jour():
            print("Problème :", p)
        try:
            for p in presse.mettre_a_jour():
                print("Problème : presse,", p)
        except (OSError, ValueError) as e:
            print("Problème : presse,", e)
        try:
            print("Journal :", journal.noter(), "lignes ajoutées")
        except (OSError, ValueError) as e:
            print("Problème : journal des signaux,", e)
    jours = (datetime.now(ansm.PARIS) - ansm.lue_le()).total_seconds() / 86400
    if jours >= 3:
        sys.exit(f"Liste de l'ANSM non lue depuis {jours:.0f} jours.")


if __name__ == "__main__":
    main()
