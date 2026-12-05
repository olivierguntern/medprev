# MedPrev

Site public qui montre les médicaments qui manquent en France, repère des pénuries non déclarées et calcule lesquels risquent de manquer dans les 3 mois. Statistiques seulement, sans LLM.

```
uv sync                              installe les bibliothèques
uv run python src/construire.py      refait le site dans public/ (chaque jour)
uv run pytest                        lance les tests
uv run --no-project --with playwright==1.50.0 python tests/navigateur.py     essai dans un vrai navigateur
```

`public/` ne contient que des fichiers fixes : n'importe quel hébergeur convient. La machine qui lance `construire.py` a besoin d'environ 1 Go de mémoire.

| Dossier | Contenu |
|---|---|
| `src/` | lecture des sources, modèle, détecteur, fabrication du site |
| `page/` | pages du site |
| `tests/` | tests |
| `recherche/` | essais et contrôle de fiabilité |
| `docs/RECHERCHES.md` | résultats, limites, pistes fermées |
| `docs/DONNEES.md` | droits de chaque source, données de santé |
| `data/` | données téléchargées ; `.gitignore` ne laisse passer que celles qu'on a le droit de publier |

## Mise en ligne

`.github/workflows/site.yml` refait le site trois fois par jour et le publie sur GitHub Pages. À chaque passage, il recalcule les risques avec la liste du jour (`modele7.py --prevoir`, arbres enregistrés dans `resultats/modele7.txt`). Une fois par mois, il réapprend (`--ecrire`). Les données du jour sont enregistrées dans le dépôt : c'est l'historique qui servira aux prochains apprentissages.

GitHub Pages publie la branche `gh-pages`, remplacée à chaque passage.

Certains scripts de `recherche/` demandent des données qui ne sont pas dans le dépôt.
