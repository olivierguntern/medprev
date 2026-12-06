"""Piste 4 : une usine déclarée non conforme annonce-t-elle une rupture en France ?

PYTHONPATH=src:recherche python recherche/usines.py [--liens]
Source : EudraGMDP (EMA), rapports de non-conformité aux bonnes pratiques de fabrication émis par les autorités européennes
(usine, pays, date, activités, nature des écarts, mesures : interdiction de livrer, rappel, suspension du certificat…). La
liste publique remonte à fin 2019. Le site n'envoie pas son certificat intermédiaire : on le prend chez DigiCert, à l'adresse
que donne le certificat du site.
Lien avec les médicaments français, de trois façons :
- notice : l'usine est l'un des fabricants inscrits dans la notice (société + code postal) ;
- EDQM : la société détient, dans le même pays, un certificat EDQM pour un principe actif ;
- rapport : le rapport nomme le principe actif.
Seconde source : la liste rouge de la FDA (alerte à l'importation 66-40, usines dont les produits sont bloqués à la frontière
américaine pour non-respect des bonnes pratiques), avec la date d'ajout de chaque usine. Seules les usines encore sur la liste
y figurent : celles qui en sont sorties manquent. Lien par les certificats EDQM, comme ci-dessus.
Une société qui détient beaucoup de certificats a plusieurs usines : le lien « petits fabricants » se limite aux sociétés de
10 certificats au plus, pour viser la bonne usine.
--liens : affiche chaque rapport et les médicaments reliés, sans mesurer.
"""
import http.cookiejar
import io
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

import amont
import modele5 as m5
import notices
from essais import cle_usine
from usa import TRADUCTIONS, simple, son

SITE = "https://eudragmdp.ema.europa.eu/inspections"
RECHERCHE = f"{SITE}/gmpc/searchGMPNonCompliance.do"
INTERMEDIAIRE = "http://cacerts.digicert.com/DigiCertG5TLSRSA4096SHA3842021CA1-1.crt"
PAYS = {"india": "IN", "china": "CN", "spain": "ES", "italy": "IT", "germany": "DE", "france": "FR", "portugal": "PT", "poland": "PL",
        "netherlands": "NL", "hungary": "HU", "slovenia": "SI", "czech republic": "CZ", "czechia": "CZ", "korea, republic of": "KR",
        "republic of korea": "KR", "taiwan": "TW", "japan": "JP", "united states": "US", "canada": "CA", "switzerland": "CH",
        "israel": "IL", "turkey": "TR", "turkiye": "TR", "mexico": "MX", "brazil": "BR", "argentina": "AR", "pakistan": "PK",
        "bangladesh": "BD", "united kingdom": "GB", "ireland": "IE", "belgium": "BE", "austria": "AT", "greece": "GR", "malta": "MT",
        "cyprus": "CY", "croatia": "HR", "romania": "RO", "bulgaria": "BG", "denmark": "DK", "sweden": "SE", "finland": "FI",
        "slovakia": "SK", "lithuania": "LT", "latvia": "LV", "estonia": "EE", "jordan": "JO", "egypt": "EG", "vietnam": "VN",
        "viet nam": "VN", "singapore": "SG", "thailand": "TH", "indonesia": "ID", "malaysia": "MY", "south africa": "ZA", "ukraine": "UA",
        "russian federation": "RU", "belarus": "BY", "armenia": "AM", "georgia": "GE", "iran": "IR", "saudi arabia": "SA",
        "korea (the republic of)": "KR", "korea": "KR", "taiwan, province of china": "TW", "hong kong": "HK", "sri lanka": "LK",
        "aruba": "AW", "dominican republic": "DO", "colombia": "CO", "chile": "CL", "peru": "PE", "australia": "AU", "new zealand": "NZ"}
