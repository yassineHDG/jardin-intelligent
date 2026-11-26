# Telegram — diagnostic et utilisation V5

## Cause vérifiée dans les sources

Dans app/bot.py avant V5, main() enregistrait start/aide/etat/plantes/arroser/semaine/voix/rapport/reservoir. Les commandes inconnues étaient exclues du MessageHandler par ~filters.COMMAND : taper /recherche ou /agent ne pouvait donc pas atteindre le graphe.

Le gestionnaire message() appelait pourtant déjà invoke_agent(), qui exécute graph.ainvoke() dans app/agent.py. L’orchestration existait, mais aucune commande dédiée ne permettait de l’exercer avec trace. Le laboratoire web appelait /api/search, sans équivalent de commande Telegram. Ce n’était donc pas un problème de rôle pour le propriétaire ni une absence de LangGraph. Les autres utilisateurs et les groupes restent refusés intentionnellement.

Les pannes réseau, quotas Gemini et expirations de délai constituent des causes distinctes possibles d’échec d’une réponse. Aucun log de production n’a été consulté ; on ne les attribue pas à cet incident sans preuve.

## Commandes

- `/recherche besoins en eau tomate` : passages et scores, sans génération Gemini/Ollama.
- `/recherche eau --plante=tomate` : filtre plante exact (insensible à la casse).
- `/recherche eau --document=identifiant` : filtre par identifiant du document.
- `/recherche eau --plante="pomme de terre"` : exemple de filtre contenant des espaces.
- `/agent besoins en eau tomate` : réponse par le même LangGraph puis durées et parcours.
- `/orchestration` : aide sur le graphe ; avec une question, équivalent de /agent.
- Les messages libres continuent à appeler l’agent ; photos/vocaux conservent leur parcours et la transcription existante.

Le laboratoire affiche au plus cinq passages par requête. Les extraits sont limités à 2400 caractères dans le chat ; le bouton source fournit le document complet jusqu’à 49 Mo. Telegram ne propose pas la grille web et utilise son sous-ensemble HTML existant pour les listes/tableaux. Une source supprimée, désactivée ou dévérifiée après la recherche n’est plus téléchargeable par ce bouton.

Aucun réglage secret, compte, clé ni changement d’administration n’est rendu accessible par ces commandes. Les paramètres d’orchestration restent dans le frontend/MCP authentifié.

## Après mise à jour

Envoyer /start depuis le compte TELEGRAM_OWNER_ID en privé. Si le menu Telegram n’affiche pas encore les commandes, les taper directement puis redémarrer le service app pour republier le menu. Vérifier que TELEGRAM_OWNER_ID correspond à une chaîne numérique dans la configuration effective. Le bot recharge sa configuration via son superviseur existant.

Si /recherche fonctionne et /agent échoue : consulter Diagnostic IA et les logs techniques ; le moteur documentaire fonctionne alors indépendamment du fournisseur. Si /etat est aussi indisponible : vérifier app, la connexion Telegram, le propriétaire autorisé et le réseau avant d’investiguer le LLM. Ne jamais coller de token dans les logs ou le chat.
