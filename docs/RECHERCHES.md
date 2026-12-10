# Nos recherches : ce qui marche, ce qui ne marche pas

Mis au propre le 4 décembre 2026, complété le 5 décembre. Tout est rejouable avec les scripts de `recherche/` (`PYTHONPATH=src:recherche`).

## Ce qu'on prévoit

Un médicament absent de la liste publique de l'ANSM (ruptures et tensions) y apparaît dans les 3 mois. Les premiers modèles (1 à 6) prévoyaient les signalements annuels des laboratoires : seulement 11 % finissent sur la liste publique, la cible a donc changé. La liste a été reconstituée depuis avril 2021 avec 92 copies.

## Fiabilité

Trois années de test. Le modèle n'apprend que sur ce qui était connu avant, avec les vrais retards de publication. Modèle publié le 5 décembre 2026 au soir (`resultats/qualite.json`, recalculé chaque mois et affiché sur le site) :

| Année testée | AUC | Justes parmi les 200 premiers | Au hasard | Ruptures vues à l'avance |
|---|---|---|---|---|
| 2023-09 à 2024-08 | 0,76 | 4,4 % | 0,9 % | 8 % |
| 2024-09 à 2025-08 | 0,74 | 3,6 % | 0,8 % | 9 % |
| 2025-09 à 2026-08 | 0,73 | 4,9 % | 0,7 % | 13 % |

Marges d'erreur à 95 % (`recherche/fiabilite.py`, `resultats/fiabilite.csv`), en tirant au sort les molécules : justes parmi les 200 premiers entre 2,4 et 6,2 % la première année, 1,6 et 5,2 % la deuxième, 2,9 et 6,5 % la troisième ; ruptures vues à l'avance entre 5 et 12 %, 5 et 14 %, 7 et 17 %. Même au bas de ces marges, le modèle fait 2 à 4 fois mieux que le hasard.

