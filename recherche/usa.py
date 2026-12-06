"""Piste 3 : une pénurie aux États-Unis annonce-t-elle une pénurie en France ? Quand ils manquent, ils achètent en masse
ailleurs ; et une usine en défaut ou un principe actif qui manque touche souvent les deux marchés.

PYTHONPATH=src:recherche python recherche/usa.py [--noms]
Historique : copies mensuelles de la liste de la FDA gardées par archive.org (2019 à début 2026, la page a changé ensuite),
puis la base openFDA des pénuries en cours. Noms américains reliés aux molécules françaises par leur nom, sans sel ni forme,
avec une table pour les noms qui diffèrent (acetaminophen = paracétamol…). --noms : affiche les noms non reliés.
"""
import json
import re
import sys
import unicodedata

import numpy as np
import pandas as pd

import amont
import modele7 as m7

PAGE = "https://www.accessdata.fda.gov/scripts/drugshortages/default.cfm"
CDX = "https://web.archive.org/cdx/search/cdx?url=accessdata.fda.gov/scripts/drugshortages/default.cfm&from=2019&to=2026&filter=statuscode:200&collapse=timestamp:6&fl=timestamp"
OPENFDA = "https://api.fda.gov/drug/shortages.json?limit=1000&skip={}"
FORMES = set("""injection injectable injections tablet tablets capsule capsules oral solution solutions suspension suspensions extended delayed
release chewable for powder concentrate premix premixed usp ophthalmic topical cream ointment gel inhalation aerosol nasal spray vial vials
syringe syringes prefilled ampule lyophilized sterile liposomal emulsion elixir syrup drops kit film coated transdermal patch system pellet
pellets granules packet packets bag single dose multi multiple preservative free sustained orally disintegrating odt er xr sr ir dr la hcl
products product intravenous iv im subcutaneous infusion reconstitution diluent pen pens cartridge auto injector autoinjector unit units of
the with without base liquid effervescent soft hard gelatin enteric microspheres implant depot intramuscular otic vaginal rectal
suppository suppositories lotion foam sublingual buccal pediatric adult infant regular bulk use only plastic container glass flexible
mg mcg ml meq g l""".split())
SELS = set("""hydrochloride hydrobromide sulfate sulphate sodium potassium calcium magnesium mesylate dimesylate maleate citrate phosphate
acetate tartrate bitartrate succinate fumarate besylate bromide monohydrate dihydrate trihydrate anhydrous lactate gluconate disodium
dipropionate propionate valerate furoate xinafoate tromethamine meglumine nitrate oxalate pamoate saccharate aspartate hyclate monosodium
trisodium decanoate palmitate stearate estolate ethylsuccinate lactobionate mandelate tosylate edisylate hemifumarate sesquihydrate
hydrate chloride axetil""".split())
MINERAUX = {"sodium", "potassium", "calcium", "magnesium"}
SELS_MINERAUX = {"chloride": "chlorure", "bicarbonate": "bicarbonate", "gluconate": "gluconate", "sulfate": "sulfate", "phosphate": "phosphate",
                 "phosphates": "phosphate", "acetate": "acetate", "lactate": "lactate", "citrate": "citrate"}
TRADUCTIONS = {"acetaminophen": "paracetamol", "albuterol": "salbutamol", "levalbuterol": "levosalbutamol", "epinephrine": "adrenaline",
               "norepinephrine": "noradrenaline", "glyburide": "glibenclamide", "meperidine": "pethidine", "isoproterenol": "isoprenaline",
               "cyclosporine": "ciclosporine", "dextroamphetamine": "dexamfetamine", "amphetamine": "amfetamine", "phytonadione": "phytomenadione",
               "rifampin": "rifampicine", "nitroglycerin": "trinitrine", "succinylcholine": "suxamethonium", "penicillin g benzathine":
               "benzathine benzylpenicilline", "penicillin g": "benzylpenicilline", "penicillin g procaine": "benzylpenicilline procaine",
               "penicillin v": "phenoxymethylpenicilline", "leucovorin": "acide folinique", "levoleucovorin": "acide levofolinique",
               "dextrose": "glucose", "glycopyrrolate": "glycopyrronium", "valproic acid": "acide valproique", "aminocaproic acid":
               "acide aminocaproique", "tranexamic acid": "acide tranexamique", "folic acid": "acide folique", "ascorbic acid": "acide ascorbique",
               "zoledronic acid": "acide zoledronique", "ethacrynic acid": "acide etacrynique", "methylene blue": "bleu de methylene",
               "lisdexamfetamine": "lisdexamfetamine", "sulfamethoxazole": "sulfamethoxazole", "trimethoprim": "trimethoprime"}


