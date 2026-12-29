#!/usr/bin/env bash
# Isolated fresh profile for CI only. Never touches a user's existing profile.
set -euo pipefail
profile=jardin-soutenance
pids=()
cleanup(){
  status=$?
  set +e
  if (( status != 0 )); then
    echo "RECIPE FAILED (exit $status)"
    minikube -p "$profile" status
    # Kernel audit can explain denials that chmod and shell test -r cannot.
    echo "MOSQUITTO_KERNEL_AUDIT"
    sudo -n dmesg | grep -iE 'apparmor.*mosquitto|mosquitto.*apparmor|comm="mosquitto"' | tail -100
    kubectl --context "$profile" get pods -A -o wide
    kubectl --context "$profile" get pvc -A
    kubectl --context "$profile" get events -A --sort-by=.lastTimestamp
    kubectl --context "$profile" get pods -A -o json | python -c '
import json,sys
for p in json.load(sys.stdin)["items"]:
    s=p.get("status",{})
    if s.get("phase")=="Succeeded" or any(c["type"]=="Ready" and c["status"]=="True" for c in s.get("conditions",[])):
        continue
    statuses={c["name"]:c.get("restartCount",0) for k in ("initContainerStatuses","containerStatuses") for c in s.get(k,[])}
    for k in ("initContainers","containers"):
        for c in p["spec"].get(k,[]):
            print(p["metadata"]["namespace"],p["metadata"]["name"],c["name"],statuses.get(c["name"],0))
' | while read -r ns pod container restarts; do
      kubectl --context "$profile" -n "$ns" describe pod "$pod"
      kubectl --context "$profile" -n "$ns" logs "$pod" -c "$container" --tail=100
      if (( restarts > 0 )); then
        kubectl --context "$profile" -n "$ns" logs "$pod" -c "$container" --previous --tail=100
      fi
    done
  fi
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  exit "$status"
}
trap cleanup EXIT
echo "RUNNER_CAPACITY"; nproc; free -m; df -h /; docker version
# README uses 6 CPUs/12 GiB. Use the biggest safe runner allocation, report it.
cpu=$(nproc); (( cpu > 6 )) && cpu=6
mem=$(awk '/MemTotal:/{print int($2/1024)-1800}' /proc/meminfo)
(( mem > 12288 )) && mem=12288
(( mem >= 4096 )) || { echo "Insufficient memory for complete recipe: ${mem} MiB"; exit 1; }
echo "minikube start --driver=docker --cpus=$cpu --memory=$mem --kubernetes-version=v1.31.4"
minikube start -p "$profile" --driver=docker --cpus="$cpu" --memory="$mem" --kubernetes-version=v1.31.4
test "$(kubectl config current-context)" = "$profile"
python scripts/configure.py
docker build -t jardin-python:local -f Dockerfile .
docker build -t jardin-vision:local -f Dockerfile.vision .
docker build -t jardin-frontend:local ./frontend
for image in jardin-python:local jardin-vision:local jardin-frontend:local; do
  minikube -p "$profile" image load "$image"
done
kubectl create namespace jardin
kubectl create secret generic jardin-env -n jardin --from-env-file=.env
kubectl apply -k k8s/base
kubectl wait --for=condition=Available deployment --all -n jardin --timeout=600s
kubectl wait --for=condition=Ready pod --all -n jardin --timeout=120s
# Prove that the real broker accepts an MQTT connection and publish.
kubectl -n jardin exec deploy/mosquitto -- mosquitto_pub -h 127.0.0.1 -p 1883 -t jardin/ci/check -m ready
echo "MQTT_PUBLISH_OK"
kubectl get pods -n jardin -o wide
kubectl get pvc -n jardin
kubectl get pvc -n jardin -o json | python -c 'import sys,json; v=json.load(sys.stdin)["items"]; assert len(v)==5 and all(x["status"]["phase"]=="Bound" for x in v), [(x["metadata"]["name"],x["status"]["phase"]) for x in v]; print("PVC_BOUND",len(v))'
kubectl get pods -n jardin -o json | python -c '
import json
import sys

pods = json.load(sys.stdin)["items"]
expected = {"admin", "agent", "app", "db", "frontend", "garden-exporter", "llm", "mcp", "mcp-google", "mosquitto", "qdrant", "rag", "simulateur"}
labels = [p["metadata"]["labels"].get("app.kubernetes.io/name") for p in pods]
assert len(labels) == len(expected) and set(labels) == expected, labels
not_ready = [p["metadata"]["name"] for p in pods if not any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]
assert not not_ready, not_ready
print("PODS_READY", len(pods), sorted(labels))
'
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
chart=$(tr -d '[:space:]' < k8s/monitoring/chart-version.txt)
helm show chart prometheus-community/kube-prometheus-stack --version "$chart"
kubectl create namespace monitoring
grafana_password=$(python -c 'import secrets; print(secrets.token_hex(24))')
kubectl create secret generic jardin-grafana-auth -n monitoring --from-literal=admin-user=admin --from-literal=admin-password="$grafana_password"
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --version "$chart" -n monitoring -f k8s/monitoring/helm-values.yaml --wait --timeout 12m
kubectl apply -k k8s/monitoring
helm list -n monitoring
kubectl get pods -n monitoring
kubectl get servicemonitor,prometheusrule -n jardin
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 19090:9090 > /tmp/jardin-prometheus-forward.log 2>&1 & pids+=("$!")
kubectl port-forward -n monitoring svc/monitoring-grafana 13000:80 > /tmp/jardin-grafana-forward.log 2>&1 & pids+=("$!")
export GRAFANA_TEST_PASSWORD="$grafana_password"
python - <<'PY'
import base64,json,os,time,urllib.request
expected={'admin','rag','llm','agent','garden-exporter','qdrant'}
expected_rules={'JardinTargetDown','JardinSimulatorStopped','JardinTankLow'}
def get(url,headers=None):
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers or {}),timeout=5) as f:
        return json.load(f)
auth={'Authorization':'Basic '+base64.b64encode(('admin:'+os.environ['GRAFANA_TEST_PASSWORD']).encode()).decode()}
deadline=time.monotonic()+240
last=None
while time.monotonic()<deadline:
    try:
        targets=get('http://127.0.0.1:19090/api/v1/targets')['data']['activeTargets']
        jardin=[{'job':x['labels'].get('job'),'health':x['health'],'lastError':x['lastError']} for x in targets if x['labels'].get('namespace')=='jardin']
        jobs={x['job'] for x in jardin if x['health']=='up'}
        rules=get('http://127.0.0.1:19090/api/v1/rules')['data']['groups']
        alerts={r['name'] for g in rules for r in g['rules'] if r['type']=='alerting'}
        dashboard=get('http://127.0.0.1:13000/api/dashboards/uid/jardin-observability',auth)['dashboard']
        panels=dashboard['panels']
        last={'targets':jardin,'alerts':sorted(alerts & expected_rules),'dashboard_uid':dashboard['uid'],'panels':len(panels)}
        if expected<=jobs and expected_rules<=alerts and len(panels)==12:
            print('PROMETHEUS_TARGETS',json.dumps(jardin))
            print('PROMETHEUS_ALERTS', sorted(expected_rules))
            print('GRAFANA_DASHBOARD',dashboard['uid'],len(panels),[p['title'] for p in panels])
            break
    except Exception as e:
        last=str(e)
    time.sleep(5)
else:
    raise SystemExit('Monitoring readiness failed: '+str(last))
PY
echo 'MINIKUBE_RECIPE_OK'
