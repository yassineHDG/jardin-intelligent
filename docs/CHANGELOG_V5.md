# Jardin Intelligent 5.0.0 — 17 novembre 2026

Base : livraison V4.0.0, compatible avec la mise à jour d’une installation V3.
L’utilisateur désigne son installation comme V3 ; la dernière archive retrouvée
est la V4 avec les six outils MCP et les accès Muse. Ces acquis sont conservés.

## 1. Laboratoire de recherche

- Grille de trois cartes sur grand écran, deux sur écran intermédiaire et une sur mobile.
- Titres, plante, extrait Markdown, scores disponibles BM25/Similarité/Rerank/RRF et source sur chaque carte.
- Rendu Markdown sécurisé avec titres, listes et tableaux ; normalisation des puces PDF explicites.
- Aucune modification du texte indexé, des identifiants de passages ou des vecteurs.
- Limite : un PDF extrait auparavant en texte brut a déjà perdu sa typographie. La V5 ne fabrique pas de tableaux ni de titres absents. Le lien source permet de consulter la mise en page originale. Les structures Markdown réellement présentes sont rendues.

## 2. Telegram : recherche et orchestration

- Cause identifiée dans le code : les messages libres, photos, vocaux et /semaine utilisaient déjà LangGraph. Aucune commande /recherche, /agent ou /orchestration n’était enregistrée. Les menus ne proposaient pas le laboratoire. Le message de repli IA invitait à consulter un laboratoire accessible uniquement sur le web.
- Ajout de /recherche : moteur commun, filtres facultatifs, cinq passages avec scores et bouton de téléchargement de la source. Aucun appel au LLM pour cette commande.
- Ajout de /agent : même graphe informatif, réponse puis trace et durées disponibles. /orchestration sans question décrit le parcours ; avec une question, même comportement que /agent.
- Menus Telegram mis à jour. Accès toujours limité au propriétaire et aux conversations privées. Revalidation des sources au téléchargement.
- Voix, photos, Darija, /rapport, /semaine, irrigation et Google restent sur leurs parcours existants. La recherche libre ne confirme jamais un arrosage.
- Le diagnostic concerne les sources livrées : aucun accès aux logs du PC ni au bot en production pendant cette préparation.

## 3. Sécurité et accès

Trois routes dédiées, reliées par menu et onglets :

1. Muse · Tailscale privé : clés clients, rôles/collections/expiration, révocation et délégation permanente. Explication du relais Serve, dernière opération Muse enregistrée et contrôle explicite de joignabilité du service MCP dans Docker (sans credential). L’activité passée ne prétend pas mesurer la connectivité en direct.
2. Comptes et rôles : création, activation/désactivation, rôles et collections.
3. Accès documentaire & Journal : permissions documentaires et journal des opérations.

Les API existantes restent accessibles. Aucun jeton n’est exposé par les listes.

## 4. Pagination 50 par 50

- Documents : GET /api/security/documents?page=1&q=...
- Journal : GET /api/security/events?page=1&q=...
- Diagnostic : GET /api/diagnostics?page=1&q=...
- Filtrage SQL avant COUNT, LIMIT 50 et OFFSET ; tri date puis identifiant pour les égalités. Les trois API exigent le rôle administrateur.
- Recherche avec temporisation de 250 ms, retour en page 1 lors d’un changement de filtre, filtre conservé lors du changement de page, réponses périmées ignorées.
- Le rafraîchissement général ne télécharge plus /api/files sur ces pages. Les vues Connaissance et Recherche gardent leur fonctionnement existant.
- L’ancienne réponse /api/security conserve ses champs ; include_events=false permet aux nouvelles vues de ne pas dupliquer le chargement du journal.

## 5. Images des zones

- Upload JPG/JPEG, PNG, WebP optionnel, remplacement et suppression à l’enregistrement.
- Carte de zone, plan visuel par zones et aperçu du jardin sur le tableau de bord.
- Plan visuel sans coordonnées ni prétention de représenter la position physique des plantes.
- Maximum 5 Mo et 20 millions de pixels ; décodage réel, réorientation, réduction à 1200 px et réencodage WebP sans métadonnées originales. Pas de SVG ni d’URL distante.
- Nouvelle table additive zone_images, dans PostgreSQL : données couvertes par pg_dump. Aucune image de zone n’entre dans le corpus Connaissance/Qdrant.
- Lecture authentifiée, écriture admin/opérateur seulement, journalisation sans image ni nom de fichier. Aucun changement de mesure, historique, débit ou durée causé par la gestion de l’image.

## Compatibilité de déploiement

- Six outils MCP conservés ; Bearer, révocation, droits et délégation conservés.
- Docker Compose, volumes et versions des services inchangés. Aucun réindexage automatique.
- Lanceur start_muse.py adapté pour conserver TAILSCALE_IP=127.0.0.1 au lieu d’écraser le relais Serve. L’option --direct est explicite.
- Nouveau update_v5.py : sauvegarde PostgreSQL/Qdrant/data/secrets/.env/code puis copie du code, sans remplacer les données ni la configuration.
