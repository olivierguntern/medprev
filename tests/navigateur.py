"""Essai du site dans un vrai navigateur (pas lancé par pytest : il faut Playwright et Chromium).

  uv run --no-project --with playwright==1.50.0 python tests/navigateur.py
"""
import functools
import http.server
import json
import shutil
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[1]
PUBLIC = Path(tempfile.mkdtemp()) / "site"   # copie : on y ajoute une fausse rupture


class Serveur(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def verifier(nom, ok):
    print("OK  " if ok else "RATÉ", nom)
    return ok


def appli(b, base, r):
    """L'appli s'ouvre sur « Vos médicaments à surveiller » : explication, ajout des médicaments, puis proposition d'alertes."""
    c = b.new_context(viewport={"width": 390, "height": 800})
    g = c.new_page()
    g.goto(base + "?appli")
    g.wait_for_selector("#pa-accueil:not([hidden])")
    premier = g.locator("#onglets button").first.inner_text()
    g.click("#pa-commencer")
    g.fill(".patient input", "levothyrox 100")
    g.locator(".patient .choix button").first.click()
    r.append(verifier(f"appli : accueil puis « {g.inner_text('#pa-titre')} » ({premier})",
                      premier.startswith("Mes médicaments") and g.locator(".patient li").count() == 1
                      and g.is_hidden("#pa-accueil") and g.is_visible("#pa-alertes")))
    g.screenshot(path=str(RACINE / "resultats" / "appli-telephone.png"))
    g.goto(base + "index.html")   # navigation dans l'appli : on y reste
    g.wait_for_selector(".patient li")
    r.append(verifier("appli : rouverte sur vos médicaments", g.is_visible(".patient li")
                      and g.evaluate("document.documentElement.scrollWidth") <= 390))
    c.close()


def alertes(b, base, r):
    """Une rupture apparaît : la tâche de fond prévient, puis la page l'affiche."""
    c = b.new_context(viewport={"width": 1100, "height": 900})
    c.grant_permissions(["notifications"], origin=base)
    g = c.new_page()
    g.goto(base + "#patients")
    g.wait_for_selector("#a-liste li", state="attached")
    g.fill("#pa-nom", "M. D.")
    g.click("#pa-form button")
    g.fill(".patient input", "levothyrox 100")
    g.locator(".patient .choix button").first.click()
    g.click('#onglets button:has-text("Alertes")')
    r.append(verifier("pas d'alerte au départ", g.locator("#al-liste li").count() == 0))
    g.click("#al-notif")
    g.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    g.wait_for_timeout(500)
    cle = next(m["c"] for m in json.loads((PUBLIC / "medicaments.json").read_text()) if m["n"].startswith("LEVOTHYROX 100"))
    f = PUBLIC / "liste.json"
    f.write_text(json.dumps([{"s": "Rupture", "n": "Levothyrox essai", "c": cle, "d": "04/12/2026", "u": "", "l": ""}, *json.loads(f.read_text())]))
    lire = "navigator.serviceWorker.ready.then(s => s.getNotifications()).then(l => l.map(n => n.body))"
    for _ in range(2):   # la deuxième vérification ne doit pas répéter l'alerte
        g.evaluate("navigator.serviceWorker.controller.postMessage('verifier')")
        g.wait_for_timeout(1500)
    n = g.evaluate(lire)
    r.append(verifier(f"notification reçue {n}", "En rupture : Levothyrox essai" in n))
    g.reload()
    g.wait_for_selector("#al-liste li")
    r.append(verifier("alerte sur la page, avec le patient", "M. D." in g.inner_text("#al-liste") and "1" in g.inner_text('#onglets button:has-text("Alertes")')))
    g.screenshot(path=str(RACINE / "resultats" / "alertes.png"))
    g.click("#al-lu")
    r.append(verifier("alerte marquée comme lue", g.locator("#al-liste li").count() == 0))
    c.close()


def main():
    shutil.copytree(RACINE / "public", PUBLIC)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Serveur, directory=PUBLIC))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base, r, erreurs, appels = f"http://127.0.0.1:{s.server_port}/", [], [], []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium")   # complet : les notifications n'existent pas dans la version allégée
        g = b.new_page(viewport={"width": 1100, "height": 900})
        g.on("pageerror", lambda e: erreurs.append(str(e)))
        g.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        g.on("request", lambda q: appels.append((q.method, q.url)))
        g.goto(base)
        g.wait_for_selector("#a-liste li")
        g.fill("#q", "levotyrox")
        r.append(verifier("recherche avec une faute", "LEVOTHYROX" in g.inner_text("#r-liste")))
        g.click('#onglets button:has-text("Patients")')
        g.fill("#pa-nom", "M. D.")
        g.click("#pa-form button")
        g.fill(".patient input", "concerta 18")
        g.locator(".patient .choix button").first.click()
        g.reload()
        g.wait_for_selector("#a-liste li", state="attached")
        g.click('#onglets button:has-text("Patients")')
        r.append(verifier("liste gardée après rechargement", g.locator(".patient li").count() == 1))
        g.locator(".patient .tete button").click()
        g.locator(".patient .tete button").click()
        r.append(verifier("liste supprimée", g.locator(".patient").count() == 0))
        g.fill("#pa-nom", "Essai")
        g.click("#pa-form button")
        g.click('#onglets button:has-text("Alertes")')
        g.check("#al-tout")
        g.click('#onglets button:has-text("Patients")')
        g.click("#pa-effacer")
        r.append(verifier("effacement demandé une seule fois : rien n'est effacé", g.locator(".patient").count() == 1))
        g.click("#pa-effacer")
        g.wait_for_timeout(300)
        reste = g.evaluate("Object.keys(localStorage)")
        r.append(verifier(f"toutes les données effacées du navigateur {reste}", g.locator(".patient").count() == 0 and not reste))
        g.goto(base)
        g.wait_for_selector("#a-liste li")
        lien, large = g.locator("header .guide").bounding_box(), g.viewport_size["width"]
        r.append(verifier("mode d'emploi en haut au milieu", lien["y"] < 200 and abs(lien["x"] + lien["width"] / 2 - large / 2) < 40))
        g.click("header .guide")
        g.wait_for_selector("#qualite tr:nth-child(3)")
        r.append(verifier("mode d'emploi en deux parties, fiabilité chargée", g.locator(".partie").count() == 2))
        g.set_viewport_size({"width": 390, "height": 800})
        r.append(verifier("mode d'emploi lisible sur téléphone", g.evaluate("document.documentElement.scrollWidth") <= 390))
        g.screenshot(path=str(RACINE / "resultats" / "mode-d-emploi-telephone.png"))
        g.set_viewport_size({"width": 1100, "height": 900})
        g.goto(base)
        g.click("#a-liste .appel")   # depuis une rupture de la liste du jour
        r.append(verifier("lien vers les pharmacies depuis une pénurie",
                          g.is_visible("#ph-q") and g.evaluate("document.activeElement.id") == "ph-q" and g.url.endswith("#pharmacies")))
        g.fill("#ph-q", "32130")
        g.wait_for_selector("#ph-liste li")
        r.append(verifier("pharmacies de Samatan", "SAMATAN" in g.inner_text("#ph-liste")))
        r.append(verifier("rien n'est envoyé, rien ne part ailleurs", all(m == "GET" and u.startswith((base, "data:")) for m, u in appels)))
        g.goto(base)   # hors connexion : la dernière liste téléchargée reste lisible
        g.wait_for_selector("#a-liste li")
        g.evaluate("navigator.serviceWorker.ready.then(() => caches.open('medprev-hors-ligne')).then(c => c.keys()).then(k => k.length)")
        g.wait_for_timeout(1500)
        g.context.set_offline(True)
        g.reload()
        g.wait_for_selector("#a-liste li")
        hors = g.inner_text("#perime")
        g.goto(base + "mode-d-emploi.html")
        r.append(verifier(f"hors connexion : liste et mode d'emploi lisibles ({hors[:40]})",
                          hors.startswith("Hors connexion") and g.locator(".partie").count() == 2))
        g.context.set_offline(False)
        g.goto(base + "#possibles")
        g.set_viewport_size({"width": 390, "height": 800})
        r.append(verifier("pas de débordement sur téléphone", g.evaluate("document.documentElement.scrollWidth") <= 390))
        g.screenshot(path=str(RACINE / "resultats" / "telephone.png"))
        for page in PUBLIC.glob("*.html"):
            g.goto(base + page.name)
        alertes(b, base, r)
        appli(b, base, r)
        r.append(verifier(f"aucune erreur {erreurs[:3]}", not erreurs))
        b.close()
    raise SystemExit(not all(r))


if __name__ == "__main__":
    main()
