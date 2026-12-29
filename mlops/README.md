# Jardin Intelligent — laboratoire MLOps de prévision

Objectif : **prédiction à 24 h, 6 h en perspective** (non implémentée), sur l'humidité du sol simulée sans arrosage, sous température supposée constante. C'est une aide à l'anticipation, pas une commande. Le simulateur, ses validations et ses règles de sécurité restent inchangés. Le dashboard Jardin Studio présente cette prévision quand l'option MLOps est activée.

## Couverture des exigences pédagogiques

| Exigence | Implémentation |
|---|---|
| Python, Pandas, scikit-learn | `generate.py`, `core.py` |
| Bash, venv et Poetry | `setup.sh`, `requirements.txt`, `pyproject.toml` |
| Git/GitHub | Branche de contribution, PR, scripts/configurations versionnés |
| pytest et Pandera | `tests/`, schéma et contraintes dans `core.py` |
| MLflow Tracking | paramètres, empreinte SHA256, métriques, artefacts, `train.py` |
| MLflow Model Registry | versions, alias champion/previous_champion, promotion et rollback |
| DVC | `dataset/moisture.csv.dvc`, stockage local, script de versionnement des artefacts |
| FastAPI | `api.py`, API key, Swagger et feedback |
| Docker/Compose | `Dockerfile`, `compose.mlops.yml` |
| GitHub Actions | workflow CI et publication GHCR sur main après tests |
| Evidently/statistiques | `drift.py`, rapport HTML/JSON + seuil explicite de décalage de moyenne |
| Prometheus/Grafana | métriques ML, dashboard à 6 panneaux, alertes dans `k8s/mlops/monitoring.yaml` |
| Prefect | `flow.py`, préparation → validation → entraînement → simulation de dérive |
| Kubernetes/Terraform/kind | `k8s/mlops/`, `infra/kind/main.tf` |
| Feast | parcours complémentaire point-in-time et online store SQLite |
| SQLite | journal des prédictions, version, cible observée, MAE par version |
| Clé API | `X-API-Key`, secret fourni hors Git |
| Baseline, séparation, promotion, dérive, vérités différées | sections ci-dessous |

## 1. Données, modèle et validation

Les 1 460 enregistrements de démonstration sont **synthétiques**, produits par une graine fixe à partir des zones du projet. Ils reproduisent la loi de dessèchement du simulateur avec un bruit de scénario. Ils ne représentent pas un capteur réel ni un historique réel des arrosages.

Caractéristiques disponibles au moment de prévoir : humidité initiale, température de scénario, taux de dessèchement de la zone. La cible est l'humidité simulée 24 h plus tard. L'identifiant et le seuil de zone ne sont pas des variables d'entraînement ; le seuil permet d'afficher le risque après prédiction.

1. Pandera valide les types, domaines, unicité et source ; les valeurs non finies sont refusées.
2. Découpage chronologique 60/20/20 par timestamp, avec purge de 24 h aux frontières pour éviter le chevauchement de l'horizon.
3. Random Forest Regressor, graine 42, comparé à la persistance (humidité inchangée) et à la loi physique du simulateur.
4. MAE et RMSE sur validation et test. **Le test est réservé à l'évaluation finale**, pas à la sélection ou au réglage répété.
5. L'alias champion n'est pas changé par l'entraînement. La promotion manuelle exige une MAE de validation inférieure à la persistance. La loi physique reste un second repère : elle est normalement plus exacte sur des données engendrées à partir de cette même loi. Ne pas prétendre que le ML surpasse la physique ni qu'il prédit des données réelles.

## 2. Environnement Python (Windows)

Depuis la racine du dépôt, avec Python 3.11 :

```powershell
py -3.11 -m venv .venv-ml
.\.venv-ml\Scripts\Activate.ps1
python -m pip install -r mlops/requirements.txt
python -m mlops.generate
python -m pytest mlops/tests -q
```

Sur Linux/macOS : `bash mlops/setup.sh` installe le venv, génère le dataset et le met dans le remote DVC local.

Poetry est une alternative au pip (pas les deux dans le même environnement) :

```powershell
poetry -C mlops install --no-root
$pythonML = poetry -C mlops env info --executable
& $pythonML -m mlops.generate
& $pythonML -m pytest mlops/tests -q
```

Les versions sont fixées ; Poetry génère le lock local lors de la résolution.

## 3. DVC stockage local

Le fichier `mlops/dataset/moisture.csv.dvc` contient l'empreinte du dataset reproductible, sans stocker le CSV dans Git. Le remote `local` utilise le dossier ignoré `.dvc-storage` de cette copie.

```powershell
python -m mlops.generate
dvc add mlops/dataset/moisture.csv
dvc push
dvc status
dvc pull
```

Le premier `dvc push` est indispensable dans une nouvelle copie : le remote local n'est pas partagé par GitHub. Pour une autre machine, régénérer les scénarios ou configurer un remote partagé autorisé. Après l'entraînement local avec Python (artefacts dans le dossier local) :

