"""Lecture de la page de l'ANSM, dans ses présentations d'hier et d'aujourd'hui."""
import pytest

import ansm

LIGNE = '<tr class="product-item" data-href="{lien}"><td>{s}</td><td>{d}</td><td>{n}</td><td></td><td>{dom}</td></tr>'


def page(*lignes):
    return "<table>" + "".join(LIGNE.format(**{"lien": "/x", "s": "Rupture de stock", "d": "04/12/2026", "dom": "", **l}) for l in lignes) + "</table>"


@pytest.mark.parametrize("nom, attendu, cle", [
    ("Azactam 1 g, poudre &ndash; [aztréonam]", "Azactam 1 g, poudre", "aztreonam"),
    ("[MAJ] Clomid 50 mg, comprimé – [clomifène]", "Clomid 50 mg, comprimé", "clomifene"),
    ("Sabril 500 mg (vigabatrin)", "Sabril 500 mg", "vigabatrin"),                       # avant 2023
    ("Spécialités à base de prednisolone", "Spécialités à base de prednisolone", "prednisolone"),
])
def test_noms(nom, attendu, cle):
    t = ansm.lire_page(page({"n": nom}))
    assert (t["nom"][0], t["cle"][0]) == (attendu, cle)


def test_champs():
    t = ansm.lire_page(page({"n": "A [aztréonam]", "s": "Tension d'approvisionnement", "dom": "Cardiologie", "lien": "/disponibilites/a"}))
    assert t.iloc[0].to_dict() == {"statut": "Tension d'approvisionnement", "date": "04/12/2026", "nom": "A", "mol": "aztréonam", "cle": "aztreonam",
                                   "domaine": "Cardiologie", "lien": "/disponibilites/a"}


def test_page_vide():
    assert list(ansm.lire_page("<html>maintenance</html>").columns) == ["statut", "date", "nom", "mol", "cle", "domaine", "lien"]


class Reponse:
    def __init__(self, t):
        self.t = t

    def read(self):
        return self.t.encode()


@pytest.fixture
def copie(tmp_path, monkeypatch):
    monkeypatch.setattr(ansm, "HISTORIQUE", tmp_path / "historique")
    monkeypatch.setattr(ansm, "LECTURE", tmp_path / "lecture.txt")
    monkeypatch.setattr(ansm, "CODES", tmp_path / "codes.txt")
    ansm.HISTORIQUE.mkdir()
    ansm.lire_page(page({"n": "Ancien [x]"})).drop(columns="cle").to_csv(ansm.HISTORIQUE / "2026-01-01.csv", index=False)
    ansm.LECTURE.write_text("2026-01-01T09:00:00+01:00")


def test_page_en_panne_garde_l_ancienne(copie, monkeypatch):
    """Une page d'erreur (moins de 100 lignes) ne doit pas effacer la dernière bonne copie."""
    monkeypatch.setattr(ansm.urllib.request, "urlopen", lambda *a, **k: Reponse("<html>erreur 500</html>"))
    t, frais = ansm.situation_officielle()
    assert not frais and list(t["nom"]) == ["Ancien"]


def test_pas_de_reseau(copie, monkeypatch):
    def panne(*a, **k):
        raise OSError("réseau coupé")
    monkeypatch.setattr(ansm.urllib.request, "urlopen", panne)
    t, frais = ansm.situation_officielle()
    assert not frais and len(t) == 1


def test_nouvelle_page(copie, monkeypatch):
    monkeypatch.setattr(ansm.urllib.request, "urlopen", lambda *a, **k: Reponse(page(*({"n": f"M{i} [x]"} for i in range(150)))))
    t, frais = ansm.situation_officielle()
    assert frais and len(t) == 150 and len(list(ansm.HISTORIQUE.glob("*.csv"))) == 2


def test_date_gardee_dans_les_donnees(copie, monkeypatch):
    """Après un git clone, les fichiers ont l'air neufs : seule la date enregistrée compte."""
    assert ansm.lue_le().year == 2026 and ansm.lue_le().month == 1
    monkeypatch.setattr(ansm.urllib.request, "urlopen", lambda *a, **k: Reponse(page(*({"n": f"M{i} [x]"} for i in range(150)))))
    ansm.situation_officielle()
    monkeypatch.setattr(ansm.urllib.request, "urlopen", lambda *a, **k: pytest.fail("déjà lue il y a moins de 6 heures"))
    assert ansm.situation_officielle()[1]


def test_codes_officiels(tmp_path, monkeypatch):
    """Seul le médicament cité est marqué, pas les autres marques de la molécule."""
    monkeypatch.setattr(ansm, "CODES", tmp_path / "codes.txt")
    base = "https://ansm.sante.fr/disponibilites-des-produits-de-sante/medicaments/"
    ansm.CODES.write_bytes("\r\n".join([f"11111111\t\t2\tTension\t\t\t\t{base}creon-5000", f"22222222\t3400930219850\t1\tRupture\t\t\t\t{base}xarelto",
                                        "ligne abîmée"]).encode("latin-1"))
    assert ansm.lire_codes() == {"creon-5000": "11111111", "xarelto": "22222222*"}
