"""Comparer les sources d'après le journal des signaux (data/journal) : laquelle annonce le plus tôt, et le plus juste ?

Pour chaque nouvelle entrée de la liste de l'ANSM (rupture ou tension), on cherche, source par source, le premier signal
noté pour la même molécule dans les 180 jours avant. Avance = jours entre ce signal et la date de publication donnée par
l'ANSM (à défaut, le passage où on l'a vue). Pour la presse, le signal est daté du jour de l'article.
Justesse : parmi les signaux d'une source qui ont plus de 90 jours, part suivie d'une entrée de l'ANSM dans les 90 jours.
Les lignes « deja » (premier passage du journal) ne comptent pas : on ne sait pas depuis quand ces signaux existaient.

  PYTHONPATH=src:recherche python recherche/comparer_sources.py
"""
import pandas as pd

from journal import DOSSIER

AVANT, SUITE = pd.Timedelta(days=180), pd.Timedelta(days=90)


def lire():
    f = sorted(DOSSIER.glob("*.csv"))
    if not f:
        return pd.DataFrame()
    j = pd.concat([pd.read_csv(x, dtype=str, keep_default_na=False) for x in f], ignore_index=True)
    j["vu_le"] = pd.to_datetime(j["vu_le"], utc=True)
    return j


def main():
    j = lire()
    if j.empty:
        return print("Journal vide : il se remplit à chaque passage sur GitHub.")
    debut, fin = j["vu_le"].min(), j["vu_le"].max()
    print(f"Journal du {debut:%d/%m/%Y} au {fin:%d/%m/%Y} : {len(j)} lignes")
    # premier passage d'une source (hors presse, datée par l'article) : ce qu'elle montre existait déjà, comme « deja »
    premier = j.groupby("source")["vu_le"].transform("min")
    j.loc[(j["vu_le"] == premier) & (j["evenement"] == "debut") & ~j["source"].str.startswith("presse:"), "evenement"] = "deja"
    # date de l'information : publication par l'ANSM pour elle, date de l'article pour la presse, sinon notre passage
    publie = pd.to_datetime(j["publie"], format="%d/%m/%Y", errors="coerce").dt.tz_localize("Europe/Paris")
    article = pd.to_datetime(j["debut"].where(j["source"].str.startswith("presse:")), errors="coerce", utc=True)
    j["vu_le"] = publie.where(j["source"] == "ansm").fillna(article).fillna(j["vu_le"])
    j["vu_le"] = pd.to_datetime(j["vu_le"], utc=True)
    neufs = j[(j["evenement"] == "debut") & (j["cle"] != "")]
    entrees = neufs[(neufs["source"] == "ansm") & neufs["valeur"].isin(["Rupture", "Tension"])]
    autres = neufs[neufs["source"] != "ansm"].sort_values("vu_le")
    # un même signal noté de nouveau dans les 30 jours (code du médicament changé, liste relue) ne compte qu'une fois
    ecart = autres.groupby(["source", "cle"])["vu_le"].diff()
    autres = autres[ecart.isna() | (ecart > pd.Timedelta(days=30))]
    print(f"Nouvelles entrées de l'ANSM : {len(entrees)}")
    if entrees.empty:
        return print("Pas encore de quoi comparer : il faut des entrées nouvelles de l'ANSM après le début du journal.")
    lignes = []
    for source, s in autres.groupby("source"):
        avances = []
        for e in entrees.itertuples():
            avant = s[(s["cle"] == e.cle) & (s["vu_le"] <= e.vu_le) & (s["vu_le"] >= e.vu_le - AVANT)]
            if len(avant):
                avances.append((e.vu_le - avant["vu_le"].min()).days)
        mur = s[s["vu_le"] <= fin - SUITE]   # signaux dont on connaît la suite
        suivis = sum(((entrees["cle"] == x.cle) & (entrees["vu_le"] >= x.vu_le) & (entrees["vu_le"] <= x.vu_le + SUITE)).any()
                     for x in mur.itertuples())
        lignes.append({"source": source, "signaux": len(s), "entrées annoncées": len(avances),
                       "part des entrées": f"{len(avances) / len(entrees):.0%}",
                       "avance médiane (jours)": int(pd.Series(avances).median()) if avances else None,
                       "justesse": f"{suivis / len(mur):.0%} sur {len(mur)}" if len(mur) else "trop tôt"})
    print(pd.DataFrame(lignes).sort_values("entrées annoncées", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