Changements du 5 décembre (`recherche/essais.py`, mêmes trois années pour chaque idée) :
- les signalements annuels des laboratoires arrivent avec un an de retard et n'apportaient rien : retirés. Le modèle est aussi plus petit et plus régulier (8 feuilles par arbre). Parmi les 30 molécules les plus à risque, 15 % de justes au lieu de 11 % ;
- les pourcentages de risque sont calés sur les trois années de test, et plus seulement sur la meilleure ;
- les risques sont recalculés à chaque passage avec la liste du jour (`modele7.py --prevoir`). L'apprentissage reste mensuel : un mois ne sert de leçon qu'une fois terminé, et les ventes n'arrivent qu'une fois par mois. Simulation sur 90 molécules : quand une marque entre sur la liste, le risque des autres marques de la molécule monte dans plus de 9 cas sur 10, multiplié par 7,5 en moyenne pour les molécules à 2-4 marques, par 3,6 pour 5-10 marques et par 3,9 au-delà. Exception notée : la lévothyroxine (54 médicaments), où une entrée de plus change à peine les indices ;
- six variables venaient du catalogue de 2026 (nombre de marques, de laboratoires, générique, intérêt thérapeutique majeur, médicaments homologues, date d'autorisation) : retirées le soir. Sur une année passée, elles connaissent déjà une partie de la suite. Avec elles, la première année testée montait à 7,3 % de justes et la dernière tombait à 3,0 % : leur apport fondait à mesure que l'année testée se rapprochait de 2026. Sans elles, la moyenne des trois années ne bouge pas (4,3 % de justes contre 4,2 %), l'AUC baisse (0,74 contre 0,79) et la dernière année, la plus proche du présent, passe de 3,0 % à 4,9 %. Sur le site, 19 des 30 premières molécules restent les mêmes ;
- les pourcentages plafonnent. La régression logistique qui les calait donnait jusqu'à 19 % aux médicaments les mieux notés, alors que dans les tests ils n'entraient sur la liste qu'une fois sur vingt. L'ancien modèle avait le même défaut : 21 % affichés en moyenne au-delà de 14 %, pour 4,5 % d'entrées. Le calage a maintenant un plafond, appris lui aussi sur les trois années (6,2 % en décembre). Mesuré sur une année mise de côté à tour de rôle, il colle aux entrées observées à tous les niveaux de risque, et fait un peu mieux que la régression seule et que la régression isotone. Le classement ne change pas. Sur le site, 10 molécules dépassent 5 % de risque, contre 13 avec l'ancien modèle.

À retenir :
- le modèle fait mieux que le hasard chaque année, 5 à 7 fois selon l'année, et encore 2 à 4 fois au bas des marges d'erreur ;
- il rate la grande majorité des ruptures ;
- garder une copie du catalogue chaque mois permettra de réessayer honnêtement les six variables retirées ;
- les médicaments retirés de la vente avant 2026 manquent dans l'apprentissage.

## Bilan des versions (10 décembre 2026)

`recherche/bilan_versions.py` rejoue chaque version sur les mêmes données (celles du 10 décembre) et les mêmes trois années. Les chiffres notés le 4 et le 5 décembre avaient été mesurés sur des données qui changeaient d'un essai à l'autre. Moyenne de trois apprentissages (graines) ; écarts avec une marge à 95 % en tirant au sort les molécules, le même tirage pour les deux versions comparées.

| Version | Justes parmi les 200 premiers | Ruptures vues | AUC |
|---|---|---|---|
| Hasard | 0,8 % | 1,8 % | 0,50 |
| Règle à la main, sans apprentissage (autre marque entrée ou présente sur la liste, déjà passé sur la liste dans l'année) | 4,1 % | 8,7 % | 0,72 |
| Régression logistique, mêmes variables que le site | 4,8 % | 11,8 % | 0,69 |
| v1, modèle du 4 décembre (36 variables) | 3,7 % | 8,9 % | 0,75 |
| v1 sans les signalements annuels | 4,3 % | 9,4 % | 0,78 |
| v2, modèle du 5 décembre après-midi (plus régulier, avec le catalogue) | 4,4 % | 9,5 % | 0,79 |
| v3, modèle du site depuis le 5 décembre au soir | 4,4 % | 9,9 % | 0,74 |
| v3 avec la liste d'il y a un mois | 3,7 % | 8,0 % | 0,73 |

Écarts (points) :
- hasard -> règle à la main : justes +3,3 (marge +2,0 à +5,0). C'est le seul gain net : il vient de la liste de l'ANSM elle-même (même molécule, déjà passé) ;
- règle à la main -> v3 : +0,2 (−1,2 à +1,4) ; régression logistique -> v3 : −0,4 (−1,5 à +0,8). Les arbres ne font pas mieux qu'une règle simple ;
- v1 -> v3 : justes +0,8 (−0,1 à +1,7), vues +1,8 (−0,6 à +3,8) : gain probable, pas prouvé. Chaque étape prise seule reste dans la marge ;
- liste d'il y a un mois -> liste du jour (calcul à chaque passage) : justes +0,6 (−0,1 à +1,2), vues +2,0 (−0,1 à +3,4) : gain probable ;
- le catalogue (v2) montait l'AUC sans améliorer les 200 premiers, et son apport fondait d'année en année (7,5 %, 2,6 %, 2,9 % de justes) : fuite confirmée, son retrait était juste.

Contrôle sur des entrées vraiment nouvelles (publiées par l'ANSM du 7 au 10 décembre, après le gel du modèle le 5 au soir) : 4 molécules avaient une prévision (clomipramine, valproate injectable, raltégravir, témozolomide). Le modèle du site les classait 30e, 98e, 143e et 156e sur 2 132, toutes dans les 9 % de molécules notées au moins 3 fois la moyenne (« Risque de manquer »). Le modèle du 4 décembre en plaçait une au 685e rang. Quatre cas : à suivre chaque mois.

## Sources essayées

| Source | Effet seul | Gain dans le modèle |
|---|---|---|
| Ventes mensuelles (Medic'AM) | ventes +30 % : x1,6 | aucun net, 6 mois de retard |
| Prix en France | aucun une fois comparé à des semblables | aucun |
| Fabricants en Inde ou en Chine, certificats retirés (EDQM) | aucun une fois comparé à des semblables | aucun |
| Ruptures en Italie (historique depuis 2021) | aucun pour les médicaments à peu de marques | aucun |
| Rappels de lots aux États-Unis (openFDA, 18 202) | x1,1 | aucun |
| Rappels de lots en France (ANSM, 233 depuis mai 2021) | x0,7 à x1,0 | aucun net : l'écart reste dans la marge d'erreur |
| Laboratoire déjà en difficulté, autre marque de la molécule touchée | x1,7 | oui, dans le modèle |
| Arrêts de vente des concurrents (annoncés sur la liste ou dans la base) | non mesuré seul | aucun |
| Usines communes (notices officielles : 10 063 médicaments sur 12 352 ont une usine connue) | x1,6 quand l'usine fabrique un médicament déjà sur la liste | aucun |
| Épidémies en France (Sentinelles), pour 696 médicaments respiratoires : antibiotiques, oseltamivir, paracétamol, ibuprofène, salbutamol, toux, corticoïdes | grippe en hausse de moitié en un mois : x3,9 (marge 2,0 à 6,9), 1 médicament sur 20 entre sur la liste dans les 3 mois, contre 1 sur 89 le reste du temps ; infections respiratoires en hausse : x3,2 | aucun net sur les 200 premiers |
| Grippe en Chine (OMS FluNet) | aucun (x0,7 à x0,8) | aucun net |
| Grippe aux États-Unis (OMS FluNet) | en hausse : x2,9, mais même saison qu'en France | aucun net |
| Gastro en France (Sentinelles), médicaments digestifs | trop peu d'entrées pour conclure (17) | aucun net |
| Commerce extérieur de l'Union (Comext), 15 principes actifs : importations en baisse de 30 %, exportations vers les États-Unis en hausse de 50 % | aucun (x0,6 et x0,8) | aucun net |
| Même source : prix au kilo des importations en hausse de 30 % | x1,7 à x1,9, dans la marge | aucun net |
| Même source : importations de Chine en hausse de 30 % (idée venue après avoir vu les chiffres) | x4,3 (marge 1,9 à 7,2) ; en baisse : x0,2 | à confirmer sur les mois à venir |
| Pénuries aux États-Unis (63 copies mensuelles de la liste de la FDA, 2019 à 2026, puis openFDA ; 305 noms américains sur 449 reliés à une molécule française) | aucun au moment de la pénurie américaine (x1,0) ni juste après (x0,4, sur 19 entrées seulement) ; ces molécules manquent 1,6 fois plus souvent en France en général | aucun |
| Usines non conformes en Europe (EudraGMDP : 81 rapports des autorités européennes depuis fin 2019 ; reliés aux médicaments par les certificats EDQM de la société ou par le principe actif nommé) | aucun : moins d'entrées que prévu (x0,3 à x0,4) | aucun |
| Usines bloquées à la frontière américaine (liste rouge 66-40 de la FDA : 541 usines et leur date d'ajout, avec 68 copies d'archive.org depuis 2018 pour celles qui en sont sorties ; reliées par les certificats EDQM) | x1,4 (marge 0,4 à 2,7) ; x8 pour les sociétés de 10 certificats au plus (marge 0 à 25), porté par deux cas sur sept : sertraline (usine Tyche bloquée en janvier 2025, sur la liste en mars 2025) et quétiapine (usine Almon bloquée en juin 2026, sur la liste en novembre 2026) | aucun net |
| Même brique de fabrication (idée d'Olivier, 10 décembre 2026) : 23 familles chimiques fixées à l'avance (noyau des pénicillines, des céphalosporines, des stéroïdes, des sartans, des phénothiazines…), structures de ChEMBL, 319 molécules ; signal = une autre molécule de la famille, sans principe actif commun, entrée sur la liste dans les 3 derniers mois (`recherche/briques.py`) | x1,1 (marge 0,8 à 1,5) ; en dehors de sa classe ATC : x0,7 (0,5 à 1,1). Repère : même classe ATC x3,6 (2,5 à 4,9), déjà dans le modèle. Les familles tombent plutôt ensemble le même mois (pénicillines) qu'à la suite | non testé : pas d'effet seul |

Non testées : stocks des grossistes et des pharmacies (DP-Ruptures, Vigirupture : réservés aux professionnels) ; consultations Wikipédia (accès limité). Les faillites de laboratoires sont trop rares pour un test.

Méthode des sources en amont (`recherche/amont.py`, `epidemies.py`, `commerce.py`, `usa.py`, `usines.py`, 6 décembre 2026) : la liste de l'ANSM sert seulement de juge. Effet seul : à mois égal, les médicaments concernés entrent-ils plus souvent sur la liste dans les 3 mois quand le signal est allumé ? On compare au reste des médicaments le même mois, ce qui neutralise l'hiver et les grandes mises à jour de la liste. Marge à 95 % en tirant au sort les molécules ; seulement 5 hivers, donc prudence. Gain dans le modèle : les trois années de test, avec et sans la source. Lecture : les épidémies annoncent bien une hausse des ruptures de médicaments respiratoires, mais le modèle n'en tire pas de meilleurs 200 premiers. Les importations semblent suivre la demande : quand un produit manque, l'Europe en commande davantage en Chine. Les pénuries américaines ne précèdent pas les françaises. Une usine indienne ou chinoise bloquée par la FDA a précédé deux pénuries françaises entières, mais deux cas ne prouvent rien : à vérifier sur la suite, avec l'octréotide (usine Chengdu Shengnuo, titulaire d'un certificat EDQM, ajoutée à la liste rouge le 19 septembre 2026 ; aucune octréotide sur la liste de l'ANSM au 6 décembre 2026).

## Détecteur de pénuries non déclarées

- Ventes divisées par deux, toutes marques réunies : 12 des 20 cas d'avril à juin 2026 étaient connus de l'ANSM. Les 8 autres restent à vérifier.
  Sur tout l'historique, le lien est faible : 18 % des chutes correspondent à une rupture ou une tension de l'ANSM, contre 13 % pour des molécules prises au hasard (`chutes_de_ventes.py`, avant de retirer les médicaments déremboursés et ceux des épidémies). Ce détecteur n'est donc pas encore validé.
- Molécule absente chez les voisins, avec 5 médicaments ou moins en France : le 4 décembre 2026, 21 % étaient en rupture ou tension en France quand elle manquait dans 2 pays sur 4, contre 5 % quand elle ne manquait nulle part. C'est un indice du moment, pas une prévision. Mesuré avec 4 pays. Le 10 décembre 2026, avec les 3 pays du site (Belgique, Espagne, Italie) : 69 molécules manquent dans 2 pays ou plus, 36 % d'entre elles sont en rupture ou tension en France (Espagne et Italie seules : 42 molécules, 38 %).

## Autres marques de la même molécule

Quand une marque entre sur la liste de l'ANSM, une autre marque de la même molécule y entre dans les 3 mois une fois sur 24 (4,2 %), contre une fois sur 130 en temps normal (0,77 %) : 5 fois plus. Pour les molécules de 2 à 5 médicaments : 5,5 % contre 0,83 %, 7 fois plus. Copies de la liste de mai 2021 à novembre 2026, `recherche/meme_molecule.py`. C'est la raison de l'alerte « même molécule » du site.

## Journal des signaux (depuis le 6 décembre 2026)

Chaque passage sur GitHub note dans `data/journal/AAAA-MM.csv` ce que chaque source signale, avec la date : nouvelles lignes de la liste de l'ANSM (avec ses dates de début et de publication), chutes de ventes, listes de la Belgique, de l'Espagne et de l'Italie, molécules au-dessus du seuil de risque. Une ligne par changement (début, fin, changement de statut pour l'ANSM). L'historique git date chaque ligne : on peut prouver qu'un signal a été vu avant la publication de l'ANSM.

Presse (depuis le 6 décembre 2026, `src/presse.py`) : 13 flux RSS autorisés par leur robots.txt, dont 5 de presse médicale ou pharmaceutique (Vidal, Le Quotidien du pharmacien, Le Moniteur des pharmacies, What's up doc, Egora). Un médicament compte s'il est cité à moins de 40 mots de « rupture », « pénurie », « tension »… Recherche de mots, sans IA. Écartés : Google Actualités, 20 Minutes et Ouest-France (robots.txt), Sud Ouest et La Voix du Nord (accès refusé), GDELT (pas d'archives avant trois mois, refus répétés). Premier relevé (flux du 5 décembre, 69 citations d'un médicament présent sur la liste de l'ANSM) : 65 parues après la publication de l'ANSM, 3 le même jour, 1 avant. Vidal reprend la liste de l'ANSM avec 0 à 7 jours de décalage. La presse générale n'a cité aucun médicament précis. À confirmer avec le journal.

But : mesurer sur des données réelles, et non sur des simulations du passé, quelle source annonce les pénuries le plus tôt et le plus juste. `recherche/comparer_sources.py` donne, pour chaque source, la part des nouvelles entrées de l'ANSM annoncées, l'avance médiane en jours et la justesse (part de ses signaux suivis d'une entrée dans les 90 jours). Premiers chiffres utiles après quelques mois. Toute nouvelle source (presse, par exemple) s'y ajoute de la même façon.

## Pièges rencontrés

- « 25 µg » était lu « 25 g » (trouvé par un test, corrigé).
- 124 rappels de l'ANSM portent la date d'avril 2021, celle du déménagement de son site.
- « Acide folique » et « acide valproïque » partageaient la même clé.

## Ce qui ferait vraiment avancer

Les données que personne ne publie : stocks des grossistes. Pistes : les grossistes-répartiteurs, l'ANSM. Connaître le stock de chaque pharmacie ne fait pas partie du projet (décision du 5 décembre 2026) : la rubrique Pharmacies sert seulement à trouver qui appeler.
