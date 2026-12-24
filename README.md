# Jardin Intelligent — V5.0.0

**Option MLOps (Random Forest, MLflow, DVC, Prefect, Evidently, Feast, CI/CD et Terraform)** : [guide complet du laboratoire et de la prévision à 24 h](mlops/README.md).

**Option DevOps (Kubernetes + Prometheus + Grafana)** : [installation locale, architecture, métriques et recette](k8s/README.md). Docker Compose reste disponible.

Mise à jour V3/V4 : [procédure avec sauvegarde](docs/MISE_A_JOUR_V5.md).
[Changelog des cinq points](docs/CHANGELOG_V5.md) · [Diagnostic Telegram](docs/DIAGNOSTIC_TELEGRAM_V5.md) · [Vérifications après déploiement](docs/VERIFICATION_V5.md) · [Validation automatisée](docs/VALIDATION_V5.md).

La connexion Muse HTTPS privée via Tailscale Serve et le Bearer sont conservés. Ne pas reconstruire les index pour appliquer cette version.

---

# Jardin intelligent — Jardin Studio 4.0

Une interface **Vue 3 + Vite**, reliee a une API **FastAPI**, pour administrer votre
assistant de jardinage : connaissances, recherche RAG, agent LangGraph, MCP,
Telegram et Google. Le jardin reste entierement **simule**.

## Livraison V4

- **Muse Meta via Tailscale** : MCP administrateur privé en Docker sur votre PC,
  profil facultatif, authentification révocable, schémas des outils et guide de liaison.
- **Sécurité et accès** : comptes, rôles administrateur/opérateur/lecture seule,
  collections et permissions documentaires avant recherche/téléchargement, journal minimal.
- **Diagnostic IA** : mesures par étape, test sans RAG, réponse progressive Gemini,
  budget SDK cohérent, absence de reprise d’un timeout, contexte et raisonnement ajustables.
- **Nouvelle interface** : accueil orienté jardin, sécurité, diagnostic, confidentialité,
  galerie de 22 effets procéduraux et préférence « effets réduits ».
- **Nouveaux emails** : mise en page large sur mobile, contenu centré sur PC,
  robot intégré, indicateurs lisibles, CSS clair/sombre, désabonnement signé avec confirmation.
- **Données** : migration additive, configuration et corpus conservés, conservation des
  conversations/journaux réglable, export et suppression des conversations par identité.

**Déjà en V3 ?** Commencez par [MISE_A_JOUR_V4.md](docs/MISE_A_JOUR_V4.md).
Extrayez la livraison à part ; le script sauvegarde puis met à jour le dossier existant.
Pour Muse : [MUSE_TAILSCALE.md](docs/MUSE_TAILSCALE.md) et
[MCP_OPERATIONS.md](docs/MCP_OPERATIONS.md). Pour l’incident Gemini :
[DIAGNOSTIC_IA_V4.md](docs/DIAGNOSTIC_IA_V4.md).

Les connexions réelles à vos appareils, à Muse et au fournisseur IA demandent la
recette décrite dans [VALIDATION.md](docs/VALIDATION.md). Aucun accès à votre compte
ou tailnet n’a été créé automatiquement. Le jardin reste simulé.

## Demarrer

Prerequis : Docker Engine + Compose v2 (ou Docker Desktop) et Python 3.11+ pour
l'initialisation. Depuis le dossier `jardin-intelligent` :

```bash
python scripts/configure.py
docker compose up -d --build
```

Ouvrir **http://localhost:8088**, puis creer votre mot de passe administrateur.
Ensuite, toute la configuration courante se fait dans l'interface.

Sous Windows, vous pouvez lancer `demarrer.bat`. La premiere construction
installe les dependances CPU pour les embeddings et peut prendre plusieurs
minutes. Aucun GPU n'est necessaire. Les modeles se telechargent lors du premier
usage et sont conserves dans le volume `model_cache`.

## Ce que vous pouvez faire dans l'interface

