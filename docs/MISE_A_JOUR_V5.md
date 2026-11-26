# Mise à jour V3 ou V4 vers V5.0.0

Votre installation active reste :
`C:\Users\elhou\Bureau\chatGPT\jardin-intelligent`
Projet Compose : `jardin-intelligent`.

L’archive est basée sur la dernière V4 disponible pour conserver la connexion Muse déjà validée. La procédure accepte également V3 ; les migrations V4 et la nouvelle table d’images V5 sont additives.

## Avant de commencer

- Noter les compteurs de Connaissance : 78 documents vérifiés attendus sur votre installation, nombre de passages, collection Qdrant active. Ne pas lancer de reconstruction ni vider les index.
- Vérifier zones/historique, Google, Telegram, accès Muse actif et la délégation souhaitée.
- Vérifier `.env` : `TAILSCALE_IP=127.0.0.1` avec Serve, et garder toutes les autres valeurs. Conserver surtout SETTINGS_KEY, DB_PASSWORD, INTERNAL_TOKEN et les fichiers secrets Google.
- Attendre la fin des arrosages simulés et tâches d’indexation/envoi avant l’arrêt de maintenance.
- Docker Desktop et Tailscale doivent être démarrés. Prévoir plusieurs Go libres pour les sauvegardes et images Docker.

## Extraire dans un dossier de préparation

Extraire le nouveau ZIP dans un dossier temporaire distinct, par exemple :
`C:\Users\elhou\Bureau\chatGPT\preparation-v5\jardin-intelligent`

Ce dossier sert à préparer la mise à jour et protéger l’ancienne installation. Ce n’est pas une deuxième installation à démarrer. Ne pas écraser manuellement les fichiers de données.

## Appliquer avec sauvegarde

PowerShell, depuis le dossier de préparation :

```powershell
cd "C:\Users\elhou\Bureau\chatGPT\preparation-v5\jardin-intelligent"
python scripts/update_v5.py "C:\Users\elhou\Bureau\chatGPT\jardin-intelligent" --project jardin-intelligent
```

Le script utilise seulement la bibliothèque standard Python et le CLI Docker. Il arrête les services actuellement actifs sauf PostgreSQL ; sauvegarde la base avec pg_dump, les données, secrets, .env, code et le stockage Qdrant arrêté ; copie ensuite le code et reconstruit les services, profil muse compris.

Le dossier de sauvegarde est `backups/avant-v5-AAAAMMJJ-HHMMSS` dans l’installation active. Il contient des secrets : le garder privé. Aucune donnée ni aucun .env du ZIP ne remplace ceux du PC. Les images de zones futures seront dans PostgreSQL et incluses dans ses sauvegardes. Le projet Compose et les noms de volumes restent les mêmes.

Au redémarrage, seule une nouvelle table zone_images est créée pour V5. Une vraie V3 reçoit également les migrations additives de rôles V4. Aucune commande d’ingestion ni tâche de réindexation n’est lancée par cette procédure. Le démarrage admin synchronise toujours le disque comme avant : ne modifier aucun PDF ni fichier de métadonnées pendant la maintenance.

## Vérifier

```powershell
cd "C:\Users\elhou\Bureau\chatGPT\jardin-intelligent"
docker compose -p jardin-intelligent --profile muse ps
tailscale serve status
```

Serve doit encore relayer HTTPS privé vers `http://127.0.0.1:8091`.
Muse garde `https://retro-ing.tail418bd7.ts.net/mcp` et son credential stocké.
Ne pas activer Funnel, ne pas supprimer le Bearer, ne pas changer les ACL Tailscale pour cette mise à jour.
Ouvrir http://localhost:8088, recharger la page pour prendre les nouveaux assets, puis appliquer `VERIFICATION_V5.md`.

Démarrage habituel conservé :

```powershell
docker compose -p jardin-intelligent --profile muse up -d
```

Le lanceur start_muse.py V5 conserve maintenant le réglage local 127.0.0.1 ; il ne crée ni ne remplace la configuration Serve existante. N’utiliser --direct que si l’on veut explicitement revenir à un accès HTTP sur l’IP Tailscale.

## En cas d’échec

Avant la copie du code : le script tente de redémarrer les services précédemment actifs ; la configuration et le code sont encore ceux de départ.
Après le début de copie : le script signale l’emplacement de sauvegarde et n’improvise pas un redémarrage d’un mélange de versions.

Retour arrière de code, si seules les modifications V5 sont en cause et sans corruption des données :

1. Arrêter frontend, admin, app, mcp-admin, simulateur, mcp, mcp-google depuis le dossier actif.
2. Recopier le contenu de `code-avant-v5` de la sauvegarde dans le dossier actif. Retirer le nouveau module `common/zone_images.py` et `scripts/update_v5.py` s’ils n’existaient pas avant ; les anciens fichiers de code sont restaurés. Ne pas toucher data, secrets, .env ou volumes.
3. Reconstruire avec `docker compose -p jardin-intelligent --profile muse up -d --build` pour une installation ayant déjà Muse. Pour une vraie V3 sans ce service, ne pas activer le profil muse.
4. La table zone_images supplémentaire peut rester en base : l’ancien code l’ignore. Ne pas la supprimer pour un simple retour arrière.

Si un retour complet des données est nécessaire, arrêter tous les services sauf db, restaurer le dump dans une base vide du même projet avec pg_restore, puis restaurer data, secrets, .env et le stockage Qdrant arrêtés depuis la MÊME sauvegarde. Cette opération remplace les données produites depuis la sauvegarde : ne pas mélanger une base d’une date et des vecteurs d’une autre. Vérifier la cible et demander un accompagnement avant une restauration destructive. Ne jamais exécuter `docker compose down -v`.
