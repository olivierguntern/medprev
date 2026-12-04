import pytest

import pharmacies as P

ET = "structureet;{f};;NOM LONG;PHARMACIE DU PARC;;;16;BD;AUGUSTE PAGEOT;;;;;;44000 NANTES CEDEX 1;02 40 76 01 14;;620"


def test_construire():
    finess = "\n".join([ET.format(f="440001"), ET.format(f="440002").replace(";620", ";101"), "geolocalisation;440001;355000;6689000"])
    osm = [{"tags": {"ref:FR:FINESS": "440001", "name": "Pharmacie du parc", "website": "www.parc.fr", "opening_hours": "Mo-Sa 09:00-19:00"}}]
    l = P.construire(finess, osm)
    assert l == [{"n": "Pharmacie du parc", "a": "16 boulevard Auguste Pageot", "v": "44000 NANTES", "t": "0240760114",
                  "w": "https://www.parc.fr", "h": "lun-sam 09:00-19:00", "x": 355.0, "y": 6689.0}]


def test_site_retrouve_par_telephone():
    l = P.construire(ET.format(f="1"), [{"tags": {"phone": "+33 2 40 76 01 14", "website": "https://parc.fr"}}])
    assert l[0]["w"] == "https://parc.fr"


@pytest.mark.parametrize("w", ["javascript:alert(1)", "data:text/html,x", "pas un site"])
def test_adresses_dangereuses_refusees(w):
    assert P.web_de({"website": w}) == ""


def test_liste_incomplete_refusee(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "SORTIE", tmp_path / "p.json")
    with pytest.raises(ValueError):
        P.ecrire([{"t": ""}] * 100)
    assert not P.SORTIE.exists()
