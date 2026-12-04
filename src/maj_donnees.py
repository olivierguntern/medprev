"""Télécharge les données de fond : catalogue BDPM, liste annuelle ANSM, ventes Medic'AM.

Chaque fichier est contrôlé avant de remplacer l'ancien ; en cas de souci on garde l'ancien.
mettre_a_jour() renvoie la liste des problèmes, en français.
"""
import io
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import date

import pandas as pd

import modele1 as m1
import pharmacies
from chemins import CODE

BDPM = "https://base-donnees-publique.medicaments.gouv.fr/download/file/"
LISTE = "https://ansm.sante.fr/page/medicaments-ayant-fait-lobjet-dun-signalement-de-rupture-ou-de-risque-de-rupture-de-stock"
AMELI = "https://www.assurance-maladie.ameli.fr/sites/default/files/{}_medic-am-par-type-de-prescripteur_serie-mensuelle.zip"
MEDICAM = m1.RACINE / "data" / "medicam"


def lire(url):
    q = urllib.request.Request(url, headers={"User-Agent": "ruptures-medicaments/1.0"})
    return urllib.request.urlopen(q, timeout=120).read()


def catalogue():
    for nom in ("CIS_bdpm", "CIS_CIP_bdpm", "CIS_COMPO_bdpm", "CIS_GENER_bdpm", "CIS_MITM"):
        f = m1.BDPM / f"{nom}.txt"
        brut = lire(BDPM + f.name)
        if brut.count(b"\n") < 0.8 * f.read_bytes().count(b"\n") or brut.count(b"\t") < brut.count(b"\n"):
            raise ValueError(f"{f.name} incomplet")
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(brut)
        tmp.replace(f)


def liste_annuelle():
    page = lire(LISTE).decode("utf-8", "replace")
    liens = re.findall(r'href="([^"]+\.xlsx)"', page)
    if not liens:
        raise ValueError("aucune liste trouvée sur la page")
    for lien in liens:
        nom = lien.rsplit("/", 1)[-1]
        an = re.search(r"(20\d\d)\.xlsx$", nom)
        if (m1.ANSM / nom).exists() or not an or int(an[1]) <= m1.derniere_annee():
            continue
        brut = lire("https://ansm.sante.fr" + lien if lien.startswith("/") else lien)
        df = pd.read_excel(io.BytesIO(brut)).dropna(how="all")
        dates = pd.to_datetime(df.iloc[:, 0], errors="coerce")
        if len(df.columns) not in (4, 5) or len(df) < 1000 or (dates.dt.year == int(an[1])).mean() < 0.9 or dates.max().month < 12:
            raise ValueError(f"{nom} : présentation inattendue ou année incomplète")
        (m1.ANSM / f"rs-auto-{an[1]}.xlsx").write_bytes(brut)
        print("Nouvelle liste ANSM :", an[1])


def ventes():
    dernier = pd.read_csv(MEDICAM / "boites_mensuelles.csv.gz", usecols=["mois"])["mois"].max()
    a, s = int(dernier[:4]), "01" if dernier[5:] <= "06" else "07"
    suivants = []
    while True:
        a, s = (a, "07") if s == "01" else (a + 1, "01")
        if date(a, int(s), 1) > date.today():
            break
        suivants.append(f"{a}-07-a-12" if s == "07" else f"{a}-01-a-06")
    for nom in suivants:
        try:
            z = zipfile.ZipFile(io.BytesIO(lire(AMELI.format(nom))))
        except urllib.error.HTTPError as e:
            if e.code == 404:   # pas encore publié
                return
            raise
        xls = [m for m in z.namelist() if m.rsplit("/", 1)[-1].startswith(nom) and m.endswith(".xls")]
        if not xls:
            raise ValueError(f"{nom} : fichier inattendu")
        dossier = MEDICAM / "xls" / nom
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / f"{nom}.xls").write_bytes(z.read(xls[0]))
        if subprocess.run([sys.executable, str(CODE / "extraire_medicam.py"), nom]).returncode:
            shutil.rmtree(dossier)
            raise ValueError(f"{nom} : lecture impossible")
        print("Nouvelles ventes :", nom)


def mettre_a_jour():
    pb = []
    for nom, f in (("catalogue des médicaments", catalogue), ("liste annuelle de l'ANSM", liste_annuelle), ("ventes", ventes),
                   ("liste des pharmacies", pharmacies.mettre_a_jour)):
        try:
            f()
        except Exception as e:   # une source en panne ne doit pas bloquer les autres
            pb.append(f"{nom} : {e}")
    return pb


if __name__ == "__main__":
    print("\n".join(mettre_a_jour()) or "Données de fond à jour.")
