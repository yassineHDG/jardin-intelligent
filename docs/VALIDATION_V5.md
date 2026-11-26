# Validation V5.0.0 — 17 novembre 2026

## Résultats exécutés

| Vérification | Résultat |
| --- | --- |
| Backend, suite existante et nouveaux scénarios | 117 tests réussis |
| Frontend, suite existante et nouveaux scénarios | 26 tests réussis, 5 fichiers |
| Build frontend de production | Réussi, 1581 modules transformés |
| Compilation Python des modules modifiés et scripts | Réussie |

Commandes reproductibles après installation des dépendances de développement :

```bash
python -m pytest -q
cd frontend
npm ci
npm test -- --maxWorkers=1
npm run build
```

Les dépendances backend restent celles de requirements.txt ; pytest est une dépendance de développement à installer séparément. La suite préparatoire a été exécutée sous Python 3.12 ; les Dockerfiles conservent Python 3.11 comme avant. Le build frontend utilise Vite 6.4.6. Les dépendances applicatives existantes n’ont pas été mises à niveau pour cette version.

## Couverture des nouveaux scénarios

- Markdown : titres, puces PDF explicites, listes, tableaux, rejet du HTML actif et des URL exécutables ; cartes, scores et source.
- Telegram : laboratoire sans appel LLM, filtres plante/document, scores et bouton source ; refus des autres utilisateurs et groupes ; trace via l’agent existant sans déclencher d’arrosage ; source désactivée refusée au téléchargement.
- Sécurité : trois pages, fonctions conservées, contrôle explicite du service MCP sans transmettre de secret. Ce contrôle interne ne prétend pas tester la connexion Tailscale de Muse.
- Pagination : corpus de 107 éléments, pages de 50/50/7, total filtré, pages distinctes, requêtes SQL bornées, recherche littérale, contrôles de rôle ; conservation des filtres et absence de chargement /api/files sur les vues paginées.
- Images : JPG/PNG/WebP, lecture, remplacement/suppression, formats trompeurs ou trop volumineux refusés, permissions, absence d’effet sur mesures/historique et corpus.
- Migration : création additive de la table d’images en conservant 78 documents vérifiés de fixture, passages, manifeste d’index et credential Muse ; copie de mise à jour excluant .env/data/secrets ; lanceur préservant Serve.
- Les tests préexistants couvrant les six outils MCP, révocation, ACL RAG, simulation, Google/rapports et présentation restent dans la suite et passent.

## Limites

Il s’agit d’une validation locale automatisée : SQLite, Qdrant local et services externes simulés. Les 78 documents de test sont des fixtures, pas une copie de votre corpus réel. Aucun accès au PC, aucun déploiement ni test du bot ou de Muse réel n’a été fait pendant cette préparation. La procédure et la checklist permettent de vérifier les services réels après installation.

Deux avertissements non bloquants subsistent : index de payload sans effet dans Qdrant local, et dépréciation Authlib remontée par FastMCP. Les tests ne chargent pas les gros modèles d’embeddings réels.

La mise en forme perdue lors d’une ancienne extraction PDF n’est pas reconstruite. Le texte et les vecteurs existants sont conservés ; aucun réindexage n’est requis pour le rendu Markdown.