```powershell
dvc add mlops/artifacts/candidate.joblib mlops/artifacts/evaluation.json mlops/artifacts/reference.csv
dvc push
git add mlops/dataset/moisture.csv.dvc mlops/artifacts/*.dvc
```

Ne pas committer le journal de prédictions, les données brutes, les secrets ou le cache. Le binaire du modèle doit être versionné après un entraînement réel, pas fabriqué avant.

## 4. Docker Compose et MLflow

Créer la configuration depuis une **copie de démonstration** (ne pas réutiliser un token Telegram actif dans deux instances).

```powershell
python scripts/configure.py
# Première configuration uniquement : générer un secret et le conserver dans .env
$env:JARDIN_ML_API_KEY = [guid]::NewGuid().ToString('N')
Add-Content .env "JARDIN_ML_API_KEY=$env:JARDIN_ML_API_KEY"
docker compose -f docker-compose.yml -f compose.mlops.yml up -d --build mlflow ml-api
docker compose -f docker-compose.yml -f compose.mlops.yml --profile ml-training run --rm ml-trainer
```

Le flow Prefect génère le dataset, le valide, entraîne un candidat dans le registre et produit le rapport de dérive de démonstration. Dans MLflow (http://localhost:5000), ouvrir l'expérience `jardin-moisture-24h` et consulter la version créée. MLflow utilise un backend SQLite persistant et un stockage d'artefacts local. Les commandes suivantes sont distinctes de l'entraînement :

```powershell
# Remplacer 1 par la version candidate effectivement créée.
docker compose -f docker-compose.yml -f compose.mlops.yml --profile ml-training run --rm ml-trainer python -m mlops.train promote 1
# Après promotion d'une autre version valide, revenir à la précédente :
docker compose -f docker-compose.yml -f compose.mlops.yml --profile ml-training run --rm ml-trainer python -m mlops.train rollback
```

Lancer le reste de Jardin Intelligent avec l'option ML :

```powershell
docker compose -f docker-compose.yml -f compose.mlops.yml up -d --build
```

Jardin Studio : http://localhost:8088, tableau de bord « Prévision d'humidité à 24 h simulées ». Le backend admin transmet les mesures **courantes du jardin virtuel** au modèle, avec le taux de dessèchement configuré et la température saisie ; la clé API reste côté serveur.

Pour suivre Prefect dans son interface locale plutôt que l'exécution locale du conteneur :

```powershell
# Terminal 1 (venv actif)
prefect server start
# Terminal 2 (venv actif)
$env:PREFECT_API_URL="http://127.0.0.1:4200/api"
$env:MLFLOW_TRACKING_URI="http://localhost:5000"
python -m mlops.flow
```

UI Prefect : http://localhost:4200. Avec cette variante les artefacts arrivent dans le dossier local, permettant DVC.

## 5. FastAPI, SQLite et labels différés

Swagger : http://localhost:8092/docs. Authorize avec la clé API. Health et `/metrics` ne sont pas authentifiés : acceptables uniquement via ClusterIP interne dans un cluster local de démonstration ou localhost en Compose, jamais exposés publiquement ; les prédictions, le feedback et la qualité sont protégés.

```powershell
$headers = @{"X-API-Key"=$env:JARDIN_ML_API_KEY}
$body = @{zone_id="zone1";moisture_pct=40;temperature_c=22;dry_rate=0.4;threshold=30} | ConvertTo-Json
Invoke-RestMethod http://localhost:8092/predict -Method Post -Headers $headers -ContentType "application/json" -Body $body
Invoke-RestMethod http://localhost:8092/quality -Headers $headers
```

Le journal stocke l'identifiant de prédiction, l'heure de création réelle, les temps virtuels de l'entrée et de la cible, les features, la version du modèle et l'humidité estimée. Aucun label n'est inventé. Lorsqu'une observation à la cible est disponible, appeler `POST /predictions/{prediction_id}/feedback` avec `actual_moisture_pct`, `observed_at` et `no_irrigation_confirmed: true`. Le timestamp est sur l'axe de simulation, dans l'heure qui suit la cible à 24 h. Les doublons sont refusés ; le client doit avoir constaté qu'il n'y avait pas d'arrosage et que le scénario est pertinent. Les timestamps virtuels peuvent être en avance sur l'horloge réelle. Le système n'authentifie pas une mesure physique, le label est fourni par le client.

Démo différée avec **des observations synthétiques du jeu de test** déjà disponibles :

```powershell
python -m mlops.generate
python -m mlops.demo_feedback
```

La MAE, le nombre de prédictions étiquetées et la version apparaissent dans `/quality` et Prometheus. Une MAE absente avant réception des labels est normale.

## 6. Evidently et qualité ML

Le flow crée le rapport HTML Evidently, le JSON et les contrôles de moyenne standardisée, avec une dérive volontaire de température. En exécution locale :

```powershell
python -m mlops.generate --drift --days 60 --seed 84 --output mlops/artifacts/drift_input.csv
python -m mlops.drift mlops/artifacts/reference.csv mlops/artifacts/drift_input.csv
```

Le modèle testé localement avec les bibliothèques disponibles (scikit-learn 1.8.0, différentes du verrou de déploiement) a donné une MAE test approximative de 1,89 point, contre 7,42 pour la persistance et 0,49 pour la physique. Ce résultat est indicatif ; le pipeline enregistre ses propres résultats après installation des versions cibles.

Le seuil personnalisé est 0,5 écart-type ; ce seuil est pédagogique, pas une garantie de qualité. Pour surveiller les vraies requêtes de l'API après au moins 20 prévisions, exécuter dans le conteneur d'API :

```powershell
docker compose -f docker-compose.yml -f compose.mlops.yml exec ml-api python -m mlops.export_current mlops/artifacts/predictions.db mlops/artifacts/current.csv
docker compose -f docker-compose.yml -f compose.mlops.yml exec ml-api python -m mlops.drift mlops/artifacts/reference.csv mlops/artifacts/current.csv
```

Les rapports sont persistés dans le volume d'artefacts. Il faut comparer des populations et des scénarios comparables ; le drift n'est pas une preuve de baisse de précision.

## 7. Terraform + kind + Kubernetes

La contribution DevOps précédente utilise Minikube ; le sujet impose aussi **kind**. Utiliser soit le cluster Minikube du guide précédent, soit ce cluster kind séparé créé avec Terraform. Docker Desktop, Terraform, kubectl, kind et Helm doivent être installés.

```powershell
terraform -chdir=infra/kind init
terraform -chdir=infra/kind plan
terraform -chdir=infra/kind apply
$env:KUBECONFIG="$HOME/.kube/jardin-mlops"
kubectl config current-context
```

Vérifier le contexte dédié et une StorageClass par défaut (`kubectl get storageclass`). Construire les images et les charger dans kind :

```powershell
docker build -t jardin-python:local -f Dockerfile .
docker build -t jardin-vision:local -f Dockerfile.vision .
docker build -t jardin-frontend:local ./frontend
docker build -t jardin-mlops:local -f mlops/Dockerfile .
kind load docker-image jardin-python:local jardin-vision:local jardin-frontend:local jardin-mlops:local --name jardin-mlops
kubectl create namespace jardin
kubectl create secret generic jardin-env -n jardin --from-env-file=.env
kubectl apply -k k8s/base
kubectl apply -k k8s/mlops
kubectl set env deployment/admin -n jardin JARDIN_ML_URL=http://ml-api:8000
kubectl rollout status deployment/mlflow -n jardin --timeout=5m
kubectl apply -f k8s/mlops/trainer-job.yaml
kubectl logs -f job/ml-training -n jardin
# Après lecture de la version MLflow :
kubectl exec -n jardin deployment/ml-api -- python -m mlops.train promote 1
```

Lancer le monitoring selon [le guide Kubernetes](../k8s/README.md), puis :

```powershell
kubectl apply -f k8s/mlops/monitoring.yaml
kubectl port-forward -n jardin svc/mlflow 5000:5000
# Terminal séparé
kubectl port-forward -n jardin svc/ml-api 8092:8000
```

Grafana contient le dashboard « Jardin Intelligent | MLOps » avec débit, latence p95, labels, MAE, drift et disponibilité. Les alertes sont consultables dans Prometheus. Aucune application publique ni donnée de production n'est déployée par Terraform. Ne pas exécuter `terraform destroy` si des données du cluster doivent être conservées.

## 8. Feast (parcours complémentaire)

Créer un venv Python **distinct** pour ne pas mélanger ses dépendances avec l'environnement ML :

```powershell
py -3.11 -m venv .venv-feast
.\.venv-feast\Scripts\Activate.ps1
python -m pip install -r mlops/feature_repo/requirements.txt
python mlops/feature_repo/prepare.py
cd mlops/feature_repo
feast apply
feast materialize 2024-01-01T00:00:00 2024-12-31T00:00:00
python retrieve.py
cd ../..
```

Le feature store partage les définitions de trois features par zone, avec jointure point-in-time offline et stockage online SQLite. Il ne fournit pas la cible future. Dans ce parcours complémentaire, le serveur de prévision reçoit les features directement de Jardin Studio ; Feast n'est pas sur son chemin critique.

## 9. CI/CD et limites

Le workflow GitHub Actions valide le dataset DVC, exécute pytest, vérifie le registre MLflow, construit l'image Docker, vérifie le démarrage et le rendu Kubernetes et valide Terraform. Après fusion dans main et sur changement concerné, il publie une image dans GHCR (tag SHA), sous réserve des permissions du dépôt. Ce n'est pas un déploiement automatique sur le PC. L'alias champion ne change qu'explicitement.

Les validations de bout en bout Docker, MLflow, Prefect, Evidently, Feast et Kubernetes doivent être exécutées avec les dépendances et le cluster disponibles. Les secrets, la base SQLite, les artefacts et les états Terraform restent hors Git. SQLite, MLflow sans authentification propre et les services internes sont réservés à ce laboratoire local de confiance. En production, prévoir authentification, TLS, RBAC, sauvegardes et des bases/stockages adaptés à la concurrence.
