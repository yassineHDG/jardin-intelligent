# Jardin Intelligent — contribution DevOps & observabilité

Cette option ajoute un déploiement Kubernetes **local mono-nœud** et un monitoring Prometheus/Grafana. Elle ne remplace pas Docker Compose. Le jardin est exclusivement simulé.

## Architecture

```mermaid
flowchart LR
  U[Utilisateur] --> F[Frontend Vue / Nginx]
  F --> A[Admin FastAPI]
  A --> R[RAG]
  A --> G[Agent LangGraph]
  G --> R
  G --> L[LLM]
  T[Bot Telegram] --> G
  R --> Q[(Qdrant)]
  A --> DB[(PostgreSQL)]
  S[Simulateur] --> DB
  S --> M[MQTT Mosquitto]
  MCP[MCP Jardin et Google] --> DB
  E[Exporteur jardin] --> DB
  P[Prometheus] --> E
  P --> A
  P --> R
  P --> G
  P --> L
  P --> Q
  P --> K[Métriques Kubernetes]
  Gr[Grafana] --> P
```

- Namespace `jardin` : services applicatifs et stockage persistant. Les services sont internes (ClusterIP).
- Namespace `monitoring` : kube-prometheus-stack fournit Prometheus Operator, Prometheus, Grafana, Alertmanager et les métriques Kubernetes.
- PostgreSQL, Qdrant, corpus, modèles et jetons Google disposent de PVC. Le corpus initial est copié depuis l'image une seule fois.
- Une seule réplique pour les processus avec état (simulateur, superviseur Telegram, tâches admin). La stratégie Recreate évite deux simulateurs ou bots simultanés lors d'un redéploiement.
- Le profil facultatif Muse/Tailscale et les procédures d'ingestion dédiées à Compose ne sont pas migrés ici. L'indexation depuis Jardin Studio reste disponible.

## Installation locale (Windows PowerShell)

Prérequis : Git, Python 3.11+, Docker Desktop démarré, Minikube, kubectl et Helm. Prévoir idéalement 16 Go de RAM disponible pour le cluster et suffisamment d'espace disque pour les images vision et les modèles. Un accès Internet est nécessaire aux images, dépendances et au chart Helm.

**Utiliser une copie distincte pour le test.** Ce cluster initialise son propre PostgreSQL/Qdrant ; il ne migre pas automatiquement les données de Compose. N'utilisez pas le même token Telegram dans deux instances : laissez-le vide dans le cluster de démonstration ou arrêtez d'abord l'autre bot. Ne copiez aucun secret en Git.

Depuis la racine du dépôt (branche contenant cette contribution) :

```powershell
minikube start --driver=docker --cpus=6 --memory=12288
kubectl config current-context
python scripts/configure.py
```

Vérifier que le contexte est bien `minikube`. Pour une démonstration sans risque, laisser les tokens externes vides dans le nouveau fichier .env ; la simulation et l'interface restent utilisables. Adapter ADMIN_PUBLIC_URL et APP_PUBLIC_URL à http://localhost:8088 pour les liens locaux. Le mot de passe PostgreSQL est généré en hexadécimal ; un mot de passe contenant des caractères réservés doit être encodé pour l'URL de connexion. Ne jamais versionner .env ni secrets/.

Construire et charger les trois images locales :

```powershell
docker build -t jardin-python:local -f Dockerfile .
docker build -t jardin-vision:local -f Dockerfile.vision .
docker build -t jardin-frontend:local ./frontend
minikube image load jardin-python:local
minikube image load jardin-vision:local
minikube image load jardin-frontend:local
```

Déployer :

```powershell
kubectl create namespace jardin
kubectl create secret generic jardin-env -n jardin --from-env-file=.env
kubectl apply -k k8s/base
kubectl get pods -n jardin -w
```

Pour réappliquer une configuration existante, sans afficher les valeurs du secret dans le terminal :

```powershell
kubectl create secret generic jardin-env -n jardin --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout restart deployment -n jardin
```

Attendre que les Deployments soient prêts. Ouvrir Jardin Studio dans un nouveau terminal :

```powershell
kubectl port-forward -n jardin svc/frontend 8088:80
```

URL : http://localhost:8088. Configurer le compte administrateur depuis l'interface. Pour Gemini et Telegram réels, configurer les accès depuis cette instance. Ollama n'est pas exécuté dans Kubernetes par ces manifestes : l'adresse configurée doit être accessible depuis les Pods ; l'alias Docker Compose host.docker.internal n'est pas garanti avec Minikube.

## Prometheus et Grafana

Dans un autre terminal, installer les composants de monitoring (le chart crée les CRD ServiceMonitor et PrometheusRule).

