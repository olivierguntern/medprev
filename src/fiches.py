"""Fiche détaillée de chaque pénurie sur le site de l'ANSM : retour prévu, cause, ville ou hôpital, dates de début et de publication.

On garde le texte de la fiche (data/ansm/fiches.json) et on en tire les rubriques à la lecture : les règles peuvent changer
sans tout relire. Une fiche n'est relue que si sa date de mise à jour sur la liste a changé.
"""
import json
import re
import time
import urllib.request

import ansm
from chemins import RACINE
from notices import texte as en_texte

FICHIER = RACINE / "data" / "ansm" / "fiches.json"
PAUSE = 0.5
DATE = r"\d\d/\d\d/\d{4}"
MOIS = "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre"
# une date de retour n'est affichée que si elle a l'une de ces formes
RETOUR = re.compile(
    rf"^(?:indéterminée|non prévue|non connue|inconnue|(?:depuis )?(?:la |le )?"
    rf"(?:(?:au )?(?:début|mi|mi-|fin|courant|milieu|à partir de|à compter de|avant|après|dès|semaine \d+ de|première quinzaine de|"
    rf"seconde quinzaine de|deuxième quinzaine de|\d{{1,2}})\s*)?(?:(?:{MOIS})(?:\s+\d{{4}})?|\d{{4}})|"
    rf"(?:le |à partir du |à compter du |depuis le |dès le )?{DATE}|"
    rf"(?:1er|premier|2e|2ème|deuxième|second|3e|3ème|troisième|4e|4ème|quatrième) (?:trimestre|semestre) \d{{4}}|T[1-4] \d{{4}})$",
    re.IGNORECASE)


def texte_utile(h):
    t = en_texte(re.sub(r"<(nav|header|footer)\b.*?</\1>", " ", h, flags=re.DOTALL))
    i = t.find("\nPUBLIÉ LE")
    t = t[i:] if i >= 0 else t
    return re.split(r"\nArticles complémentaires|\nGestion des cookies", t)[0].strip()[:2500]


def champ(t, motif):
    m = re.search(motif + r"\s*:\s*([^\n]+)", t, re.IGNORECASE)
    return re.sub(r"\s+", " ", m[1]).strip(" .;:") if m else ""


def lire_fiche(t):
    """Rubriques d'une fiche. Une rubrique absente ou illisible reste vide."""
    pub = re.search(rf"PUBLIÉ LE ({DATE})", t)
    debut = re.search(rf"\n(?:Rupture de stock|Tension d'approvisionnement|Arrêt de commercialisation|Remise à disposition)\n+(?:au|depuis le|le)?\n*({DATE})", t)
    retour = champ(t, r"Remise à disposition (?:normale |au niveau |prévue |prévisionnelle |estimée )[^:\n]*")
    n = re.search(r"\nRemise à disposition (?:normale )?(?:(?:prévue|prévisionnelle|estimée) ([^\n]*)|((?:depuis |indéterminée)[^\n]*))", t)
    if not retour and n:
        retour = re.sub(r"\s+", " ", n[1] or n[2]).strip(" .;:")

    def lieu(motif):
        v = champ(t, motif).lower()
        return v if re.fullmatch(r"tension|rupture|non concernée?|non impactée?|arrêt", v) else ""

    cause = champ(t, r"Causes?")
    return {"publie": pub[1] if pub else "", "debut": debut[1] if debut else "", "ville": lieu(r"En ville"), "hopital": lieu(r"[ÀA] l.hôpital"),
            "cause": cause if 3 < len(cause) < 160 else "", "retour": retour if RETOUR.match(retour) else ""}


def lire():
    """{page de l'ANSM: rubriques}."""
    f = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    return {p: {"maj": x["maj"], **lire_fiche(x.get("texte", ""))} for p, x in f.items()}


def mettre_a_jour(off):
    """Relit les fiches nouvelles ou modifiées de la liste du jour. Une fiche illisible garde sa dernière version."""
    f = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    out = {}
    for r in off.itertuples():
        page = r.lien.rsplit("/", 1)[-1]
        if not page:
            continue
        if page in f and f[page]["maj"] == r.date and "texte" in f[page]:
            out[page] = f[page]
            continue
        try:
            q = urllib.request.Request("https://ansm.sante.fr" + r.lien, headers={"User-Agent": ansm.AGENT})
            out[page] = {"maj": r.date, "texte": texte_utile(urllib.request.urlopen(q, timeout=30).read().decode("utf-8", "replace"))}
        except OSError:
            if page in f:
                out[page] = f[page]
        time.sleep(PAUSE)
    tmp = FICHIER.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    tmp.replace(FICHIER)
    return out


if __name__ == "__main__":
    print(len(mettre_a_jour(ansm.situation_officielle()[0])), "fiches")
