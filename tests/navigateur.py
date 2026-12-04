"""Essai du site dans un vrai navigateur (pas lancé par pytest : il faut Playwright et Chromium).

  uv run --no-project --with playwright==1.50.0 python tests/navigateur.py
"""
import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PUBLIC = Path(__file__).resolve().parents[1] / "public"


class Serveur(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def verifier(nom, ok):
    print("OK  " if ok else "RATÉ", nom)
    return ok


def main():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Serveur, directory=PUBLIC))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base, r, erreurs, appels = f"http://127.0.0.1:{s.server_port}/", [], [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_page(viewport={"width": 1100, "height": 900})
        g.on("pageerror", lambda e: erreurs.append(str(e)))
        g.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        g.on("request", lambda q: appels.append((q.method, q.url)))
        g.goto(base)
        g.wait_for_selector("#a-liste li")
        g.fill("#q", "tyrozol")
        r.append(verifier("recherche avec une faute", "THYROZOL" in g.inner_text("#r-liste")))
        g.click('#onglets button:has-text("Mes listes")')
        g.fill("#pa-nom", "M. D.")
        g.click("#pa-form button")
        g.fill(".patient input", "concerta 18")
        g.locator(".patient .choix button").first.click()
        g.reload()
        g.wait_for_selector("#a-liste li", state="attached")
        g.click('#onglets button:has-text("Mes listes")')
        r.append(verifier("liste gardée après rechargement", g.locator(".patient li").count() == 1))
        g.locator(".patient .tete button").click()
        g.locator(".patient .tete button").click()
        r.append(verifier("liste supprimée", g.locator(".patient").count() == 0))
        g.click('#onglets button:has-text("Pharmacies")')
        g.fill("#ph-q", "32130")
        g.wait_for_selector("#ph-liste li")
        r.append(verifier("pharmacies de Samatan", "SAMATAN" in g.inner_text("#ph-liste")))
        r.append(verifier("rien n'est envoyé, rien ne part ailleurs", all(m == "GET" and u.startswith((base, "data:")) for m, u in appels)))
        g.goto(base + "#possibles")
        g.set_viewport_size({"width": 390, "height": 800})
        r.append(verifier("pas de débordement sur téléphone", g.evaluate("document.documentElement.scrollWidth") <= 390))
        g.screenshot(path=str(PUBLIC.parent / "resultats" / "telephone.png"))
        for page in PUBLIC.glob("*.html"):
            g.goto(base + page.name)
        r.append(verifier(f"aucune erreur {erreurs[:3]}", not erreurs))
        b.close()
    raise SystemExit(not all(r))


if __name__ == "__main__":
    main()
