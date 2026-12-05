"""Met le site à jour. À lancer une fois par jour sur le serveur.

  python src/construire.py              lit les listes du jour et refait public/
  python src/construire.py --en-ligne   pareil, mais refuse si les mentions légales ne sont pas remplies

Une fois par mois, télécharge aussi les données de fond et refait les prévisions (environ 5 minutes).
Code de sortie 1 si la liste de l'ANSM n'a pas pu être lue depuis 3 jours : le site ne serait plus fiable.
"""
import subprocess
import sys
from datetime import datetime

import ansm
import detecteur
import exporter
import fiches
import maj_donnees
import pharmacies
import voisins
from chemins import CODE, PAGE, PUBLIC

FAITES = ansm.RISQUES.with_name("previsions_le.txt")


def mentions_manquantes():
    return [f.name for f in PAGE.glob("*.html") if "À COMPLÉTER" in f.read_text(encoding="utf-8")]


def previsions():
    """Données de fond et prévisions, si elles ont plus d'un mois."""
    if FAITES.exists() and (datetime.now(ansm.PARIS) - datetime.fromisoformat(FAITES.read_text().strip())).days < 30:
        return []
    pb = maj_donnees.mettre_a_jour()
    if subprocess.run([sys.executable, str(CODE / "modele7.py"), "--ecrire"], check=False).returncode:
        return [*pb, "les prévisions du mois n'ont pas pu être refaites"]
    detecteur.chutes()
    FAITES.write_text(datetime.now(ansm.PARIS).isoformat(timespec="seconds"))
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
    for p in previsions() + voisins.mettre_a_jour():
        print("Problème :", p)
    if not pharmacies.SORTIE.exists():
        try:
            pharmacies.mettre_a_jour()
        except OSError as e:
            print("Problème : liste des pharmacies,", e)
    exporter.main()
    jours = (datetime.now(ansm.PARIS) - ansm.lue_le()).total_seconds() / 86400
    if jours >= 3:
        sys.exit(f"Liste de l'ANSM non lue depuis {jours:.0f} jours.")


if __name__ == "__main__":
    main()
