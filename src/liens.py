"""Relie une ligne de la liste de l'ANSM aux médicaments du catalogue, d'après son nom.

Sert pour les anciennes copies, qui n'ont pas les codes officiels. Contrôle : recherche/controle_liens.py.
"""
import re

from modele1 import sans_accent
from modele6 import FAMILLE, SELS2, cle_mol, retenue

UNITES = {"µg": 0.001, "microgramme": 0.001, "microgrammes": 0.001, "mcg": 0.001, "mg": 1.0, "g": 1000.0}
AUTRES = {"ui": "ui", "u": "ui", "u.i": "ui", "unites": "ui", "unites internationales": "ui", "mui": "mui", "millions ui": "mui",
          "%": "%", "pour cent": "%", "ml": "ml", "mmol": "mmol", "meq": "meq"}
NOMBRE = r"\d+(?:[ .]\d{3})+(?!\d)|\d+(?:[.,]\d+)?"
UNITE = r"microgrammes?|µg|mcg|mg|ml|mmol|meq|g(?![a-z])|millions? (?:d')?u\.?i|millions? d'unites|m\.?u\.?i|unites internationales|unites?|u\.?i\.?|u(?![a-z])|%|pour cent"
FORMES = {
    "orodispersible": r"orodispers|lyophilisat oral|lyoc",
    "effervescent": r"effervesc|dispersible(?<!orodispersible)",
    "comprime": r"comprime|\bcpr?\b",
    "gelule": r"gelule|capsule",
    "buvable": r"buvable|sirop|gouttes(?! auric| opht)|sachet|granules?(?! hom)",
    "injectable": r"inject|perfusion|seringue|stylo|cartouche|ampoule|intravein|intramusc|sous cutan|\biv\b|\bim\b|\bsc\b|parenteral|implant",
    "oeil pommade": r"(pommade|gel) ophtalm",
    "oeil": r"collyre|ophtalm(?!ique en tube)",
    "oreille": r"auricul",
    "nez": r"nasal",
    "inhalation": r"inhal|nebulis",
    "creme": r"\bcreme",
    "pommade": r"pommade(?! ophtalm)",
    "gel": r"\bgel\b(?! ophtalm| vagin| buccal)",
    "lotion": r"lotion|emulsion pour application|solution pour application",
    "patch": r"patch|transderm",
    "rectal": r"suppositoire|rectal|lavement",
    "vaginal": r"vagin|ovule",
}
RECIPIENTS = ("cartouche", "flacon", "stylo", "seringue", "ampoule", "unidose", "poche")
VIDES = set("gamme de du des d la le les l a et ou en pour par base specialites specialite toutes tous formes forme dosages dosage orales "
            "oral maj lp sans sucre enfants enfant nourrissons adultes adulte solution suspension poudre comprime comprimes gelule "
            "gelules collyre sirop creme gel pommade flacon".split())


def simple(t):
    t = sans_accent(str(t).lower()).replace("μ", "µ").replace("’", "'").replace("\xa0", " ")
    return re.sub(r"\bl\.? ?p\.?(?= |,|$)", "lp", re.sub(r"\s+", " ", t))


def doses(t):
    """{(valeur, unité)} en mg, UI, % ; les volumes à part. « 1, 2, 3 et 4 mg » donne quatre doses."""
    t, out, attente, fin = simple(t), set(), [], 0
    for m in re.finditer(rf"({NOMBRE})\s*({UNITE})?", t):
        if attente and not re.fullmatch(r"[\s,/+-]*(?:et|ou|a|/)?[\s,/+-]*", t[fin:m.start()]):
            attente = []
        fin, n = m.end(), m[1]
        sous = t[:m.start()].rstrip().endswith("/")
        n = float(re.sub(r"[ .]", "", n)) if re.fullmatch(r"\d+(?:[ .]\d{3})+", n) else float(n.replace(",", "."))
        u = (m[2] or "").replace(".", "").strip()
        if not u:
            attente.append(n)
            continue
        if sous and u == "g" and out:
            out.add((round(n, 6), "ml"))
            continue
        for x in [*attente, n]:
            if u in UNITES:
                out.add((round(x * UNITES[u], 6), "mg"))
            elif "million" in u or u == "mui":
                out.add((round(x * 1e6, 3), "ui"))
            else:
                out.add((round(x, 6), AUTRES.get(u, "ui" if u.startswith("u") else u)))
        attente = []
    return frozenset(d for d in out if d[1] != "ml"), frozenset(d for d in out if d[1] == "ml")


def formes(t):
    t = simple(t)
    f = {k for k, motif in FORMES.items() if re.search(motif, t)}
    if f & {"orodispersible", "effervescent"}:
        f -= {"comprime"}
    if "oeil pommade" in f:
        f -= {"oeil"}
    if f & {"oeil", "oeil pommade", "oreille", "nez", "vaginal", "rectal", "patch", "inhalation"}:
        f -= {"creme", "pommade", "gel", "lotion", "buvable", "gelule", "injectable"}
    if "injectable" in f:
        f -= {"buvable"}
    return frozenset(f)


