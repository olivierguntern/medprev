"""Piste 1 : les épidémies annoncent-elles les ruptures ? Grippe, infections respiratoires, gastro ; en France, en Chine, aux États-Unis.

PYTHONPATH=src:recherche python recherche/epidemies.py
Sources : réseau Sentinelles (cas pour 100 000 habitants chaque semaine, depuis 1984) et OMS FluNet (part des prélèvements
positifs à la grippe, par pays et par semaine). Une épidémie en France vide les stocks ; en Chine, elle pousse le pays à garder
sa production ; aux États-Unis, à acheter en masse ailleurs.
Au mois t, on prend les semaines commencées dans le mois t (publiées environ une semaine plus tard).
"""
import io
import json
import urllib.parse
from datetime import date

import numpy as np
import pandas as pd

import amont

# médicaments demandés pendant les épidémies (choisis d'après leur usage, pas d'après les données)
RESPIRATOIRE = ["J01CA", "J01CE", "J01CR", "J01DB", "J01DC", "J01DD", "J01FA", "J01FF", "J01FG", "J01MA12", "J01MA14",   # antibiotiques
                "J05AH",   # oseltamivir
                "N02BE01", "N02BE51", "N02BE71", "M01AE01", "M01AE51",   # paracétamol, ibuprofène
                "R03AC02", "R03AC03", "R05",   # salbutamol, terbutaline, toux
                "H02AB01", "H02AB02", "H02AB06", "H02AB07"]   # corticoïdes par la bouche
DIGESTIF = ["A07CA", "A07XA04", "A07DA03", "A07BC05", "A07FA", "A03FA01", "A03FA03", "A04AA01"]


def sentinelles(indicateur):
    url = f"https://www.sentiweb.fr/api/v1/datasets/rest/incidence?indicator={indicateur}&geo=PAY&span=all"
    d = json.loads(amont.telecharger(url, f"sentinelles_{indicateur}.json"))["data"]
    s = pd.Series([x["inc100"] for x in d], index=[date.fromisocalendar(x["week"] // 100, x["week"] % 100, 1) for x in d], dtype=float)
    return s.groupby(pd.PeriodIndex(pd.to_datetime(s.index), freq="M")).mean()


def flunet(pays):
    filtre = urllib.parse.quote(f"COUNTRY_CODE eq '{pays}' and ISO_YEAR ge 2014")
    url = f"https://xmart-api-public.who.int/FLUMART/VIW_FNT?$format=csv&$filter={filtre}"
    d = pd.read_csv(io.BytesIO(amont.telecharger(url, f"flunet_{pays}.csv")), usecols=["ISO_WEEKSTARTDATE", "SPEC_PROCESSED_NB", "INF_ALL"])
    g = d.groupby(pd.PeriodIndex(pd.to_datetime(d["ISO_WEEKSTARTDATE"]), freq="M"))[["INF_ALL", "SPEC_PROCESSED_NB"]].sum()
    return g["INF_ALL"] / g["SPEC_PROCESSED_NB"].replace(0, np.nan)


def forte(s):
    """Mois où la série dépasse les trois quarts des mois depuis 2015."""
    return s >= s[s.index >= pd.Period("2015-01", "M")].quantile(0.75)


def en_montee(s):
    """Mois où la série monte de moitié en un mois, au-dessus de son niveau habituel."""
    return (s / s.shift(1) >= 1.5) & (s >= s.median())


def main():
    sit, ok, suite = amont.contexte()
    p = sit[0]
    cles = p["cle"].to_numpy()
    groupes = {"respiratoire": amont.expose(p, RESPIRATOIRE), "digestif": amont.expose(p, DIGESTIF)}
    series = {"grippe en France": sentinelles(3), "infections respiratoires en France": sentinelles(25), "gastro en France": sentinelles(6),
              "grippe en Chine": flunet("CHN"), "grippe aux États-Unis": flunet("USA")}
    for k, s in series.items():
        print(f"{k} : {s.index.min()} à {s.index.max()}")
    print({k: int(v.sum()) for k, v in groupes.items()}, "médicaments exposés ;",
          {k: int((suite & ok & v[:, None]).sum()) for k, v in groupes.items()}, "cases suivies d'une entrée")
    lignes = []
    for groupe, nom in (("respiratoire", "grippe en France"), ("respiratoire", "infections respiratoires en France"),
                        ("respiratoire", "grippe en Chine"), ("respiratoire", "grippe aux États-Unis"), ("digestif", "gastro en France")):
        for qualif, f in (("forte", forte), ("en montée", en_montee)):
            sig = np.nan_to_num(amont.mensuel(f(series[nom]).astype(float))) > 0
            lignes.append({"médicaments": groupe, "signal": f"{nom}, {qualif}", "mois allumés": int(sig[ok.any(0)].sum()),
                           **amont.effet(groupes[groupe], sig, ok, suite, cles)})
    print(pd.DataFrame(lignes).round(2).to_string(index=False), flush=True)

    A = {k: amont.mensuel(s) for k, s in series.items()}
    montee = np.log(A["grippe en France"] / np.roll(A["grippe en France"], 1))
    r, d = groupes["respiratoire"][:, None], groupes["digestif"][:, None]
    nouvelles = {"epi_grippe_fr": np.where(r, A["grippe en France"], np.nan), "epi_grippe_fr_montee": np.where(r, montee, np.nan),
                 "epi_ira_fr": np.where(r, A["infections respiratoires en France"], np.nan),
                 "epi_grippe_cn": np.where(r, A["grippe en Chine"], np.nan), "epi_grippe_us": np.where(r, A["grippe aux États-Unis"], np.nan),
                 "epi_gastro_fr": np.where(d, A["gastro en France"], np.nan)}
    print(amont.gain(sit, nouvelles).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