FDA_6640 = "https://www.accessdata.fda.gov/cms_ia/importalert_189.html"
PETIT = 10   # certificats EDQM au plus pour un « petit fabricant »
# mots trop communs pour reconnaître une société : formes juridiques, métiers, provinces et villes de Chine et d'Inde
COMMUNS = set("""co ltd limited private pvt public plc inc llc corp corporation company group holding holdings sa sas sarl spa srl sl slu
gmbh ag kg bv nv as ab oy kft zrt doo sro sp zoo pharma pharmaceutical pharmaceuticals pharmaceutique pharmaceutica farmaceutica
farmaceutici chemical chemicals chemistry chem industries industry industrial industrie laboratories laboratory laboratoires
laboratorios laboratorio labs lab drugs drug life sciences science healthcare health care biotech biotechnology bio biocare
biologics medical medicines medicine remedies formulations organics api active ingredients technologies technology
international global enterprises products manufacturing the and of de del la le les zhejiang jiangsu shandong hubei hebei henan
sichuan guangdong shanghai beijing tianjin anhui fujian jiangxi hunan shaanxi shanxi liaoning jilin chongqing inner mongolia
xian wuhan nanjing hangzhou suzhou changzhou taizhou jinan qilu shijiazhuang zhuhai shenzhen guangzhou chengdu harbin dalian
qingdao ningbo wenzhou hyderabad mumbai bangalore bengaluru ahmedabad vadodara baroda gujarat maharashtra telangana chennai
delhi new north south east west yangzhou nantong lianyungang jinhua shaoxing huzhou jiaxing linhai xianju weifang zibo yantai
dezhou liaocheng jining linyi xinxiang zhengzhou kaifeng luoyang shenyang anshan baoding cangzhou handan changsha nanchang hefei
fuzhou xiamen kunming nanning guilin lanzhou yinchuan hohhot wuxi zhenjiang yancheng xuzhou huaian suqian jiangyin zhangjiagang
kunshan ningxia guangxi yunnan guizhou hainan gansu qinghai xinjiang heilongjiang yulin pune aurangabad nashik thane navi vapi
ankleshwar bharuch surat rajkot visakhapatnam vijayawada kolkata jaipur baddi solan dehradun haridwar chandigarh mohali goa indore
bhopal sikkim plastic plastics packaging paper commodity daily instrument instruments""".split())


def ouvreur():
    """Client avec la chaîne de certificats complétée et une session (la recherche est gardée côté serveur)."""
    ctx = ssl.create_default_context()
    der = amont.telecharger(INTERMEDIAIRE, "digicert_g5_tls_rsa4096_ca1.crt", jours=3650)
    ctx.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(der))
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), urllib.request.HTTPSHandler(context=ctx))
    o.addheaders = [("User-Agent", amont.AGENT)]
    return o


def session():
    """Recherche de tous les rapports depuis 2005 : la liste et les fiches se lisent ensuite dans cette session."""
    o = ouvreur()
    o.open(f"{SITE}/displayWelcome.do", timeout=120).read()
    corps = urllib.parse.urlencode({"formid": "frmGMPCSearch", "fromDate": "2005-01-01", "toDate": time.strftime("%Y-%m-%d"),
                                    "btnSearchGMPNC": "Search"}).encode()
    o.open(RECHERCHE, corps, timeout=300).read()
    time.sleep(3)
    return o


