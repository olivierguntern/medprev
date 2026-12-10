"""Même brique de fabrication : quand des molécules d'une même famille chimique entrent sur la liste de l'ANSM,
les autres molécules de la famille suivent-elles plus souvent dans les 3 mois ?

PYTHONPATH=src:recherche python recherche/briques.py

Idée d'Olivier (10 décembre 2026) : plusieurs médicaments différents dépendent d'un même intermédiaire de synthèse
(exemple : le 6-APA pour presque toutes les pénicillines, le 7-ACA pour les céphalosporines). Quand il manque, toute la
famille tombe. Les chemins de synthèse des laboratoires sont secrets : on approche l'intermédiaire par le noyau chimique
commun, cherché dans la structure de chaque molécule.

Structures : ChEMBL (EMBL-EBI, CC BY-SA 3.0), par code ATC ; copie locale dans data/etranger/chembl_atc.json (non publiée).
Familles : noyaux fixés AVANT de regarder les résultats (liste FAMILLES), pour ne pas choisir après coup ce qui marche.
Mesure, au niveau de la molécule, mois par mois (mai 2021 au dernier mois dont on connaît la suite) :
  signal = une AUTRE molécule de la famille (sans principe actif commun) est entrée sur la liste dans les 3 derniers mois ;
  cible  = la molécule, absente de la liste, y entre dans les 3 mois suivants.
Comparaison avec les mêmes molécules les mois sans signal, puis seulement quand aucune molécule de la même classe ATC
(4 signes) n'est entrée : ce que la chimie apporte en plus des classes de médicaments, que le modèle connaît déjà.
Marges à 95 % : tirage au sort des molécules avec remise.
"""
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger

import essais as E
from modele1 import SORTIE

RDLogger.DisableLog("rdApp.*")
E.CACHE = SORTIE / "bilan.pkl"   # mêmes données que recherche/bilan_versions.py
COPIE = E.m1.RACINE / "data" / "etranger" / "chembl_atc.json"
CHEMBL = ("https://www.ebi.ac.uk/chembl/api/data/molecule.json?atc_classifications__level5__in={}&limit=1000"
          "&only=molecule_chembl_id,atc_classifications,molecule_structures")

# noyau chimique -> intermédiaire de fabrication supposé commun ; SMARTS sans stéréochimie
FAMILLES = {
    "pénicillines (6-APA)": "O=C1CC2SCCN12",
    "céphalosporines (7-ACA / 7-ADCA)": "O=C1CC2SCC=CN12",
    "carbapénèmes": "O=C1CC2CC=CN12",
    "stéroïdes (noyau gonane)": "[#6]1~[#6]~[#6]~[#6]2~[#6](~[#6]~1)~[#6]~[#6]~[#6]1~[#6]~2~[#6]~[#6]~[#6]2~[#6]~[#6]~[#6]~[#6]~1~2",
    "4-aminophénol (paracétamol)": "[NX3;H1,H2]c1ccc([OX2])cc1",
    "biphényl-tétrazole (sartans)": "c1ccccc1-c1ccccc1-[#6]1:[#7]:[#7]:[#7]:[#7]:1",
    "quinolones": "O=C(O)c1c[nX3]c2ccccc2c1=O",
    "benzodiazépines": "c1ccc2c(c1)C(=NCC(=O)N2)c1ccccc1",
    "phénothiazines": "c1ccc2c(c1)Sc1ccccc1N2",
    "dibenzazépines (tricycliques)": "c1ccc2c(c1)CCc1ccccc1N2",
    "dihydropyridines": "[#6]1(-[#6](=O)-[#8])=[#6](-[#6])-[#7]-[#6](-[#6])=[#6](-[#6](=O)-[#8])-[#6]-1-c",
    "statines (chaîne dihydroxy)": "[OX2H]C(C[CX4])CC(=O)[OX2]",
    "sulfanilamide": "Nc1ccc(cc1)S(=O)(=O)N",
    "tétracyclines": "O=C1C2=C(O)C3(O)C(=O)C(C(N)=O)=C(O)CC3CC2Cc2ccccc12",
    "morphinanes (opioïdes)": "[#6]1~[#6]~[#6]~[#6]23~[#6]~[#6]~[#7]~[#6](~[#6]~2~[#6]~1)~[#6]~[#6]1~[#6]~[#6]~[#6]~[#6]~[#6]~3~1",
    "xanthines": "[#8]=[#6]1~[#7]~[#6]2~[#7]~[#6]~[#7]~[#6]~2~[#6](=[#8])~[#7]~1",
    "guanine (antiviraux)": "Nc1nc2[nX3]cnc2c(=O)[nH]1",
    "macrolides (lactone géante)": "[#6;r12,r13,r14,r15,r16](=O)[#8;r12,r13,r14,r15,r16]",
    "aminosides (2-désoxystreptamine)": "NC1CC(N)C(O)C(O)C1O",
    "produits de contraste iodés": "Ic1c(*)c(I)c(*)c(I)c1*",
    "platine": "[Pt]",
    "imidazoles et triazoles antifongiques": "c1(-[#6]-[#6]-[#7]2:[#6]:[#7,#6]:[#6,#7]:[#6,#7]:2)c([F,Cl])cccc1",
    "fluorouracile et pyrimidines fluorées": "Fc1c[nX3]c(=O)[nX3]c1=O",
}