def simple(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def son(texte):
    """Forme proche de la prononciation : amoxicillin et amoxicilline, cephalexin et céfalexine se rejoignent."""
    mots = [m.replace("ph", "f").replace("th", "t").replace("y", "i") for m in texte.split()]
    return " ".join(m[:-1] if m.endswith("e") else m for m in mots)


def principes(nom):
    """Principes actifs d'un nom américain, sous une forme comparable aux clés françaises."""
    s = re.sub(r"\(.*?\)", " ", simple(nom))
    s = re.sub(r"\bin (\d[\d.,]*\s*%?\s*)?(dextrose|sodium chloride|water|lactated)\b.*", " ", s)   # solvants
    res = set()
    for m in re.split(r",|;| and | / |/|\bwith\b", s):
        mots = [w for w in re.findall(r"[a-z]+", m) if w not in FORMES]
        if len(mots) >= 2 and mots[0] in MINERAUX and mots[1] in SELS_MINERAUX:
            res.add(son(f"{SELS_MINERAUX[mots[1]]} {mots[0]}"))
            continue
        t = " ".join(w for w in mots if w not in SELS)
        if t:
            res.add(son(TRADUCTIONS.get(t, t)))
    return res


def copies_fda():
    """Mois -> noms « Currently in Shortage » d'après les copies d'archive.org (une par mois, quand elle existe)."""
    etats = {}
    for ts in amont.telecharger(CDX, "fda_cdx.txt").decode().split():
        html = amont.telecharger(f"https://web.archive.org/web/{ts}id_/{PAGE}", f"fda_{ts}.html", jours=3650).decode("utf-8", "replace")
        noms = set()
        for ligne in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
            c = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", ligne, re.S)]
            if len(c) >= 2 and c[1].lower().startswith("currently"):
                noms.add(c[0])
        if noms:
            etats[pd.Period(f"{ts[:4]}-{ts[4:6]}", "M")] = noms
    return etats


def openfda():
    r = []
    for k in (0, 1000):
        r += json.loads(amont.telecharger(OPENFDA.format(k), f"openfda_{k}.json", jours=1))["results"]
    return [(x["generic_name"], pd.Period(pd.to_datetime(x["initial_posting_date"], format="%m/%d/%Y"), "M")) for x in r if x.get("status") == "Current"]


def main():
    sit, ok, suite = amont.contexte()
    p = sit[0]
    composant = {}
    for cle in p["cle"].dropna().unique():
        for c in cle.split("+"):
            composant.setdefault(son(simple(c)), set()).add(cle)
    etats = copies_fda()
    dernier = max(etats)
    for nom, debut in openfda():   # après la dernière copie lisible : la base actuelle
        for m in pd.period_range(max(debut, dernier + 1), m7.MP[-1], freq="M"):
            etats.setdefault(m, set()).add(nom)
    tous = set().union(*etats.values())
    lien = {n: set().union(*(composant.get(x, set()) for x in principes(n))) for n in tous}
    print(f"Copies lisibles : {len([m for m in etats if m <= dernier])}, de {min(etats)} à {dernier} ; noms américains : {len(tous)}, "
          f"reliés à une molécule française : {sum(1 for v in lien.values() if v)}")
    if "--noms" in sys.argv:
        print(sorted(n for n, v in lien.items() if not v))
    # pénurie américaine en cours, mois par mois (dernière copie connue reportée sur les mois sans copie)
    cles = {c: j for j, c in enumerate(p["cle"].fillna("?").unique())}
    en_cours = np.zeros((len(cles), len(m7.MP)), bool)
    vu = None
    for k, m in enumerate(m7.MP):
        vu = etats.get(m, vu)
        for n in vu or ():
            for c in lien[n]:
                en_cours[cles[c], k] = True
    nouvelle = en_cours & ~np.roll(en_cours, 1, 1) & ~np.roll(en_cours, 2, 1)
    nouvelle[:, :2] = False
    bascule = m7.MP.get_loc(dernier) + 1   # passage des copies à openFDA : les noms changent, pas les pénuries
    nouvelle[:, bascule:bascule + 2] = False
    recente = nouvelle | np.roll(nouvelle, 1, 1) | np.roll(nouvelle, 2, 1)
    j = p["cle"].fillna("?").map(cles).to_numpy()
    exp = en_cours[j].any(1)
    print(f"Médicaments français dont la molécule a manqué aux États-Unis : {int(exp.sum())}")
    lignes = []
    for nom, sig in (("pénurie américaine en cours", en_cours[j]), ("nouvelle pénurie américaine (3 derniers mois)", recente[j])):
        lignes.append({"signal": nom, "cases allumées": int((sig & ok & exp[:, None]).sum()), **amont.effet(exp, sig, ok, suite, p["cle"].to_numpy())})
    print(pd.DataFrame(lignes).round(2).to_string(index=False), flush=True)
    depuis = np.full(en_cours.shape, 99.0)   # mois depuis la dernière nouvelle pénurie américaine
    for k in range(len(m7.MP)):
        depuis[:, k] = np.where(nouvelle[:, k], 0, depuis[:, k - 1] + 1 if k else 99)
    print(amont.gain(sit, {"us_en_cours": en_cours[j].astype(float), "us_depuis": np.minimum(depuis[j], 99)}).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
