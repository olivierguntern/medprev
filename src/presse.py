"""Presse : articles qui parlent d'une rupture ou d'une pénurie de médicament. Sans IA : une recherche de mots.

À chaque passage, on lit les flux RSS ci-dessous (si leur robots.txt l'autorise). Un article est retenu si son titre ou son
résumé parle de rupture, de pénurie ou de tension d'approvisionnement (et, pour la presse générale, de santé). On lit alors
l'article lui-même (si robots.txt l'autorise) et on cherche les médicaments cités à moins de 40 mots de ces mots-là :
nom de molécule, ou nom de marque (premier mot du nom du médicament).

Résultat : resultats/presse.json (articles retenus, gardés 90 jours pour ne pas relire leur page), repris par le journal
des signaux sous la source « presse:<site> ». Rien n'est affiché sur le site tant que le journal n'a pas montré que la
presse annonce les pénuries plus tôt que l'ANSM, et sans trop se tromper.
"""
import email.utils
import functools
import html
import json
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import ansm
from chemins import PUBLIC, RACINE
from modele6 import SELS2, norme

SORTIE = RACINE / "resultats" / "presse.json"
FLUX = {   # site : (flux, presse médicale ou pharmaceutique)
    "vidal.fr": ("https://www.vidal.fr/rss.xml", True),
    "lequotidiendupharmacien.fr": ("https://www.lequotidiendupharmacien.fr/rss.xml", True),
    "lemoniteurdespharmacies.fr": ("https://www.lemoniteurdespharmacies.fr/feed/", True),
    "whatsupdoc-lemag.fr": ("https://www.whatsupdoc-lemag.fr/rss.xml", True),
    "egora.fr": ("https://www.egora.fr/rss.xml", True),
    "francetvinfo.fr": ("https://www.francetvinfo.fr/sante.rss", False),
    "lemonde.fr": ("https://www.lemonde.fr/sante/rss_full.xml", False),
    "lefigaro.fr": ("https://www.lefigaro.fr/rss/figaro_sante.xml", False),
    "leparisien.fr": ("https://feeds.leparisien.fr/leparisien/rss/societe/sante", False),
    "bfmtv.com": ("https://www.bfmtv.com/rss/sante/", False),
    "ladepeche.fr": ("https://www.ladepeche.fr/rss.xml", False),
    "francebleu.fr": ("https://www.francebleu.fr/rss/a-la-une.xml", False),
    "leprogres.fr": ("https://www.leprogres.fr/rss", False),
}
# titre ou résumé : de quoi lire l'article
ALERTE = re.compile(r"\b(ruptures?|penuries?|tensions? d approvisionnement|indisponib\w*|introuvables?|contingent\w*"
                    r"|approvisionnement|arret de commercialisation|manquent)\b")
DISPONIBILITE = re.compile(r"\bdisponibilite\b")   # « Disponibilité des médicaments… » : seulement dans la presse spécialisée
SANTE = re.compile(r"\b(medicaments?|pharmac\w*|traitements?|antibiotiques?|vaccins?|insulines?|sirops?|comprimes?|molecules?"
                   r"|ansm|laboratoires?|ordonnances?|patients?|hopita\w*|sante|malades?)\b")
# titre qui parle d'une pénurie à coup sûr : l'article est noté même sans médicament reconnu (pour améliorer la recherche)
NET = re.compile(r"\b(penuries?|rupture de stock|ruptures? d approvisionnement|tensions? d approvisionnement|en rupture)\b")
# dans l'article : mots près desquels un nom de médicament compte
PRES = {"rupture", "ruptures", "penurie", "penuries", "tension", "tensions", "indisponible", "indisponibles", "indisponibilite",
        "introuvable", "introuvables", "contingentement", "contingente", "contingentee", "approvisionnement", "quota", "quotas"}
