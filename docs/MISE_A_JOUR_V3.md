# Passer de votre V2 à Jardin Studio 3.0

La V3 conserve les données en place et ajoute deux colonnes à la table des zones.
Les réglages enregistrés dans l’interface, SETTINGS_KEY, identifiants Google et
Telegram, PDF, images, historique et index ne sont pas remplacés. Qdrant reste en
**v1.15.5** ; son client Python est aligné en **1.15.1**. Aucune migration du format
Qdrant ni reconstruction obligatoire de l’index n’est imposée.

## Méthode recommandée sous Windows

1. Gardez votre dossier actuel à sa place. Ne décompressez pas le ZIP par-dessus.
2. Décompressez la V3 dans un autre dossier, par exemple `C:\Jardin_V3_Livraison`.
3. Démarrez Docker Desktop et attendez que le moteur soit prêt.
4. Dans PowerShell, lancez depuis la livraison :

```powershell
cd C:\Jardin_V3_Livraison\jardin-intelligent
python scripts\update_v3.py "C:\CHEMIN\VERS\VOTRE\jardin-intelligent"
```

Remplacez le dernier chemin par **votre dossier V2**, contenant votre `.env`,
`data`, `secrets` et `docker-compose.yml`. Le programme refuse le même dossier.
Il arrête brièvement les services, sauvegarde PostgreSQL, Qdrant, données,
configuration, OAuth et code V2 dans `backups/avant-v3-…`, puis copie le nouveau code
et reconstruit les services **dans le dossier d’origine**. Il ne supprime aucun
volume. La sauvegarde contient des secrets : conservez-la dans un emplacement privé.
La durée dépend du volume des données et du téléchargement des images Docker.

Sous Linux, la même commande fonctionne avec des chemins Linux. Python 3.11 ou
plus récent est requis. Le script nécessite une installation Compose V2 déjà
démarrée avec ses services `db` et `qdrant`.

## Méthode manuelle

Après une sauvegarde cohérente de PostgreSQL, Qdrant, `.env`, `data` et `secrets`,
copiez le code V3 dans votre dossier existant en excluant ces chemins :

- `.env`, `data/`, `secrets/`, `backups/` ;
- `.venv/`, `frontend/node_modules/`, `frontend/dist/`.

Copiez aussi `static/robot-jardinier.png`, les nouveaux fichiers `common`, la page
Vue `Zones.vue`, les scripts et les Dockerfiles. Ne remplacez pas seulement le
fichier du bot. Puis, depuis le dossier existant :

```powershell
python scripts/configure.py
docker compose up -d --build
```

Ne lancez pas `docker compose down -v` pour mettre à jour. Gardez le même dossier
et le même nom de projet Compose pour réutiliser les volumes.

## Première ouverture

1. Ouvrez `http://localhost:8088` et actualisez avec `Ctrl+F5`. Version : **3.0**.
2. Connectez-vous avec le même mot de passe. Vérifiez documents, index et jours simulés.
3. Ouvrez **Mes zones**. Les quatre zones existantes sont actives. Ajoutez une zone
   de test ; après la première mesure du simulateur, elle apparaît dans Telegram.
4. Envoyez `/start` au bot : clavier de raccourcis + bouton Menu des commandes.
5. Dans **MCP & Telegram**, ouvrez **Aperçu du rapport**. `/rapport` utilise le même
   modèle HTML, avec image intégrée et version texte alternative.
6. Dans **Environnement**, vérifiez votre modèle Gemini et votre clé existants.
   La V3 conserve ces valeurs. Un modèle absent ou une panne du fournisseur ne
   peuvent pas être réparés par une reprise automatique ; la nouvelle référence
   d’erreur aide à les distinguer.

## Paramètres ajoutés

- Délai total d’un appel IA : **75 s** par défaut, incluant les reprises.
- Reprises temporaires : **2** au maximum ; erreurs de clé et modèle non réessayées.
- Score minimal après reranking : **0** par défaut, réglable dans Recherche.
  Ce score est propre au reranker et n’est pas une probabilité. Calibrez-le sur vos
  questions connues ; une valeur trop haute peut éliminer un passage utile.
- Des certificats racines publics supplémentaires peuvent être placés dans
  `certs/*.crt`, puis intégrés par reconstruction. La vérification HTTPS reste active.

## Retour à la V2

La migration SQL est additive : la V2 ignore les colonnes `enabled` et `revision`.
Avant un retour au code V2, **réactivez toutes les zones** : l’ancien simulateur ne
connaît pas la désactivation V3. Arrêtez les services, restaurez le code V2 de la
sauvegarde sans écraser les données courantes et reconstruisez. Pour revenir à
l’état exact d’avant mise à jour, restaurez également les données et le dump dans
une installation isolée, puis validez-la avant de remplacer votre installation.

## Vérifications restant sur votre PC

La préparation vérifie les règles avec SQLite et Qdrant local. Le moteur Docker,
les verrous PostgreSQL et les comptes réels n’ont pas été exécutés ici. Vérifiez
l’email dans Gmail, le rendu Telegram sur votre téléphone, l’analyse photo avec
Gemini, puis après au moins 7 jours simulés et activation explicite, un arrosage
accepté, la consommation et l’événement Google Agenda. Voir `VALIDATION.md`.
