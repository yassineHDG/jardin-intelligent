# Jardin Intelligent V5.1.0 — sessions JWT et rôles

Le navigateur reçoit un JWT signé en HS256 dans le cookie HttpOnly et SameSite Strict. Les en-têtes CSRF restent requis pour les écritures. Le serveur vérifie la signature, l’expiration (8 heures), l’émetteur et le destinataire, puis vérifie la session et le rôle actuel dans PostgreSQL. La clé de signature est dérivée de la clé d’installation SETTINGS_KEY. Elle est distincte de la clé de chiffrement et des jetons MCP.

| Rôle | Accès |
| --- | --- |
| Administrateur | Toutes les fonctions, dont les comptes, les rôles, les clés d’accès et les identités des services |
| Utilisateur | Fonctions opérationnelles, dont zones, documents, recherche, agent, rapports, diagnostics, indexation et réglages opérationnels |

Les secrets, les adresses des services, la délégation Muse, le propriétaire Telegram et la liaison Google OAuth restent sous contrôle administrateur. Les anciens rôles Opérateur et Lecture seule gardent leurs permissions. Les clés Bearer existantes de Muse restent utilisables. Le correctif qui découple l’aperçu Telegram du flux Gemini est inclus.

## Mettre à jour depuis la V5

Extraire cette archive dans un emplacement distinct de l’installation active. Depuis le dossier extrait qui contient le dossier scripts, exécuter :

```powershell
python scripts/update_v5.py "C:\Users\elhou\Bureau\chatGPT\jardin-intelligent" --project jardin-intelligent
```

Adapter le chemin si besoin. Le script sauvegarde l’installation avant de copier le code et de reconstruire les conteneurs. Il conserve notamment la base, les sources, les clés et le fichier .env.

Les anciens cookies de session sont remplacés au prochain login. Se reconnecter avec le compte propriétaire existant, ouvrir **Comptes et rôles**, puis créer un compte **Utilisateur**. Tester ce compte dans une fenêtre privée et vérifier qu’il peut utiliser le jardin et les diagnostics. Les commandes de gestion des comptes restent réservées à l’admin. Le bouton de désactivation révoque les sessions actives du compte.

Pour un accès web via HTTPS, configurer ADMIN_SECURE_COOKIE=true dans l’installation desservie par HTTPS. Le JWT est signé. Son contenu reste lisible et ne contient ni mot de passe ni secret.