FENETRE = 40
VIDES = {"de", "d", "du", "des", "la", "le", "l", "les", "en", "a", "au", "aux"}
# premiers mots de noms de médicaments qui sont aussi des mots courants : jamais pris seuls
EXCLUS = set("""alcool alfa baume bleu carlin carmin castor chrono collyre cristal cuivre dialyse diane diluant drill essence estima
gamma huile jouvence kali larmes lierre magne marga mini mono pommade rhino solution suppositoire suppositoires ultra vaccin vaccins
vaseline charbon cobalt fluor phosphore zinc calcium potassium glucose lithium sulfate phosphate nitrate iodure fluorure bicarbonate
monoxyde protoxyde sulfure albumine alginate hydrosol borax fucus oxygene eau sodium magnesium azote specialites spray gel creme
sirop serum alpha beta pour avec sans dans plus sous chez contre entre vers apres avant depuis pendant selon tout tous toute bien
comme mais donc aussi alors encore moins tres deja jour jours mois semaine semaines france ville hopital enfant enfants adulte adultes
nouveau nouvelle nouvelles nouveaux point stop flash fort forte rapide total soin soins""".split())
FRAIS = timedelta(days=60)   # un article plus vieux, vu pour la première fois, n'annonce plus rien
GARDE = timedelta(days=90)
PAUSE = 1.0   # secondes entre deux pages d'un même passage


