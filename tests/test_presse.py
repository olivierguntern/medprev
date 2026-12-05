import journal
import presse

MEDS = [{"n": "DOLIPRANE 1000 mg, comprimé", "c": "paracetamol"}, {"n": "PARACETAMOL BIOGARAN 500 mg", "c": "paracetamol"},
        {"n": "LANTUS 100 unités/ml", "c": "insuline glargine"}, {"n": "UMULINE RAPIDE", "c": "insuline"},
        {"n": "INSULINE ASPART SANOFI", "c": "insuline asparte"},
        {"n": "COTRIMOXAZOLE TEVA", "c": "sulfamethoxazole+trimethoprime"}, {"n": "HUILE DE RICIN", "c": "ricin"},
        {"n": "POUR LE SOMMEIL", "c": "valeriane"}]


def test_trouver():
    d = presse.dictionnaire(MEDS)
    t = lambda x: [c for c, _ in presse.trouver(x, d)]   # noqa: E731
    assert t("Pénurie de Doliprane dans les pharmacies") == ["paracetamol"]
    assert t("Le Doliprane est très vendu.") == []                                  # aucun mot de pénurie
    assert t("Doliprane et tension artérielle") == []                               # la tension artérielle n'est pas une pénurie
    assert t("Tension sur l'insuline glargine (Lantus)") == ["insuline glargine"]   # pas « insuline » en plus
    assert t("Rupture d'insuline") == ["insuline"]
    assert t("rupture : sulfaméthoxazole et triméthoprime") == ["sulfamethoxazole+trimethoprime"]
    assert t("Rupture de stock pour l'huile essentielle") == []                     # mots courants exclus
    assert t("Doliprane " + "mot " * 60 + "rupture") == []                          # trop loin


def test_flux():
    rss = """
<?xml version="1.0"?><rss><channel><item><title>Pénurie de Doliprane</title><link>https://x.fr/a</link>
<pubDate>Tue, 01 Dec 2026 10:00:00 +0100</pubDate><description>&lt;p&gt;Les pharmacies manquent&lt;/p&gt;</description></item>
</channel></rss>"""
    (a,) = presse.articles(rss)
    assert a == {"titre": "Pénurie de Doliprane", "lien": "https://x.fr/a", "resume": "Les pharmacies manquent",
                 "date": "2026-12-01T10:00:00+01:00"}


def test_presse_dans_le_journal(tmp_path, monkeypatch):
    """Un article ne « finit » pas quand il quitte le flux : une seule ligne « debut », oubliée après 120 jours."""
    monkeypatch.setattr(journal, "DOSSIER", tmp_path)
    monkeypatch.setattr(journal, "ETAT", tmp_path / "etat.json")
    art = {"presse:x.fr": {"https://x.fr/a#paracetamol": {"cle": "paracetamol", "nom": "doliprane", "valeur": "Pénurie",
                                                          "debut": "2026-12-01T10:00:00+01:00", "lien": "https://x.fr/a"}}}
    journal.noter({"ansm": {}}, "2026-11-30T07:00:00+01:00")
    assert journal.noter(art, "2026-12-01T12:00:00+01:00") == 1
    assert journal.noter({"presse:x.fr": {}}, "2026-12-02T12:00:00+01:00") == 0
    assert journal.noter(art, "2026-12-03T12:00:00+01:00") == 0
    journal.noter({"presse:x.fr": {}}, "2027-04-10T12:00:00+02:00")
    assert "x.fr/a" not in journal.ETAT.read_text()
