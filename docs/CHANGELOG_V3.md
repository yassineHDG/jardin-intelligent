# Jardin Studio 3.0.0

Livraison du périmètre validé, avec création/configuration des zones uniquement
dans le frontend.

| Domaine | Changement |
|---|---|
| Zones | Formulaire d’ajout, paramètres validés, édition, désactivation/réactivation, historique et contrôle des conflits |
| Telegram | Menu natif, clavier de raccourcis, choix d’une zone, voix par boutons, Markdown rendu, retours et notifications lisibles |
| Gmail | Modèle HTML/CSS, robot jardinier fourni intégré au mail, version texte, aperçu frontend et exemples |
| Gemini | Budget de temps, reprises limitées, distinction texte/photo/transcription/voix, erreurs avec référence sans données privées |
| Secours | Aucun extrait de traitement envoyé automatiquement après une panne ; demande de précisions en cas de diagnostic imprécis |
| Photos | Observation avant recherche, espèce observée prise en compte, incertitude et absence de références signalées |
| Recherche | Filtrage après reranking, filtre Qdrant avant classement, citations utilisées seulement, temps par étape |
| Interface | Markdown des passages et réponses de l’agent, messages serveur exploitables, identifiant Telegram personnel explicite |
| Technique | Flux LangGraph tolérant None, client Qdrant 1.15.1 / serveur 1.15.5, autorités TLS communes, reprises sans double envoi Gmail |
| Migration | Ajout SQL sans réinitialisation, script de sauvegarde et copie conservant données/configuration, guide Windows/Linux |

Les protections d’arrosage sont maintenues. Une modification de zone invalide ses
propositions en attente, et l’exécution revérifie ses conditions avant l’ouverture.
Les PDF, images et index existants n’exigent pas de reconstruction pour la migration.

Voir `VALIDATION.md` pour les contrôles effectués et la recette à exécuter avec vos
comptes réels. Aucun service externe n’a été contacté pour envoyer un message.