def rapports():
    """Liste des rapports de non-conformité et texte de chacun (copies gardées dans data/amont)."""
    o = None
    liste = amont.CACHE / "eudragmdp_ncr.xls"
    if not liste.exists() or time.time() - liste.stat().st_mtime > 7 * 86400:
        o = session()
        liste.write_bytes(o.open(f"{RECHERCHE}?ctrl=searchGMPNCResultControlList&action=ExportList", timeout=300).read())
    x = pd.read_excel(io.BytesIO(liste.read_bytes()), header=None, dtype=str, engine="xlrd")
    tete = x.index[x.iloc[:, 0].fillna("").str.contains("Report Number")][0]
    x = x.iloc[tete + 1:].dropna(subset=[1])
    d = pd.DataFrame({"rapport": x[0], "ref": x[1], "usine": x[3], "adresse": x[5].fillna("") + " " + x[6].fillna("") + " " + x[7].fillna(""),
                      "ville": x[9].fillna(""), "cp": x[10].fillna(""), "pays": x[11].fillna(""),
                      "date": pd.to_datetime(x[15], errors="coerce")}).reset_index(drop=True)
    textes = []
    for ref in d["ref"]:
        f = amont.CACHE / f"eudragmdp_{ref}.html"
        if not f.exists():
            o = o or session()
            f.write_bytes(o.open(f"{RECHERCHE}?ctrl=searchGMPNCResultControlList&action=Drilldown&param={ref}", timeout=300).read())
            time.sleep(3)
        h = f.read_bytes().decode("utf-8", "replace")
        t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
        t = re.sub(r"&#160;|&nbsp;|&#13;", " ", re.sub(r"<[^>]+>", "\n", t))
        textes.append(re.sub(r"\s+", " ", t))
    d["texte"] = textes
    d["partie2"] = [t[t.find("Part 2"):t.find("Part 3")] for t in textes]
    d["nature"] = [t[t.find("Nature of non-compliance"):t.find("Additional comments")] for t in textes]
    d["code_pays"] = d["pays"].str.lower().str.strip().map(PAYS).fillna("?")
    return d


def liste_rouge():
    """Usines de la liste rouge de la FDA (alerte 66-40) : nom, pays, date d'ajout (première date publiée de ses produits)."""
    h = amont.telecharger(FDA_6640, "fda_ia_66-40.html").decode("utf-8", "replace")
    lignes = []
    for b in re.split(r'<div class="div-info">', h)[1:]:
        nom = re.search(r'div-name floatleft">\s*(.*?)\s*</div>', b, re.S)
        adr = re.search(r'<div class="clear">(.*?)</div>', b, re.S)
        dates = pd.to_datetime(re.findall(r"Date Published\s*:\s*(\d\d/\d\d/\d{4})", b), format="%m/%d/%Y")
        a = re.sub(r"\s+", " ", simple(adr.group(1))).strip(" ,") if adr else ""
        pays = max((k for k in PAYS if a.endswith(k)), key=len, default=None)
        if nom and len(dates):
            lignes.append({"usine": nom.group(1).strip(), "adresse": a, "code_pays": PAYS.get(pays, "?"), "date": dates.min()})
    return pd.DataFrame(lignes)


def societe(nom):
    """Premier mot distinctif d'un nom de société."""
    mots = [m for m in re.findall(r"[a-z]+", simple(nom)) if m not in COMMUNS and len(m) > 2]
    return mots[0] if mots else None


def liens(d, p):
    """Pour chaque rapport : médicaments français reliés, par voie."""
    fiches = notices.lues()
    par_usine = {}
    for i, c in enumerate(p["cis"]):
        for f in fiches.get(c, {}).get("fab", []):
            par_usine.setdefault(cle_usine(f), set()).add(i)
    cep = m5.lire_cep()
    cep["societe"] = cep["titulaire"].str.replace(r"\s+[A-Z]{2}$", "", regex=True).map(societe)
    racines_cep = cep.groupby(["societe", "pays"])["racine"].apply(set).to_dict()
    nb_cep = cep.groupby(["societe", "pays"]).size().to_dict()
    composants = {}   # racine d'un principe actif -> médicaments
    for i, cle in enumerate(p["cle"].fillna("")):
        for c in cle.split("+"):
            if c:
                composants.setdefault(m5.racine_inn(c), set()).add(i)
                composants.setdefault(son(simple(c)), set()).add(i)
    res = []
    for r in d.itertuples():
        bloc = f"{r.usine}\n{r.adresse}\n{getattr(r, 'cp', '')} {getattr(r, 'ville', '')}\n{getattr(r, 'pays', '')}"
        notice = par_usine.get(cle_usine(bloc), set())
        cle = (societe(r.usine), r.code_pays)
        rac = racines_cep.get(cle, set())
        edqm = set().union(*(composants.get(x, set()) for x in rac)) if rac else set()
        texte = getattr(r, "partie2", "") + " " + getattr(r, "nature", "")
        mots = {son(TRADUCTIONS.get(m, m)) for m in re.findall(r"[a-z]+", simple(texte)) if len(m) >= 7}
        cites = {m for m in mots if m in composants}
        res.append({"notice": notice, "edqm": edqm, "edqm_petit": edqm if nb_cep.get(cle, 0) <= PETIT else set(),
                    "rapport": set().union(*(composants[m] for m in cites)) if cites else set(),
                    "substances": sorted(cites), "racines_cep": sorted(rac)})
    return res


