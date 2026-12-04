"""Rappels de lots de médicaments publiés par l'ANSM (data/industrie/rappels_ansm.csv : date, nom, laboratoire, niveau)."""
import html
import re
import time
import urllib.request
from pathlib import Path

import pandas as pd

SORTIE = Path(__file__).resolve().parents[1] / "data" / "industrie" / "rappels_ansm.csv"
URL = "https://ansm.sante.fr/informations-de-securite/?page={}"


def articles(h):
    for a in re.findall(r'<article class="article-item article-security.*?</article>', h, re.S):
        c = {k: re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", v))).strip()
             for k, v in re.findall(r'<span class="article-([\w-]+)[^"]*">(.*?)</span>', a, re.S)}
        lien = re.search(r'href="([^"]+)"', a)
        yield {"date": c.get("date", "")[-10:], "type": c.get("category", ""), "produit": c.get("health-product", ""),
               "nom": c.get("title", ""), "detail": c.get("content", ""), "lien": lien[1] if lien else ""}


def main():
    L, page, vu = [], 1, set()
    while page < 1500:
        for essai in range(4):
            try:
                q = urllib.request.Request(URL.format(page), headers={"User-Agent": "ruptures-medicaments/1.0"})
                h = urllib.request.urlopen(q, timeout=40).read().decode("utf-8", "replace")
                break
            except OSError as e:
                print(page, e, flush=True)
                time.sleep(20 * (essai + 1))
        else:
            break
        n = [a for a in articles(h) if a["lien"] not in vu]
        if not n:
            break
        vu |= {a["lien"] for a in n}
        L += n
        if page % 25 == 0:
            print(page, len(L), L[-1]["date"], flush=True)
            pd.DataFrame(L).to_csv(SORTIE, index=False)
        page += 1
        time.sleep(0.7)
    d = pd.DataFrame(L)
    d.to_csv(SORTIE, index=False)
    print("fini", page, len(d), d["date"].str[-4:].value_counts().to_dict(), d["produit"].value_counts().head(5).to_dict())


if __name__ == "__main__":
    main()
