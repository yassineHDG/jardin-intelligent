Validation actuelle : [V5.0.0 — 117 tests backend, 26 frontend](VALIDATION_V5.md).

Historique de validation des versions précédentes :

# Validation de Jardin Studio 4.0 — 16 novembre 2026

## Contrôles réalisés

- **95 tests backend** : 65 cas existants et 30 cas V4.
- **18 tests frontend** : 12 cas existants et 6 cas de gouvernance V4.
- Compilation de production Vue/Vite et compilation Python.
- Lecture syntaxique YAML de Compose, vérification des scripts shell et des aides
  des scripts de migration, lancement Muse et diagnostic.
- Rendu HTML/CSS local du rapport avec données fictives, inspecté aux largeurs
  390 et 720 px. Exemples HTML et MIME .eml sous `docs/exemples`.

## Nouveaux tests backend

- Justificatifs opaques non renvoyés, empreintes non exposées, expiration et révocation.
- Huit scénarios de refus RBAC, y compris configuration, sécurité, rapports et écritures.
- Liste documentaire, téléchargement, recherche et métadonnées de vue d’ensemble
  filtrés ; refus immédiat après modification d’ACL sans réindexation.
- Filtre de points Qdrant contenant seulement les assets autorisés avant la requête.
- Comptes et sessions révoqués, valeurs secrètes absentes des erreurs de validation.
- Remplacement des secrets sans relecture.
- Transport HTTP MCP : découverte sans clé refusée, outils accessibles avec la clé,
  refus des fonctions interdites et nouveaux appels refusés après révocation.
- Confirmation MCP acceptée, refusée ou non prise en charge ; pas de contournement
  par un champ approved arbitraire ; délégation permanente explicitement configurée.
- Validation des identifiants de ressource et absence d’outil shell arbitraire.
- Imports transmis à l’API interne fixe et recherche d’image avec filtres transmis.
- Délai SDK de 75 s au lieu de 30, timeout non relancé et métrique enregistrée.
- Diffusion de fragments Gemini avec client simulé.
- Document contenant une instruction d’action incapable de créer un arrosage ;
  historique délégué non réinjecté.
- Désabonnement signé nécessitant POST, signature falsifiée refusée, rapports
  automatiques pending annulés sans annuler les manuels.
- Purge et suppression des conversations ; migration de documents et sessions V3.
- Adresses publiques/loopback refusées par le script de publication Tailscale ;
  profil facultatif et services internes non publiés.

## Nouveaux tests frontend

Création locale de clé masquée et enregistrement, révocation avec CSRF, 22 choix
visuels et préférence de réduction, test fournisseur séparé du RAG, confirmation
avant suppression des conversations et absence de création de zone pour un lecteur.

## Limites de vérification

Les tests utilisent SQLite, des transports ASGI/HTTP simulés, Qdrant local avec
vecteurs déterministes et des doubles pour les modèles externes. Le protocole MCP
HTTP et ses permissions sont exercés localement ; aucune VM Meta, aucun tailnet
ni appareil utilisateur n’a été connecté ici.

Docker, PostgreSQL réel, le binding Tailscale de Docker Desktop et le script complet
de sauvegarde/migration n’ont pas été exécutés. Le script conserve les données et
sauvegarde avant la copie, mais doit être validé sur votre installation ou une copie.

Aucun appel à votre compte Gemini, aucun email Gmail, message Telegram ou événement
Google réel n’a été envoyé pendant la préparation. L’incident c22e86fe1d n’est pas
attribué avec certitude faute des journaux de votre PC. Le plafond applicatif V3 a
été identifié dans le code et corrigé ; aucune amélioration chiffrée du temps réel
n’est annoncée sans mesure sur votre matériel.

Le navigateur local ne permet pas de vérifier ici le rendu interactif PC/mobile.
Les composants et le build sont vérifiés ; le rendu frontend et la navigation
clavier complète demandent une recette sur vos appareils. Le rapport a été inspecté
avec un moteur HTML/CSS ; cela ne remplace pas Gmail/Apple Mail, notamment pour
leurs transformations de couleurs en mode sombre.

L’inventaire des dépendances et leurs accès est fourni. Aucun scan CVE exhaustif,
audit d’intrusion ou certification juridique n’a été effectué. Deux avertissements
connus des tests sont non bloquants : index payload sans effet dans Qdrant local,
et future dépréciation Authlib dans une dépendance de FastMCP.

## Recette sur votre PC

1. Suivre MISE_A_JOUR_V4.md, vérifier configuration, documents et données conservés.
2. Vérifier login propriétaire et nouveau compte lecteur ; tester les refus par API.
3. Placer un document dans une collection interdite ; vérifier recherche, citation,
   miniature et téléchargement avec un lecteur.
4. Activer Tailscale sur PC et Muse, limiter les grants, lancer start_muse.py.
5. Tester accès sans clé, bonne clé, rôle limité et révocation sur une session active.
6. Essayer une action sensible avec confirmation MCP ; si le client ne la supporte
   pas, constater le refus avant de décider d’une délégation permanente.
7. Créer/modifier une zone depuis Muse, reconstruire un index, vérifier le journal.
8. Après observation et activation, confirmer un arrosage simulé, vérifier eau,
   fermeture, notification et événement unique.
9. Comparer le test IA court au RAG, relever les références et temps ; vérifier
   réponse progressive, panne et absence de traitements bruts de secours.
10. Vérifier le nouveau mail dans Gmail/Apple Mail, mobile/PC et clair/sombre ;
    tester le désabonnement sans déclenchement au simple aperçu.
11. Tester la galerie, la réduction des effets, clavier et contrastes sur les appareils.
12. Tester sauvegarde/restauration et redémarrage avec Tailscale prêt avant le MCP.