def marque(t):
    """Mots avant la première dose ou la première virgule : marque et laboratoire."""
    t = re.split(rf"(?:{NOMBRE})(?:\s*(?:,|et|ou|/|-)\s*(?:{NOMBRE}))*\s*(?:{UNITE})|,", simple(t))[0]
    return [w for w in re.findall(r"[a-z0-9]+", t) if w not in VIDES]


class Catalogue:
    """p : modele6.charger_produits()[0] (colonnes nom, cle, lab, forme, voie)."""

    def __init__(self, p):
        self.p, self.n = p, len(p)
        self.marques = [marque(x) for x in p["nom"]]
        self.mots = [set(re.findall(r"[a-z0-9]+", simple(x))) for x in p["nom"]]
        self.doses = [doses(x) for x in p["nom"]]
        self.formes = [formes(f"{a} {b} {c}") for a, b, c in zip(p["nom"], p["forme"], p["voie"], strict=True)]
        self.recipients = [{w for w in RECIPIENTS if any(x.startswith(w) for x in m)} for m in self.mots]
        importe = p["procedure"].str.contains("parall", case=False)
        self.importe = importe.tolist()
        self.lp = ["lp" in m or "prolongee" in m for m in self.mots]
        self.cles = p["cle"].tolist()
        self.par_mot, self.par_cle = {}, {}
        for i, m in enumerate(self.marques):
            for w in set(m[:3]):
                self.par_mot.setdefault(w, []).append(i)
            self.par_cle.setdefault(self.cles[i], []).append(i)
        # noms de laboratoires : mots qui suivent le nom de la molécule dans les génériques
        self.labos = {w for m, c in zip(self.marques, self.cles, strict=True) if m and m[0] in c.split("+")[0].split() for w in m[1:] if not w.isdigit()}
        self.labos -= {w for c in self.par_cle for w in re.findall(r"[a-z]+", c)} | SELS2 | FAMILLE

    def relier(self, nom, cle):
        """Positions des médicaments désignés. Une ligne peut citer deux marques : « X 1 mg, collyre et Y 2 mg, gélule »."""
        cle = retenue(cle or cle_mol(nom) or "")
        bouts = re.split(r"\s+et\s+(?=[A-ZÉÈ][a-zéèêïôûç]{3,})", str(nom))
        if len(bouts) > 1 and all(marque(b) for b in bouts):
            r = [self.relier_un(b, cle) for b in bouts]
            if all(r):
                return sorted(set().union(*r))
        return self.relier_un(nom, cle)

    def relier_un(self, nom, cle):
        n, m = simple(nom), marque(nom)
        mots = set(re.findall(r"[a-z0-9]+", n))
        generique = bool(re.match(r"specialites? a base|.*\(a base de\)", n)) or not m
        # nommée par la molécule, sans laboratoire : toutes les marques sont concernées, l'originale aussi
        generique |= set(m) <= set(re.findall(r"[a-z0-9]+", cle or "")) | SELS2
        cand = list(self.par_mot.get(m[0], [])) if m and not generique else []
        if cand:
            tout = [i for i in cand if set(m) <= self.mots[i]]
            if not tout and (set(m) & self.labos or m[0] in (cle or "").split("+")[0].split()):
                return []   # générique d'un laboratoire qui n'est plus au catalogue
            if not tout:
                meilleur = max(len(set(m) & self.mots[i]) for i in cand)
                tout = [i for i in cand if len(set(m) & self.mots[i]) == meilleur and (meilleur > 1 or m[0] not in FAMILLE | SELS2)]
            cand = tout
        if not cand:
            cand = self.par_cle.get(cle, [])
        if not cand:
            return []
        d, vol = doses(nom)
        if d:
            combi = bool(re.search(rf"{UNITE}\s*/\s*{NOMBRE}\s*(?:{UNITE})", n)) and len(d) == 2
            r = [i for i in cand if (d == self.doses[i][0] if combi and len(self.doses[i][0]) == 2 else d & self.doses[i][0]) or not self.doses[i][0]]
            cand = [i for i in r if self.doses[i][0]] or r
        if vol:
            cand = [i for i in cand if not self.doses[i][1] or vol & self.doses[i][1] or not d] or cand
        f = formes(nom)
        if f:
            cand = [i for i in cand if f & self.formes[i]]
        lp = "lp" in mots or "prolongee" in mots
        recipients = {w for w in RECIPIENTS if w in n}
        tests = [lambda i: self.lp[i] == lp, lambda i: ("gastro" in self.mots[i]) == ("gastro" in mots)]
        if recipients:   # le nom du catalogue ne dit pas toujours le récipient : on écarte seulement les autres
            tests.append(lambda i: not (self.recipients[i] - recipients) or self.recipients[i] & recipients)
        tests.append(lambda i: set(self.marques[i]) == set(m) or generique)   # « Moviprep » n'est pas « Moviprep Orange »
        tests += [lambda i: not self.importe[i]]   # importation parallèle : même nom, autre fournisseur
        for t in tests:
            cand = [i for i in cand if t(i)] or cand
        return cand