def lire(url, n=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": ansm.AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(n).decode("utf-8", "replace")


@functools.lru_cache(maxsize=None)
def regles(hote):
    """robots.txt du site, lu avec notre nom. Absent : tout est permis. Refusé ou illisible : rien ne l'est."""
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(lire(f"https://{hote}/robots.txt", 500_000).splitlines())
    except urllib.error.HTTPError as e:
        rp.parse([] if e.code == 404 else ["User-agent: *", "Disallow: /"])
    except (OSError, ValueError):
        rp.parse(["User-agent: *", "Disallow: /"])
    return rp


def permis(url):
    return regles(urlsplit(url).netloc).can_fetch(ansm.AGENT, url)


def sans_balises(t):
    t = re.sub(r"<(script|style|nav|header|footer|aside|form)\b.*?</\1>", " ", t, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def date_iso(t):
    t = (t or "").strip()
    try:
        d = email.utils.parsedate_to_datetime(t)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(t.replace("Z", "+00:00"))
        except ValueError:
            return ""
    return (d if d.tzinfo else d.replace(tzinfo=ansm.PARIS)).astimezone(ansm.PARIS).isoformat(timespec="seconds")


def articles(xml):
    """Flux RSS ou Atom -> [{titre, lien, date, resume}]."""
    racine = ET.fromstring(xml.lstrip().encode("utf-8"))
    out = []
    for e in racine.iter():
        nom = e.tag.rsplit("}", 1)[-1]
        if nom not in ("item", "entry"):
            continue
        champ = {c.tag.rsplit("}", 1)[-1]: c for c in e if c.tag.rsplit("}", 1)[-1] != "link" or c.get("rel") in (None, "alternate")}
        lien = champ.get("link")
        lien = (lien.get("href") or lien.text or "").strip() if lien is not None else ""
        texte = lambda k: sans_balises(champ[k].text or "") if k in champ else ""   # noqa: E731
        out.append({"titre": texte("title"), "lien": lien, "resume": texte("description") or texte("summary"),
                    "date": date_iso(texte("pubDate") or texte("updated") or texte("published") or texte("date"))})
    return out


def corps(page):
    """Texte de l'article : le corps donné aux moteurs (JSON-LD articleBody) s'il existe, sinon du titre aux articles liés."""
    for j in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            d = json.loads(j)
        except ValueError:
            continue
        for x in d if isinstance(d, list) else d.get("@graph", [d]) if isinstance(d, dict) else []:
            if isinstance(x, dict) and isinstance(x.get("articleBody"), str) and len(x["articleBody"]) > 200:
                return sans_balises(x["articleBody"])
    i = max(page.find("<h1"), 0)
    fins = [k for k in (page.find(m, i) for m in ("related", "further", "Lire aussi", "lire aussi", "Sur le même", "À lire")) if k > 0]
    return sans_balises(page[i:min(fins) if fins else len(page)])


def dictionnaire(meds):
    """Noms à chercher -> molécules (clé). Molécules (et leurs combinaisons) et marques ; un premier mot partagé par 4 molécules
    ou plus (« acide », « vitamine »…) n'est pas une marque."""
    premiers = defaultdict(set)
    simples, groupes = defaultdict(set), defaultdict(set)
    for m in meds:
        c = m.get("c")
        if not c:
            continue
        mots = norme(m["n"]).split()
        if mots:
            premiers[mots[0]].add(c)
        parts = tuple(tuple(w for w in norme(p).split() if w not in VIDES) for p in c.split("+"))
        if len(parts) == 1 and len(parts[0]) == 1:
            if len(parts[0][0]) >= 4 and parts[0][0] not in EXCLUS:
                simples[parts[0][0]].add(c)
        elif all(parts):
            groupes[parts].add(c)
    for w, cles in premiers.items():   # une molécule garde son nom : « insuline » ne désigne pas une marque
        if len(cles) < 4 and len(w) >= 4 and not w.isdigit() and w not in EXCLUS and w not in SELS2 and w not in simples:
            simples[w] |= cles
    return {"simples": dict(simples), "groupes": dict(groupes)}


def trouver(texte, dico):
    """[(clé, nom trouvé)] des médicaments cités à moins de FENETRE mots d'un mot de pénurie."""
    mots = [w for w in norme(texte).split() if w not in VIDES]
    alertes = [i for i, w in enumerate(mots) if w in PRES and not (w.startswith("tension") and mots[i + 1:i + 2] == ["arterielle"])]
    if not alertes:
        return []
    pres = lambda i: any(abs(i - a) <= FENETRE for a in alertes)   # noqa: E731
    vus, pris = {}, set()
    for parts, cles in dico["groupes"].items():   # noms en plusieurs mots d'abord : « insuline glargine » n'est pas « insuline »
        debuts = [[i for i in range(len(mots)) if tuple(mots[i:i + len(p)]) == p] for p in parts]
        if all(debuts) and any(pres(i) for d in debuts for i in d) and max(min(d) for d in debuts) - min(min(d) for d in debuts) <= FENETRE:
            for c in cles:
                vus.setdefault(c, " + ".join(" ".join(p) for p in parts))
            pris |= {i + k for p, d in zip(parts, debuts) for i in d for k in range(len(p))}
    for i, w in enumerate(mots):
        if w in dico["simples"] and i not in pris and pres(i):
            for c in dico["simples"][w]:
                vus.setdefault(c, w)
    return sorted(vus.items())


def mettre_a_jour(maintenant=None):
    """Lit les flux, garde les nouveaux articles sur une pénurie, enregistre resultats/presse.json. Rend la liste des problèmes."""
    maintenant = maintenant or datetime.now(ansm.PARIS)
    avant = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {}
    garde = {k: v for k, v in avant.items() if datetime.fromisoformat(v["vu"]) >= maintenant - GARDE}
    dico = dictionnaire(json.loads((PUBLIC / "medicaments.json").read_text(encoding="utf-8")))
    pb = []
    for site, (url, specialise) in FLUX.items():
        if not permis(url):
            pb.append(f"{site} : robots.txt interdit le flux")
            continue
        try:
            liste = articles(lire(url))
        except (OSError, ET.ParseError, ValueError) as e:
            pb.append(f"{site} : flux illisible ({e})")
            continue
        for a in liste:
            if not a["lien"] or a["lien"] in garde or (a["date"] and datetime.fromisoformat(a["date"]) < maintenant - FRAIS):
                continue
            tete = norme(a["titre"] + " " + a["resume"])
            if not (ALERTE.search(tete) or (specialise and DISPONIBILITE.search(tete))) or not (specialise or SANTE.search(tete)):
                continue
            texte, lu = a["titre"] + ". " + a["resume"], False
            if permis(a["lien"]):
                try:
                    texte += ". " + corps(lire(a["lien"]))
                    lu = True
                except (OSError, ValueError):
                    pass
                time.sleep(PAUSE)
            cles = trouver(texte, dico)
            if cles or NET.search(norme(a["titre"])):
                garde[a["lien"]] = {"site": site, "titre": a["titre"], "date": a["date"], "vu": maintenant.isoformat(timespec="seconds"),
                                    "lu": lu, "cles": cles}
    tmp = SORTIE.with_suffix(".tmp")
    tmp.write_text(json.dumps(garde, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    tmp.replace(SORTIE)
    return pb


if __name__ == "__main__":
    for p in mettre_a_jour():
        print("Problème :", p)
    for a in sorted(json.loads(SORTIE.read_text(encoding="utf-8")).values(), key=lambda x: x["date"]):
        print(a["date"][:10], a["site"], "|", a["titre"][:90], "|", ", ".join(f"{c} ({n})" for c, n in a["cles"]) or "-")
