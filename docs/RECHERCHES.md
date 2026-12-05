# Nos recherches : ce qui marche, ce qui ne marche pas

Mis au propre le 4 décembre 2026, complété le 5 décembre. Tout est rejouable avec les scripts de `recherche/` (`PYTHONPATH=src:recherche`).

## Ce qu'on prévoit

Un médicament absent de la liste publique de l'ANSM (ruptures et tensions) y apparaît dans les 3 mois. Les premiers modèles (1 à 6) prévoyaient les signalements annuels des laboratoires : seulement 11 % finissent sur la liste publique, la cible a donc changé. La liste a été reconstituée depuis avril 2021 avec 92 copies.

## Fiabilité

Trois années de test. Le modèle n'apprend que sur ce qui était connu avant, avec les vrais retards de publication. Modèle publié le 5 décembre 2026 (`resultats/qualite.json`, recalculé chaque mois et affiché sur le site) :

| Année testée | AUC | Justes parmi les 200 premiers | Au hasard | Ruptures vues à l'avance |
|---|---|---|---|---|
| 2023-09 à 2024-08 | 0,78 | 7,3 % | 0,9 % | 13 % |
| 2024-09 à 2025-08 | 0,81 | 2,2 % | 0,8 % | 6 % |
| 2025-09 à 2026-08 | 0,78 | 3,0 % | 0,7 % | 7 % |

Changements du 5 décembre (`recherche/essais.py`, mêmes trois années pour chaque idée) :
- les signalements annuels des laboratoires arrivent avec un an de retard et n'apportaient rien : retirés. Le modèle est aussi plus petit et plus régulier (8 feuilles par arbre). Parmi les 30 molécules les plus à risque, 15 % de justes au lieu de 11 % ;
- les pourcentages de risque sont calés sur les trois années de test, et plus seulement sur la meilleure.

À retenir :
- le modèle fait mieux que le hasard chaque année, 3 à 8 fois selon l'année ;
- il rate la grande majorité des ruptures ;
- six variables viennent du catalogue de 2026 (nombre de marques, de laboratoires, générique, intérêt thérapeutique majeur, médicaments homologues, date d'autorisation). Sans elles, l'AUC moyenne tombe de 0,79 à 0,74, mais la part de justes parmi les 200 premiers ne bouge pas (4,2 % contre 4,3 %), et elle monte la dernière année (4,5 % contre 2,8 %). L'AUC des essais sur le passé est donc sans doute un peu flatteuse, pas le classement. Garder une copie du catalogue chaque mois réglera la question ;
- les médicaments retirés de la vente avant 2026 manquent dans l'apprentissage.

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

Non testées : EudraGMDP, usines non conformes en Europe (le site ne répondait pas) ; stocks des grossistes et des pharmacies (DP-Ruptures, Vigirupture : réservés aux professionnels) ; consultations Wikipédia (accès limité). Les ruptures américaines n'ont pas d'historique. Les faillites de laboratoires sont trop rares pour un test.

## Détecteur de pénuries non déclarées

- Ventes divisées par deux, toutes marques réunies : 12 des 20 cas d'avril à juin 2026 étaient connus de l'ANSM. Les 8 autres restent à vérifier.
  Sur tout l'historique, le lien est faible : 18 % des chutes correspondent à une rupture ou une tension de l'ANSM, contre 13 % pour des molécules prises au hasard (`chutes_de_ventes.py`, avant de retirer les médicaments déremboursés et ceux des épidémies). Ce détecteur n'est donc pas encore validé.
- Molécule absente chez les voisins, avec 5 médicaments ou moins en France : le 4 décembre 2026, 21 % étaient en rupture ou tension en France quand elle manquait dans 2 pays sur 4, contre 5 % quand elle ne manquait nulle part. C'est un indice du moment, pas une prévision. Mesuré avec 4 pays ; le site public n'en utilise que 2.

## Pièges rencontrés

- « 25 µg » était lu « 25 g » (trouvé par un test, corrigé).
- 124 rappels de l'ANSM portent la date d'avril 2021, celle du déménagement de son site.
- « Acide folique » et « acide valproïque » partageaient la même clé.

## Ce qui ferait vraiment avancer

Les données que personne ne publie : stocks des grossistes et des pharmacies. Pistes : l'Ordre des pharmaciens (DP-Ruptures), les grossistes-répartiteurs, les éditeurs de sites de pharmacies, l'ANSM.