```powershell
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
kubectl create namespace monitoring
$grafanaPassword = [guid]::NewGuid().ToString('N')
kubectl create secret generic jardin-grafana-auth -n monitoring --from-literal=admin-user=admin --from-literal=admin-password=$grafanaPassword
$chartVersion = (Get-Content k8s/monitoring/chart-version.txt -Raw).Trim()
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --version $chartVersion -n monitoring -f k8s/monitoring/helm-values.yaml --wait --timeout 15m
kubectl apply -k k8s/monitoring
kubectl get servicemonitor,prometheusrule -n jardin
```

Conserver le mot de passe Grafana dans un gestionnaire de mots de passe local ; il n'est pas commité. La version du chart est épinglée dans `k8s/monitoring/chart-version.txt` (65.8.1). Vérifier avec `helm list -n monitoring`.

Dans deux terminaux différents :

```powershell
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```

Si le nom du Service diffère selon la version du chart, vérifier avec `kubectl get svc -n monitoring`. Garder les port-forwards sur localhost.

- Grafana : http://localhost:3000, compte admin, mot de passe généré ci-dessus.
- Prometheus : http://localhost:9090, onglet Status / Targets.
- Grafana : chercher le tableau **Jardin Intelligent | Observabilité**. Le dashboard et la source Prometheus sont provisionnés automatiquement.

## Métriques réellement instrumentées

| Métrique | Source |
| --- | --- |
| `jardin_http_requests_total` | Admin, RAG, LLM, Agent : méthode, route-gabarit et statut HTTP, jamais de texte utilisateur |
| `jardin_http_request_duration_seconds_bucket` | Histogramme de durée HTTP jusqu'à la fin de réponse, y compris pour les flux |
| `jardin_tank_litres` | Valeur du réservoir virtuel enregistrée en PostgreSQL |
| `jardin_zone_moisture_percent` / `jardin_zone_threshold_percent` | Humidité et seuil par identifiant de zone |
| `jardin_zone_valve_open` | État de la vanne simulée |
| `jardin_simulator_alive` / `jardin_simulated_days` | Heartbeat et temps simulé |
| `up` | Disponibilité des cibles Prometheus |
| `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes` | CPU et RAM des conteneurs Kubernetes |
| `kube_pod_container_status_restarts_total` | Redémarrages des conteneurs |

Les alertes intégrées concernent les cibles indisponibles, le simulateur arrêté et le seuil de démonstration de 20 L. Elles sont consultables dans Prometheus. Aucun canal mail/Telegram d'Alertmanager n'est configuré. Les erreurs métier transportées dans un flux HTTP 200 ne sont pas comptées comme erreurs HTTP 5xx.

## Recette et démonstration

1. `kubectl get pods -n jardin` : vérifier les Pods et le PVC.
2. `kubectl get pvc -n jardin` : vérifier le statut Bound.
3. Prometheus : interroger `up{namespace="jardin"}`, puis `jardin_tank_litres` et `jardin_zone_moisture_percent`.
4. Naviguer dans Jardin Studio et effectuer une recherche documentaire ; les courbes de requêtes et de latence apparaissent après quelques scrapes.
5. Test uniquement sur le cluster local : `kubectl scale deployment simulateur -n jardin --replicas=0`. Après expiration du heartbeat (120 s), vérifier l'état du simulateur et l'alerte après deux minutes supplémentaires. Restaurer avec `kubectl scale deployment simulateur -n jardin --replicas=1`.
6. Décrire et lire les logs d'un Pod en échec : `kubectl describe pod -n jardin NOM`, `kubectl logs -n jardin NOM --all-containers`.

Tests applicatifs (environnement Python du projet avec les dépendances et pytest) :

```powershell
python -m pytest tests/test_prometheus_metrics.py -q
```

## Limites et sécurité

Les endpoints `/metrics` et `/metrics/` des services Python (dont l'exporteur jardin et l'API ML) et Qdrant ne sont **pas authentifiés** : acceptable uniquement pour le laboratoire local de confiance, via les Services ClusterIP internes. Ne jamais les publier via Ingress, NodePort, LoadBalancer ou proxy public ; prévoir une isolation réseau et une authentification des scrapes avant production. Les limites CPU/RAM sont configurées avec les requests dans les manifests locaux ; elles sont à ajuster selon les modèles utilisés.

Ce déploiement de démonstration mono-nœud n'est pas une architecture de production hautement disponible. Les volumes RWO sont partagés sur le même nœud ; pour du multi-nœuds prévoir du stockage RWX et traiter les rôles à état. Les services internes ne sont pas exposés publiquement mais un ClusterIP ne constitue pas une isolation réseau complète : n'utiliser que dans un cluster de confiance, prévoir NetworkPolicies, RBAC et sauvegardes avant une mise en production. Les secrets Kubernetes ne sont pas chiffrés au repos par défaut dans tous les clusters. Les données de monitoring sont éphémères avec ces valeurs Helm. Aucun TLS public n'est installé. La suppression du namespace peut supprimer les PVC et leurs données : faire une sauvegarde avant toute suppression.

Cette contribution fournit les manifestes, l'instrumentation et les tests ; vérifier la recette en conditions réelles sur Minikube avant de fusionner.
