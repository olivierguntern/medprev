"""Le site fabriqué : données lisibles, rien de personnel, rien qui parte vers un tiers."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

import ansm
import construire
import exporter

PAGE = Path(__file__).resolve().parents[1] / "page"


def test_flux_valide():
    x = {"s": "Rupture", "n": "A & B <b>", "u": "douleur", "l": "/disponibilites/a"}
    r = ET.fromstring(exporter.flux([{**x, "d": "02/12/2026"}, {**x, "d": "04/12/2026", "l": ""}, {**x, "d": ""}]))
    t = [i.findtext("pubDate")[:16] for i in r.iter("item")]
    assert t == ["Fri, 04 Dec 2026", "Wed, 02 Dec 2026"] and r.find(".//item/title").text == "En rupture : A & B <b>"


def test_aucun_appel_exterieur():
    """Pas de police, de mesure d'audience ou de script chargé ailleurs."""
    for f in PAGE.rglob("*"):
        if f.suffix in (".html", ".css", ".js"):
            t = f.read_text(encoding="utf-8")
            assert not re.search(r'(src|@import|url\()\s*=?\s*["\']?https?://', t), f.name
            assert not re.search(r'<link[^>]+href="https?://', t), f.name


def test_listes_jamais_envoyees():
    """Les médicaments d'une personne sont des données de santé : les scripts ne font que lire des fichiers du site."""
    for f, n in (("app.js", 2), ("sw.js", 2), ("alertes.js", 0), ("methode.js", 1)):
        js = (PAGE / f).read_text(encoding="utf-8")
        assert not re.search(r"sendBeacon|XMLHttpRequest|WebSocket|method:|document\.cookie|pushManager|https?://(?!ansm)", js), f
        assert len(re.findall(r"\bfetch\(", js)) == n and "innerHTML" not in js, f
    sw = (PAGE / "sw.js").read_text(encoding="utf-8")   # la copie hors connexion ne touche qu'aux lectures du site lui-même
    assert 'r.method !== "GET" || new URL(r.url).origin !== location.origin) return;' in sw


def test_html_protege():
    for f in PAGE.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert "Content-Security-Policy" in t and 'lang="fr"' in t, f.name
        assert not re.search(r"<script(?![^>]*src=)|\son\w+=|\sstyle=", t), f.name


def test_mise_en_ligne_refusee_sans_mentions(tmp_path, monkeypatch):
    (tmp_path / "mentions-legales.html").write_text("Éditeur : À COMPLÉTER", encoding="utf-8")
    monkeypatch.setattr(construire, "PAGE", tmp_path)
    assert construire.mentions_manquantes() == ["mentions-legales.html"]


def test_avertissement_sur_toutes_les_pages():
    for f in PAGE.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert "n'est pas une source officielle" in t and "sans l'avis de votre médecin" in t, f.name
        assert t.index("source officielle") < t.index("<main"), f.name   # en haut, avant le contenu


def test_liste_officielle_avant_la_prevision():
    """Un médicament déclaré ce matin ne doit pas garder son risque « faible » du mois dernier."""
    d = pd.DataFrame([{"cis": "1", "nom": "A", "substance": "X", "cle": "x", "atc": "A02BC01", "risque": 0.001, "raisons": ""}])
    assert exporter.medicaments(d, {"1": "Rupture"}, {})[0]["s"] == "Rupture"
    js = (PAGE / "app.js").read_text(encoding="utf-8")
    assert js.index("if (m.s) return ligne") < js.index("m.r / infos.moyenne")