| Espace | Fonctions effectives |
|---|---|
| Vue d'ensemble | Etat du jardin, etapes de configuration, corpus et taches |
| Sécurité et accès | Rôles, clients Muse, permissions documentaires et journal |
| Diagnostic IA | Mesures de recherche/génération et test court du fournisseur |
| Apparence | 22 textures CSS, choix persistant et effets réduits |
| Données et confidentialité | Informations, export/suppression des conversations et désabonnement du propriétaire |
| Mes zones | Créer, modifier, désactiver/réactiver et consulter l’historique ; aucune suppression de données |
| Connaissances | Import PDF/JPG/PNG/WebP, apercu, metadonnees, verification, suppression et recherche dans les fichiers |
| Stockage vectoriel | Construire un index lexical ou vectoriel, suivre les taches, consulter les collections/dimensions, snapshots, supprimer une collection inactive ou vider les index |
| Laboratoire de recherche | Question texte et image, filtres par plante/document, sources et pages, scores BM25/vectoriels/RRF/reranker, mode degrade explicite |
| Orchestration | Style, instructions, temperature, contexte, memoire et limites LangGraph ; essai du graphe avec sa trace |
| MCP & Telegram | Adresses, tokens, proprietaire, activation des connecteurs, tests de decouverte MCP et test Telegram sans envoi |
| Environnement | Gemini ou Ollama, cle API, modeles texte/voix, langue, fuseau, meteo, vitesse et observation de la simulation |

Les secrets saisis sont chiffres dans PostgreSQL avec `SETTINGS_KEY`. L'API ne
les renvoie jamais au navigateur : un indicateur signale seulement leur presence.
Les reglages sont relus par les services sous environ deux secondes. Le bot
Telegram se reconnecte automatiquement sous environ cinq secondes apres un
changement de token, de proprietaire ou d'activation.

## Ajouter des connaissances et lancer le RAG

1. Ouvrir **Connaissances**, puis importer vos PDF et photos (50 Mo par fichier).
2. Renseigner titre, source, plante, date et description. Les metadonnees sont
   creees automatiquement ; aucun fichier JSON manuel n'est necessaire.
3. Cocher **J'ai verifie cette source** apres controle. Sans verification, elle
   n'entre pas dans les reponses.
4. Dans **Stockage vectoriel**, enregistrer l'adresse Qdrant et les modeles si
   vous souhaitez les changer, puis **Construire l'index vectoriel**.
5. Dans **Laboratoire de recherche → Reglages de pertinence**, choisir
   `hybrid` (BM25 + vecteurs) ou `semantic`, puis enregistrer.
6. Tester une question dans le laboratoire, examiner les passages, puis essayer
   l'agent dans **Orchestration**.

Un premier index **lexical** peut etre construit sans telecharger les modeles,
avec **Indexer en mode leger**. Qdrant n'est utilise que pour l'index vectoriel.
Le reranker multilingue est facultatif et telecharge son modele au premier usage.

Les PDF scannes exigent un OCR externe avant indexation. Un fichier chiffre,
illisible ou scanne est signale ; une reconstruction echouee ne remplace pas
l'index publie. Les 12 fiches plantes fournies sont des **gabarits non verifies**.
La seule source initialement validee decrit les regles de la simulation logicielle.
Aucune base agronomique ni collection de maladies etiquetees n'est fournie.

Les fichiers du corpus se trouvent toujours sous `data/docs`, `data/plantes`
et `data/images`. Pour les imports par l'interface, les noms sur disque sont des
identifiants ; le nom original reste visible dans l'interface. Les anciens fichiers
avec metadonnees sont importes automatiquement au premier demarrage de l'API.

## Fonctionnement du stockage vectoriel

- PostgreSQL conserve ressources, passages, metadonnees, configuration chiffree,
  historique, journal et taches persistantes.
- Qdrant conserve les vecteurs dans `jardin_text_<generation>` et
  `jardin_images_<generation>` (si des images verifiees sont presentes).
- Les nouveaux vecteurs sont construits dans des collections separees. Le
  manifeste actif est publie en transaction SQL apres reussite complete.
- L'index actif n'est jamais vide au debut d'une reconstruction. Un echec conserve
  la generation precedente. Une generation precedente est aussi gardee en archive.
- Les embeddings des passages inchanges sont reutilises si le modele est identique.
- Une suppression ou devalidation exclut immediatement la ressource des reponses.
  Si des vecteurs existent, leur nettoyage est mis en file et visible dans les taches.
