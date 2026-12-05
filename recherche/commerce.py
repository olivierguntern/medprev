"""Piste 2 : le commerce extérieur annonce-t-il les ruptures ? Matières premières qui n'arrivent plus, prix qui flambent,
Chine qui garde sa production, États-Unis qui achètent en masse.

PYTHONPATH=src:recherche python recherche/commerce.py
Source : Eurostat Comext, échanges mensuels de l'Union européenne par code produit à 8 chiffres, publiés environ 6 semaines après
la fin du mois : au mois t, on connaît le mois t-2. Quelques principes actifs ont leur propre code (CODES). Signaux : les 3 derniers
mois connus comparés aux 3 mêmes mois un an plus tôt, pour les importations venant de hors d'Europe, de Chine et d'Inde (volume et
prix au kilo) et pour les exportations vers les États-Unis.
"""
import io

import numpy as np
import pandas as pd

import amont

BASE = "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409"
PARTENAIRES = ["EXT_EU27_2020", "CN", "IN", "US"]   # hors Europe, Chine, Inde, États-Unis
# code produit : (principe actif, médicaments concernés par leur code ATC) ; un médicament va au premier code qui le concerne
CODES = {"29242970": ("paracétamol", ["N02BE01", "N02BE51", "N02BE71", "N02AJ06", "N02AJ13"]),
         "29411000": ("pénicillines", ["J01CA", "J01CE", "J01CF", "J01CR"]),
         "29413000": ("tétracyclines", ["J01AA"]),
         "29415000": ("érythromycine et dérivés", ["J01FA01", "J01FA06", "J01FA09", "J01FA10"]),
         "29419000": ("autres antibiotiques", ["J01D", "J01GB", "J01XA", "J04AB"]),
         "29371200": ("insuline", ["A10A"]),
         "29372100": ("cortisone, prednisolone", ["H02AB06", "H02AB07", "H02AB09", "H02AB10"]),
         "29372200": ("corticoïdes halogénés", ["H02AB01", "H02AB02", "H02AB08", "H02AA02"]),
         "29372300": ("œstrogènes et progestatifs", ["G03A", "G03C", "G03D", "G03F"]),
         "29362600": ("vitamine B12", ["B03BA"]),
         "29362900": ("vitamines D et K, acide folique", ["A11CC", "B02BA", "B03BB"]),
         "29391100": ("opiacés", ["N02AA", "N02AE01", "N07BC01", "N07BC51", "R05DA"]),
         "30019091": ("héparine", ["B01AB"]),
         "29182200": ("acide acétylsalicylique", ["B01AC06", "N02BA01", "N02BA51"]),
         "29394100": ("éphédrine", ["C01CA26"])}
SIGNAUX = {"importations hors Europe en baisse de 30 %": ("vol_ext", np.log(0.7), -1),
           "prix au kilo hors Europe en hausse de 30 %": ("prix_ext", np.log(1.3), 1),
           "importations de Chine en baisse de 30 %": ("vol_cn", np.log(0.7), -1),
           "prix au kilo de Chine en hausse de 30 %": ("prix_cn", np.log(1.3), 1),
           "importations d'Inde en baisse de 30 %": ("vol_in", np.log(0.7), -1),
           "exportations vers les États-Unis en hausse de 50 %": ("exp_us", np.log(1.5), 1),
           # ajoutés après coup (6 décembre 2026), à confirmer sur la suite : les importations suivent-elles la demande ?
           "importations hors Europe en hausse de 30 %": ("vol_ext", np.log(1.3), 1),
           "importations de Chine en hausse de 30 %": ("vol_cn", np.log(1.3), 1)}


def echanges(code):
    url = f"{BASE}/M.EU27_2020.{'+'.join(PARTENAIRES)}.{code}.1+2.QUANTITY_IN_100KG+VALUE_IN_EUROS?startPeriod=2014-01&format=SDMX-CSV"
    d = pd.read_csv(io.BytesIO(amont.telecharger(url, f"comext_{code}.csv", jours=20)), dtype=str)
    d["OBS_VALUE"] = pd.to_numeric(d["OBS_VALUE"], errors="coerce")
    t = d.pivot_table(index=pd.PeriodIndex(d["TIME_PERIOD"], freq="M"), columns=["partner", "flow", "indicators"], values="OBS_VALUE", aggfunc="sum")
    return t.reindex(pd.period_range("2014-01", t.index.max(), freq="M"))


def sur_un_an(t, partenaire, flux, prix=False):
    """Log du rapport des 3 derniers mois connus (t-4 à t-2) aux mêmes mois un an plus tôt ; volume, ou prix au kilo."""
    if (partenaire, flux, "QUANTITY_IN_100KG") not in t:
        return pd.Series(np.nan, index=t.index)
    q = t[(partenaire, flux, "QUANTITY_IN_100KG")].fillna(0).rolling(3).sum()   # mois absent : aucun échange
    if prix:
        a = t[(partenaire, flux, "VALUE_IN_EUROS")].fillna(0).rolling(3).sum() / q.replace(0, np.nan)
    else:
        a = q + 1   # + 100 kg : une chute à zéro reste un nombre
    return np.log(a / a.shift(12)).shift(2)


def main():
    sit, ok, suite = amont.contexte()
    p = sit[0]
    cles = p["cle"].to_numpy()
    groupe = np.full(len(p), -1)
    for j, (_, prefixes) in enumerate(CODES.values()):
        groupe[amont.expose(p, prefixes) & (groupe < 0)] = j
    S = {k: [] for k in ("vol_ext", "prix_ext", "vol_cn", "prix_cn", "vol_in", "exp_us")}
    for code, (nom, _) in CODES.items():
        t = echanges(code)
        for k, (part, flux, prix) in {"vol_ext": ("EXT_EU27_2020", "1", False), "prix_ext": ("EXT_EU27_2020", "1", True), "vol_cn": ("CN", "1", False),
                                      "prix_cn": ("CN", "1", True), "vol_in": ("IN", "1", False), "exp_us": ("US", "2", False)}.items():
            S[k].append(amont.mensuel(sur_un_an(t, part, flux, prix)))
        m = groupe == list(CODES).index(code)
        print(f"{code} {nom} : {t.index.min()} à {t.index.max()}, {int(m.sum())} médicaments, {int((suite & ok)[m].sum())} cases suivies d'une entrée")
    F = {k: np.where(groupe[:, None] >= 0, np.array(v)[np.maximum(groupe, 0)], np.nan) for k, v in S.items()}
    exp = groupe >= 0
    lignes = []
    for nom, (k, seuil, sens) in SIGNAUX.items():
        sig = np.nan_to_num(sens * (F[k] - seuil), nan=-1) >= 0
        lignes.append({"signal": nom, "cases allumées": int((sig & ok & exp[:, None]).sum()), **amont.effet(exp, sig, ok, suite, cles)})
    print(pd.DataFrame(lignes).round(2).to_string(index=False), flush=True)
    print(amont.gain(sit, {f"com_{k}": v for k, v in F.items()}).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