def lire(paquet):
    """{code ATC: [SMILES]} pour un paquet de codes, en une demande."""
    url = CHEMBL.format(",".join(paquet))
    for essai in range(3):
        try:
            q = urllib.request.Request(url, headers={"User-Agent": "medprev-recherche/1.0"})
            out = {a: [] for a in paquet}
            for m in json.loads(urllib.request.urlopen(q, timeout=120).read())["molecules"]:
                s = (m.get("molecule_structures") or {}).get("canonical_smiles")
                for a in set(m.get("atc_classifications") or []) & set(paquet):
                    if s:
                        out[a].append(s)
            return out
        except (OSError, ValueError):
            time.sleep(10 * (essai + 1))
    return {}


def structures(atcs):
    """{code ATC: [SMILES]} ; lu une fois par paquets de 25 codes, enregistré au fur et à mesure."""
    memo = json.loads(COPIE.read_text()) if COPIE.exists() else {}
    manque = sorted(set(atcs) - set(memo))
    if manque:
        print(f"ChEMBL : {len(manque)} codes ATC à lire", flush=True)
        paquets = [manque[i:i + 25] for i in range(0, len(manque), 25)]
        with ThreadPoolExecutor(4) as ex:
            for k, r in enumerate(ex.map(lire, paquets)):
                memo.update(r)
                if k % 10 == 9:
                    COPIE.write_text(json.dumps(memo))
                    print(f"  {len(memo)} codes lus", flush=True)
        COPIE.write_text(json.dumps(memo))
    return memo


def familles_des_smiles(smiles):
    motifs = {f: Chem.MolFromSmarts(s) for f, s in FAMILLES.items()}
    assert all(motifs.values()), [f for f, m in motifs.items() if m is None]
    out = set()
    for s in smiles:
        m = Chem.MolFromSmiles(s)
        if m is not None:
            out |= {f for f, q in motifs.items() if m.HasSubstructMatch(q)}
    return out


def molecules(p):
    """Une ligne par molécule (clé) : ses codes ATC, ses principes actifs, ses familles chimiques."""
    a = p[p["atc"].fillna("").str.len() == 7]
    atc_de = a.groupby("cle")["atc"].agg(lambda s: sorted(set(s)))
    smi = structures(sorted(set(a["atc"])))
    m = pd.DataFrame({"cle": sorted(p["cle"].unique())})
    m["atc"] = m["cle"].map(atc_de).apply(lambda x: x if isinstance(x, list) else [])
    seul = {c: l for c, l in atc_de.items() if "+" not in c}   # principe actif vendu seul : ses codes ATC

    def smiles(r):
        s = [x for a in r["atc"] for x in smi.get(a, [])]
        # association sans structure dans ChEMBL : celles de ses principes actifs vendus seuls
        return s or [x for pa in r["cle"].split("+") for a in seul.get(pa, []) for x in smi.get(a, [])]
    m["fam"] = m.apply(lambda r: sorted(familles_des_smiles(smiles(r))), axis=1)
    m["pa"] = m["cle"].str.split("+").apply(set)
    m["atc4"] = m["atc"].apply(lambda l: {x[:5] for x in l})
    return m


def matrices(b, m):
    """Par molécule et par mois : sur la liste (O), entrée ce mois-ci (N), connu (C)."""
    code = pd.Index(m["cle"]).get_indexer(b["p"]["cle"])
    O, N = b["O"], b["N"]
    C = ~np.isnan(O).all(0)
    Om, Nm = np.zeros((len(m), O.shape[1]), bool), np.zeros((len(m), O.shape[1]), bool)
    np.logical_or.at(Om, code, np.nan_to_num(O) > 0)
    np.logical_or.at(Nm, code, np.nan_to_num(N) > 0)
    return Om, Nm, C


