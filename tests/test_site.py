"""Le site fabriqué : données lisibles, rien de personnel, rien qui parte vers un tiers."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import construire
import exporter

PAGE = Path(__file__).resolve().parents[1] / "page"


def test_flux_valide():
    x = {"s": "Rupture", "n": "A & B <b>", "u": "douleur", "l": "/disponibilites/a"}
    r = ET.fromstring(exporter.flux([{**x, "d": "02/12/2026"}, {**x, "d": "04/12/2026", "l": ""}, {**x, "d": ""}]))
    t = [i.findtext("pubDate")[:16] for i in r.iter("item")]
    assert t == ["Fri, 04 Dec 2026", "Wed, 02 Dec 2026"] and r.find(".//item/title").text == "Rupture : A & B <b>"


def test_aucun_appel_exterieur():
    """Pas de police, de mesure d'audience ou de script chargé ailleurs."""
    for f in PAGE.rglob("*"):
        if f.suffix in (".html", ".css", ".js"):
            t = f.read_text(encoding="utf-8")
            assert not re.search(r'(src|@import|url\()\s*=?\s*["\']?https?://', t), f.name
            assert not re.search(r'<link[^>]+href="https?://', t), f.name


def test_listes_jamais_envoyees():
    """Les médicaments d'une personne sont des données de santé : les scripts ne font que lire des fichiers du site."""
    for f, n in (("app.js", 2), ("sw.js", 1), ("alertes.js", 0)):
        js = (PAGE / f).read_text(encoding="utf-8")
        assert not re.search(r"sendBeacon|XMLHttpRequest|WebSocket|method:|document\.cookie|pushManager|https?://(?!ansm)", js), f
        assert len(re.findall(r"\bfetch\(", js)) == n and "innerHTML" not in js, f


def test_html_protege():
    for f in PAGE.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert "Content-Security-Policy" in t and 'lang="fr"' in t, f.name
        assert not re.search(r"<script(?![^>]*src=)|\son\w+=|\sstyle=", t), f.name


def test_mise_en_ligne_refusee_sans_mentions(tmp_path, monkeypatch):
    (tmp_path / "mentions-legales.html").write_text("Éditeur : À COMPLÉTER", encoding="utf-8")
    monkeypatch.setattr(construire, "PAGE", tmp_path)
    assert construire.mentions_manquantes() == ["mentions-legales.html"]