def main():
    sit, ok, suite = amont.contexte()
    p = sit[0]
    d = rapports()
    L = liens(d, p)
    print(f"Rapports : {len(d)}, du {d['date'].min():%Y-%m-%d} au {d['date'].max():%Y-%m-%d} ; pays : {d['pays'].value_counts().head(6).to_dict()}")
    for voie in ("notice", "edqm", "rapport"):
        n = sum(1 for x in L if x[voie])
        print(f"  reliés par {voie} : {n} rapports, {len(set().union(*(x[voie] for x in L)))} médicaments")
    if "--liens" in sys.argv:
        for r, x in zip(d.itertuples(), L):
            if x["notice"] or x["edqm"] or x["rapport"]:
                noms = p["nom"].to_numpy()
                print(f"{r.date:%Y-%m} {r.usine[:40]:40} {r.pays[:12]:12} notice {len(x['notice']):3} edqm {len(x['edqm']):3} "
                      f"rapport {len(x['rapport']):3} {x['substances'][:4]} {x['racines_cep'][:4]} ex. {[noms[i][:25] for i in sorted(x['notice'])[:2]]}")
        return
    rouge = liste_rouge()
    R = liens(rouge, p)
    print(f"Liste rouge de la FDA : {len(rouge)} usines, dont {int((rouge['date'] >= '2019-01-01').sum())} ajoutées depuis 2019 ; "
          f"reliées par EDQM : {sum(1 for x in R if x['edqm'])}, dont petits fabricants : {sum(1 for x in R if x['edqm_petit'])}")
    mois = {m: k for k, m in enumerate(amont.m7.MP)}

    def signal(tab, L, voie):
        s = np.zeros(ok.shape, bool)
        for date, x in zip(tab["date"], L):
            k = mois.get(pd.Period(date, "M"))
            for i in x[voie] if k is not None else ():
                s[i, k:k + 3] = True   # rapport du mois t : signal allumé de t à t+2
        return s

    sig = {"EudraGMDP, principe actif nommé": signal(d, L, "rapport"),
           "EudraGMDP, certificat EDQM de la société": signal(d, L, "edqm"),
           "EudraGMDP, idem, petits fabricants": signal(d, L, "edqm_petit"),
           "FDA, certificat EDQM de la société": signal(rouge, R, "edqm"),
           "FDA, idem, petits fabricants": signal(rouge, R, "edqm_petit")}
    sig["précis : nommé ou petit fabricant"] = sig["EudraGMDP, principe actif nommé"] | sig["EudraGMDP, idem, petits fabricants"] | \
        sig["FDA, idem, petits fabricants"]
    lignes = []
    for v, s in sig.items():
        exp = s.any(1)
        lignes.append({"voie": v, "médicaments": int(exp.sum()), "cases allumées": int((s & ok).sum()),
                       **amont.effet(exp, s, ok, suite, p["cle"].to_numpy())})
    print(pd.DataFrame(lignes).round(2).to_string(index=False), flush=True)
    print(amont.gain(sit, {"usine_non_conforme": sig["précis : nommé ou petit fabricant"].astype(float)}).round(4).to_string(index=False))

if __name__ == "__main__":
    main()