def signal(m, Nm, groupe):
    """S[c, t] : une autre molécule du même groupe, sans principe actif commun avec c, est entrée de t-2 à t."""
    rec = Nm.copy()
    for k in (1, 2):
        rec[:, k:] |= Nm[:, :-k]
    S = np.zeros_like(Nm)
    membres = {}
    for i, g in enumerate(groupe):
        for x in g:
            membres.setdefault(x, []).append(i)
    for i, g in enumerate(groupe):
        autres = {j for x in g for j in membres[x] if j != i and not (m["pa"][i] & m["pa"][j])}
        if autres:
            S[i] = rec[sorted(autres)].any(0)
    return S


def mesure(y, s, ok, cles, n=500):
    """Taux d'entrée avec et sans signal, rapport, marge à 95 % (tirage des molécules)."""
    i, t = np.where(ok)
    yy, ss = y[i, t], s[i, t]
    a, b0 = yy[ss].mean(), yy[~ss].mean()
    rng, r = np.random.default_rng(0), []
    nm = len(cles)
    par_m = pd.DataFrame({"i": i, "y": yy, "s": ss}).groupby(["i", "s"])["y"].agg(["sum", "count"]).unstack(fill_value=0)
    som, nb = par_m["sum"].reindex(range(nm), fill_value=0).to_numpy(), par_m["count"].reindex(range(nm), fill_value=0).to_numpy()
    for _ in range(n):
        w = np.bincount(rng.integers(0, nm, nm), minlength=nm)
        x1, x0 = (w * som[:, 1]).sum() / max((w * nb[:, 1]).sum(), 1), (w * som[:, 0]).sum() / max((w * nb[:, 0]).sum(), 1)
        r.append(x1 / x0 if x0 else np.nan)
    return a, b0, int(ss.sum()), int(yy[ss].sum()), a / b0, np.nanpercentile(r, [2.5, 97.5])


def main():
    b = E.base()
    m = molecules(b["p"])
    avec = m[m["fam"].str.len() > 0]
    print(f"Molécules : {len(m)} ; avec structure ChEMBL : {(m['atc'].str.len() > 0).sum()} ; dans une famille : {len(avec)}")
    for f in FAMILLES:
        l = avec[avec["fam"].apply(lambda x: f in x)]["cle"]
        print(f"  {f} ({len(l)}) : {', '.join(l[:12])}{' …' if len(l) > 12 else ''}")
    Om, Nm, C = matrices(b, m)
    T = Nm.shape[1]
    y = np.zeros_like(Nm)
    for k in (1, 2, 3):
        y[:, :-k] |= Nm[:, k:]
    premier, dernier = int(np.where(C)[0].min()), int(np.where(C)[0].max())
    mois = np.zeros(T, bool)
    mois[premier + 3:dernier - 2] = True
    ok = mois[None, :] & ~Om & ~Nm
    S_chim = signal(m, Nm, m["fam"].apply(set))
    S_atc = signal(m, Nm, m["atc4"])
    dans = m["fam"].str.len().to_numpy() > 0
    print(f"\nMois : {E.m7.MP[premier + 3]} à {E.m7.MP[dernier - 3]} ; molécules de ces familles seulement")
    for nom, s, filtre in (("même famille chimique", S_chim, ok & dans[:, None]),
                           ("même famille chimique, sans entrée dans sa classe ATC", S_chim, ok & dans[:, None] & ~S_atc),
                           ("même classe ATC (repère, déjà dans le modèle)", S_atc, ok & dans[:, None])):
        a, b0, n1, e1, x, mg = mesure(y, s, filtre, m["cle"])
        print(f"  {nom} : {a:.2%} avec signal ({e1} entrées sur {n1}) contre {b0:.2%} sans ; x{x:.1f} (marge {mg[0]:.1f} à {mg[1]:.1f})")
    print("\nPar famille (signal chimique) :")
    for f in FAMILLES:
        dansf = m["fam"].apply(lambda x: f in x).to_numpy()
        if dansf.sum() < 3:
            continue
        i, t = np.where(ok & dansf[:, None])
        ss, yy = S_chim[i, t], y[i, t]
        if ss.sum() == 0:
            print(f"  {f} : aucun signal")
            continue
        print(f"  {f} : {yy[ss].mean():.1%} ({int(yy[ss].sum())}/{int(ss.sum())}) contre {yy[~ss].mean():.1%} ({int(yy[~ss].sum())}/{int((~ss).sum())})")
    pd.to_pickle({"m": m, "S_chim": S_chim, "S_atc": S_atc}, SORTIE / "briques.pkl")


if __name__ == "__main__":
    main()
