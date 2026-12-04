# Nos recherches : ce qui marche, ce qui ne marche pas

Mis au propre le 4 décembre 2026. Tout est rejouable avec les scripts de `recherche/` (`PYTHONPATH=src:recherche`).

## Ce qu'on prévoit

Un médicament absent de la liste publique de l'ANSM (ruptures et tensions) y apparaît dans les 3 mois. Les premiers modèles (1 à 6) prévoyaient les signalements annuels des laboratoires : seulement 11 % finissent sur la liste publique, la cible a donc changé. La liste a été reconstituée depuis avril 2021 avec 92 copies.

## Fiabilité (`fiabilite.py`)

Trois années de test. Le modèle n'apprend que sur ce qui était connu avant, avec les vrais retards de publication. Entre crochets, la marge d'erreur à 95 % (molécules tirées au sort avec remise).

| Année testée | AUC | Justes parmi les 200 premiers | Au hasard | Ruptures vues à l'avance |
|---|---|---|---|---|
| 2023-09 à 2024-08 | 0,72 [0,61 ; 0,82] | 3,8 % [1,5 ; 6,3] | 0,9 % | 8 % [4 ; 13] |
| 2024-09 à 2025-08 | 0,71 [0,67 ; 0,75] | 2,5 % [1,3 ; 3,9] | 0,9 % | 5 % [2 ; 9] |
| 2025-09 à 2026-08 | 0,83 [0,79 ; 0,88] | 6,1 % [2,1 ; 11,5] | 0,7 % | 15 % [7 ; 24] |

À retenir :
- le modèle fait mieux que le hasard chaque année, 3 à 9 fois selon l'année ;
- il rate la grande majorité des ruptures ;
- les chiffres annoncés avant ce contrôle (AUC 0,83, une rupture sur cinq) venaient de la meilleure année, et d'un seul essai ;
- une partie des variables vient du catalogue de 2026 (nombre de marques, de laboratoires). Sans elles, l'AUC perd jusqu'à 0,05 : les essais sur le passé peuvent être un peu flatteurs. Garder une copie du catalogue chaque mois réglera la question ;
- les médicaments retirés de la vente avant 2026 manquent dans l'apprentissage ;
- les pourcentages de risque affichés sont calés sur la dernière année de test, la meilleure : ils sont sans doute trop élevés les autres années.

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
