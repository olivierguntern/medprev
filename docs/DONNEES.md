# Sources et droits

Conditions lues le 4 décembre 2026. À relire avant la mise en ligne, puis une fois par an.

| Source | Sert à | Site public | Condition |
|---|---|---|---|
| ANSM, liste des ruptures et listes annuelles | liste officielle, apprentissage | oui | citer la source et la date, ne pas déformer |
| Base publique des médicaments | catalogue, usage | oui | licence ouverte |
| Assurance maladie, Medic'AM | ventes | oui | licence ouverte |
| FINESS | pharmacies | oui | licence ouverte |
| OpenStreetMap | sites et horaires des pharmacies | oui | ODbL : citer les contributeurs |
| AEMPS (Espagne) | ruptures en cours | oui | citer la source et la date |
| AIFA (Italie) | ruptures en cours | oui | CC BY 4.0 |
| BfArM (Allemagne) | ruptures en cours | **non** | accord écrit nécessaire |
| AFMPS (Belgique), PharmaStatut | ruptures en cours | oui | réutilisation libre sans condition (réponse écrite de l'AFMPS du 7 décembre 2026, loi belge du 4 mai 2016) ; l'AFMPS décline toute responsabilité sur l'usage |
| Ordre des pharmaciens, sites de vente en ligne | sites des pharmacies | **non** | réutilisation interdite |
| drugshortage.ch (Suisse) | ruptures en cours | **non** | lecture automatique interdite, abonnement payant |
| Copies anciennes de la page de l'ANSM (Internet Archive) | apprentissage | seulement le tableau extrait, dans `data/ansm/historique` | celle de l'ANSM |
| openFDA (États-Unis) | recherche | non utilisé | |
| Réseau Sentinelles (Inserm, Sorbonne Université) | alerte épidémie | oui : moyennes des 4 dernières semaines | publié sur data.gouv.fr sans licence explicite ; citer « réseau Sentinelles, sentiweb.fr » |
| FDA, liste rouge 66-40 (États-Unis) | journal des signaux | non affiché ; copie dans `resultats/liste_rouge.json` | domaine public (administration fédérale américaine) |
| EudraGMDP (EMA), Eurostat Comext, OMS FluNet, EDQM | recherche | non utilisés | |

Après un accord de l'Allemagne : ajouter le pays à `AUTORISES` dans `src/voisins.py` et à `tests/test_voisins.py`. Le lecteur est déjà écrit.

## Données de santé

Les listes de médicaments d'une personne sont des données de santé. En France, les héberger pour d'autres demande un hébergeur certifié HDS. Le site ne les reçoit donc jamais : elles restent dans le navigateur (`localStorage`). Un test vérifie que le script n'envoie rien. Des alertes par e-mail ou par notification obligeraient à garder « telle personne suit tel médicament » : à étudier avec un juriste avant d'en ajouter. Le flux RSS (`flux.xml`) prévient sans rien savoir de personne.