- Les actions de modification sont serialisees pendant l'indexation. Le service
  d'administration fonctionne avec **un processus et un worker** ; ne pas le
  lancer avec plusieurs workers Uvicorn.
- Les snapshots restent sur le serveur Qdrant. Utiliser egalement la sauvegarde
  externe decrite dans `docs/EXPLOITATION.md`.

## Configurer les connexions

**Gemini / Ollama** : renseigner les identifiants et modeles dans Environnement,
puis tester le fournisseur. Les noms de modeles sont modifiables et dependent de
ceux disponibles pour votre compte.

**MCP jardin** : adresse par defaut `http://mcp:8000/mcp`. Les outils mesurent,
proposent et executent les seuls ordres explicitement valides sur Telegram.
Le test de connexion decouvre les outils ; il ne declenche aucune action.

**Telegram** : creer un bot via BotFather, renseigner son token et votre identifiant
numerique dans MCP & Telegram, puis enregistrer et tester. Le bot est reserve a
ce compte et aux conversations privees.

**Google** : importer votre client OAuth puis cliquer Autoriser Google dans
l'interface. Activer Calendar et Gmail dans votre projet Google Cloud et, pour un
client Web, declarer exactement l'URL de retour affichee. Voir `docs/GOOGLE.md`.
Activer ensuite le connecteur et renseigner expediteur, destinataire et agenda.
Cette autorisation utilise votre navigateur et votre compte, jamais un compte fourni.

## Garde-fous de l'arrosage

Aucun changement de consignes de l'agent ne donne au modele le pouvoir de valider.
Une proposition precise, votre clic Telegram, les controles serveur et le plafond
absolu du simulateur restent obligatoires. Le mode observation est actif au debut.

Laisser fonctionner au moins **7 jours simules** avant d'activer les validations
sur Environnement. A vitesse x48, cela correspond a environ **3 h 30 reelles**.
La simulation n'avance pas pendant son arret. Les seuils et besoins d'eau sont des
parametres de demonstration a calibrer, pas des recommandations horticoles.

Commandes Telegram : `/start`, `/etat`, `/plantes`, `/arroser zone1`, `/reservoir 100`,
`/semaine`, `/rapport`, `/voix on`, `/voix off`. Les questions, photos et vocaux
passent par l'assistant. Un simple texte/vocal « oui » ne remplace pas le bouton
sur une proposition identifiee. Pluie, reservoir, observation, anciennete de la
mesure, expiration et double validation sont controles independamment du LLM.

## Mise a jour depuis la premiere version

1. Sauvegarder votre dossier `data`, `.env`, `secrets` et vos volumes.
2. Copier le nouveau code sans remplacer vos donnees locales.
3. Executer `python scripts/configure.py` : il ajoute seulement la cle manquante
   a un `.env` existant et conserve vos identifiants.
4. Executer `docker compose up -d --build`, puis ouvrir le frontend.
5. Creer votre compte administrateur et reconstruire l'index depuis l'interface.

Les nouvelles tables sont additives. Les reglages de l'interface deviennent
prioritaires sur les memes valeurs du `.env`. Garder **SETTINGS_KEY** avec vos
sauvegardes : elle est necessaire pour relire la configuration chiffree.
Ne pas utiliser `docker compose down -v` pour une mise a jour.

## Developpement et verification

```bash
python -m venv .venv
# Activer .venv selon votre systeme.
pip install -r requirements.txt pytest
python -m pytest tests -q
```

```bash
cd frontend
npm ci
npm test
npm run build
```

Pour developper sans Docker, lancer `uvicorn admin.api:app --port 8090` avec
`DATABASE_URL`, `DATA_DIR`, `TOKENS_DIR` et `SETTINGS_KEY` configures, puis
`npm run dev` dans `frontend`. Vite transmet `/api` a `http://127.0.0.1:8090`.
Le modele de la base hors Docker peut etre SQLite pour une demonstration ;
PostgreSQL reste necessaire pour les verrous de production.

La pile Docker complete, vos connexions externes et les modeles reels doivent
etre verifies sur votre PC. Voir `docs/VALIDATION.md` pour le perimetre exact.
