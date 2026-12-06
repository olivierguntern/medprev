import json
from datetime import date, timedelta

import pandas as pd

import epidemie


def serie(valeurs, debut=date(2024, 1, 1)):
    return pd.Series(valeurs, index=[debut + timedelta(weeks=i) for i in range(len(valeurs))], dtype=float)


def test_semaines():
    brut = json.dumps({"data": [{"week": 202648, "inc100": 156}, {"week": 202647, "inc100": 123}, {"week": 202646, "inc100": None}]})
    s = epidemie.semaines(brut)
    assert list(s.index) == [date.fromisocalendar(2026, 47, 1), date.fromisocalendar(2026, 48, 1)] and list(s) == [123, 156]


def test_hausse_rapide_seulement():
    calme = [50.0] * 100
    assert epidemie.etat(serie(calme + [60] * 4 + [120] * 4))["hausse"]   # x2, au-dessus du niveau habituel
    assert not epidemie.etat(serie(calme + [80] * 4 + [104] * 4))["hausse"]   # x1,3 : pas assez
    assert not epidemie.etat(serie([200.0] * 100 + [20] * 4 + [40] * 4))["hausse"]   # x2, mais bien sous le niveau habituel


def test_alerte(tmp_path, monkeypatch):
    monkeypatch.setattr(epidemie, "SORTIE", tmp_path / "epidemie.json")
    assert epidemie.alerte() is None   # Sentinelles jamais lu
    e = {"hausse": True, "semaine": "2026-11-23", "recent": 140, "avant": 85, "habituel": 100}
    (tmp_path / "epidemie.json").write_text(json.dumps(e))
    assert epidemie.alerte(date(2026, 12, 6)) == {"semaine": "2026-11-23", "recent": 140, "avant": 85, "n": 20, "n0": 90, "x": 4}
    assert epidemie.alerte(date(2027, 1, 6)) is None   # dernière semaine publiée trop ancienne
    (tmp_path / "epidemie.json").write_text(json.dumps({**e, "hausse": False}))
    assert epidemie.alerte(date(2026, 12, 6)) is None


def test_medicaments_concernes():
    assert all(map(epidemie.expose, ["J01CA04", "J01CR02", "J05AH02", "N02BE01", "M01AE01", "R03AC02", "R05DA09", "H02AB06"]))
    assert not any(map(epidemie.expose, ["N02BE05", "C07AA05", "J01XX01", "", None, float("nan")]))


def test_site_lu_une_fois_sans_planter(tmp_path, monkeypatch):
    """Sentinelles ne répond pas : l'état précédent reste."""
    monkeypatch.setattr(epidemie, "SORTIE", tmp_path / "epidemie.json")

    def refus(*a, **k):
        raise OSError("réseau coupé")
    monkeypatch.setattr(epidemie.urllib.request, "urlopen", refus)
    assert epidemie.mettre_a_jour() == ["Sentinelles, réseau coupé"] and not (tmp_path / "epidemie.json").exists()