def test_statuts_par_codes_exacts():
    off = pd.DataFrame([["Arrêt de commercialisation", "1 2*"], ["Rupture de stock", "2"], ["Remise à disposition", "3"], ["Tension", ""]], columns=["statut", "cis"])
    assert exporter.declares(off) == {"1": "Arrêt", "2": "Rupture"}
    # entrée récente sans codes officiels : le calcul l'a reliée par le nom (risque vide), le site reprend son statut
    off2 = pd.DataFrame([["Tension d'approvisionnement", "", "hydroxychloroquine"], ["Rupture de stock", "", "trandolapril"]],
                        columns=["statut", "cis", "cle"])
    d = pd.DataFrame([["7", "hydroxychloroquine", float("nan")], ["8", "trandolapril", float("nan")], ["9", "trandolapril", 0.01]],
                     columns=["cis", "cle", "risque"])
    assert exporter.par_le_nom(off2, d, {}) == {"7": "Tension", "8": "Rupture"}


def test_usage_de_sa_propre_notice():
    """Méthotrexate : une marque soigne des cancers, une autre la polyarthrite. Ne jamais recopier l'une sur l'autre."""
    base = {"substance": "METHOTREXATE", "cle": "methotrexate", "atc": "L01BA01", "risque": 0.01, "raisons": ""}
    d = pd.DataFrame([{"cis": "1", "nom": "A", **base}, {"cis": "2", "nom": "B", **base}])
    assert [x["u"] for x in exporter.medicaments(d, {}, {"1": "Cancers"})] == ["Cancers", ""]


def test_mode_d_emploi_en_haut_de_chaque_page():
    for f in PAGE.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert re.search(r'<header.*?class="guide" href="mode-d-emploi.html".*?</header>', t, re.DOTALL), f.name


def test_mode_d_emploi_en_deux_parties():
    t = (PAGE / "mode-d-emploi.html").read_text(encoding="utf-8")
    assert t.index('id="partie-1"') < t.index('id="partie-2"')
    for ancre in re.findall(r'href="#([\w-]+)"', t):
        assert f'id="{ancre}"' in t, ancre


def test_effacement_complet():
    """Droit à l'effacement : le bouton retire les deux enregistrements du navigateur et la copie de la tâche de fond."""
    js = (PAGE / "app.js").read_text(encoding="utf-8")
    corps = js[js.index("async function effacerTout"):js.index('$("pa-effacer").onclick')]
    for x in ("removeItem(CLE)", "removeItem(CLE_ALERTES)", "unregister()", 'caches?.delete("medprev-suivi")', 'caches?.delete("medprev-hors-ligne")'):
        assert x in corps, x
    assert len(re.findall(r'localStorage\.setItem\("([^"]+)"|localStorage\.setItem\((\w+)', js)) == 2


def test_risques_recalcules_a_chaque_passage(tmp_path, monkeypatch):
    """Le modèle réapprend une fois par mois ; entre deux, chaque passage recalcule les risques avec la liste du jour."""
    appels = []
    monkeypatch.setattr(construire.subprocess, "run", lambda a, check: appels.append(a[-1]) or SimpleNamespace(returncode=0))
    monkeypatch.setattr(construire.maj_donnees, "mettre_a_jour", lambda: [])
    monkeypatch.setattr(construire.detecteur, "chutes", lambda: None)
    monkeypatch.setattr(construire, "FAITES", tmp_path / "previsions_le.txt")
    monkeypatch.setattr(ansm, "RISQUES_DU_JOUR", tmp_path / "risques_du_jour.csv")
    assert construire.previsions() == [] and construire.previsions() == []
    assert appels == ["--ecrire", "--prevoir"]


def test_risques_du_jour_d_abord(tmp_path, monkeypatch):
    for nom, r in (("risques.csv", 0.01), ("risques_du_jour.csv", 0.02)):
        pd.DataFrame([{"cis": "1", "nom": "A", "substance": "a", "risque": r}]).to_csv(tmp_path / nom, index=False)
    monkeypatch.setattr(ansm, "RISQUES", tmp_path / "risques.csv")
    monkeypatch.setattr(ansm, "RISQUES_DU_JOUR", tmp_path / "risques_du_jour.csv")
    assert ansm.lire_risques()["risque"].iat[0] == 0.02
    (tmp_path / "risques_du_jour.csv").unlink()
    assert ansm.lire_risques()["risque"].iat[0] == 0.01
