---
title: "Mock exam 1"
date: 2027-01-01
tags: cka, kubernetes, mock-exam, practice
---

17 tasks, two hours, 100 points, and 66 to pass, as in the real exam. The points follow the official domain weights.

These tasks were written for this course and are not real exam questions.

## Rules

- Start a two-hour timer.
- Open only `kubernetes.io/docs`, `kubernetes.io/blog`, `helm.sh/docs` and `gateway-api.sigs.k8s.io`.
- No notes, no search engine and no assistant.
- Stop when the time is over, then run the marking script.

The real exam gives you several clusters. Here everything is in one, so **do tasks 1 and 2 first**, because they affect the rest.

## Set up

You need [Lab A](../01_Foundations/01-Build-Your-Practice-Cluster.md) with the metrics server, and Traefik from the [Ingress lesson](../03_Services_and_Networking/04-Ingress.md). It is best to begin with a fresh cluster. Paste this without studying it, because it contains the faults:

```bash
E=/tmp/exam1; rm -rf $E; mkdir -p $E
for n in app-a app-b orders front store demo vault; do kubectl create namespace $n; done
for t in etcdctl etcdutl; do docker exec cka-control-plane sh -c "cp /run/containerd/io.containerd.runtime.v2.task/k8s.io/\$(crictl ps --name etcd -q)/rootfs/usr/local/bin/$t /usr/local/bin/"; done
helm create $E/shopchart >/dev/null
docker exec cka-worker sh -c 'mkdir -p /mnt/ledger && echo "balance=42" > /mnt/ledger/accounts.txt'
kubectl create priorityclass tier-1 --value=50000
kubectl create priorityclass tier-2 --value=40000
kubectl -n app-a create deployment site --image=nginx:1.28 --replicas=4
kubectl -n app-b create deployment api --image=nginx:1.29 --replicas=2
kubectl -n app-b set resources deployment api --requests=cpu=50m
kubectl -n app-b create deployment worker --image=nginx:1.29
kubectl -n front create deployment shop --image=nginx:1.29
kubectl -n front expose deployment shop --port=80
kubectl -n front create ingress site --class=traefik --rule='site.example.com/*=shop:80'
kubectl -n demo run chatty --image=busybox:1.36 --command -- sh -c 'i=0; while [ $i -lt 40 ]; do i=$((i+1)); echo "line $i ok"; [ $((i % 10)) -eq 0 ] && echo "ERROR code=$i"; done; sleep 86400'
kubectl -n vault run db --image=nginx:1.29 --labels=app=db
kubectl -n vault expose pod db --port=80
kubectl -n vault run api --image=busybox:1.36 --labels=app=api --command -- sleep 86400
kubectl -n front run api --image=busybox:1.36 --labels=app=api --command -- sleep 86400
kubectl -n front run other --image=busybox:1.36 --labels=app=other --command -- sleep 86400
kubectl apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: default-deny, namespace: vault}
spec:
  podSelector: {}
  policyTypes: [Ingress]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: web, namespace: front}
spec:
  replicas: 2
  selector: {matchLabels: {app: web}}
  template:
    metadata: {labels: {app: web, tier: ui}}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        ports: [{name: web, containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: web, namespace: front}
spec:
  selector: {app: web, tier: web}
  ports: [{port: 80, targetPort: http}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: filelog, namespace: demo}
spec:
  selector: {matchLabels: {app: filelog}}
  template:
    metadata: {labels: {app: filelog}}
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: [sh, -c, "mkdir -p /var/log/app; while true; do echo \"event $(date)\" >> /var/log/app/app.log; sleep 2; done"]
---
apiVersion: v1
kind: PersistentVolume
metadata: {name: ledger-pv}
spec:
  capacity: {storage: 1Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ledger
  hostPath: {path: /mnt/ledger}
  claimRef: {name: ledger-old, namespace: store, uid: 00000000-0000-0000-0000-000000000001}
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions: [{key: kubernetes.io/hostname, operator: In, values: [cka-worker]}]
EOF
for d in app-a/site app-b/api app-b/worker front/shop front/web demo/filelog; do kubectl -n ${d%/*} rollout status deployment ${d#*/} --timeout=120s >/dev/null; done
docker exec cka-control-plane sed -i 's#/etc/kubernetes/scheduler.conf#/etc/kubernetes/schedular.conf#' /etc/kubernetes/manifests/kube-scheduler.yaml
sleep 25
kubectl -n orders create deployment queue --image=nginx:1.29 --replicas=2
docker exec cka-worker2 sh -c 'sed -i "s#/etc/kubernetes/pki/ca.crt#/etc/kubernetes/pki/cluster-ca.crt#" /var/lib/kubelet/config.yaml; systemctl disable --now kubelet' 2>/dev/null
kubectl wait --for=condition=Ready=Unknown node/cka-worker2 --timeout=180s >/dev/null
echo "Ready. Start your timer."
```

"On node X" means `docker exec -it X bash`. Files named `/tmp/exam1/...` are on your own machine unless a node is named.

## Tasks

### Task 1, 8 points, troubleshooting

Node `cka-worker2` is not ready. Find the cause and repair it. The repair must survive a reboot of the node.

### Task 2, 8 points, troubleshooting

The pods of deployment `queue` in namespace `orders` do not start. Repair the cluster so that they run. Do not change the deployment.

### Task 3, 7 points, troubleshooting

In namespace `front`, Service `web` should serve the pods of deployment `web`, but does not answer. Repair it by changing only the Service.

### Task 4, 3 points, troubleshooting

Pod `chatty` in namespace `demo` logs some lines that contain `ERROR`. Write exactly those lines to `/tmp/exam1/errors.txt`.

### Task 5, 4 points, troubleshooting

Deployment `filelog` in namespace `demo` writes its log to `/var/log/app/app.log`. Add a sidecar called `tailer`, with image `busybox:1.36`, that prints this file to its own standard output for the pod's whole life. Use the native sidecar form. Do not change the existing container's command.

### Task 6, 6 points, cluster architecture

Create ServiceAccount `releaser` in namespace `app-a`. It may get, list and patch deployments, in namespace `app-a` only. Use a Role and a RoleBinding, both called `releaser`.

### Task 7, 8 points, cluster architecture

Take a snapshot of etcd and store it on `cka-control-plane` as `/root/exam1.db`. Write the snapshot's status as a table to `/root/exam1-status.txt` on the same node. `etcdctl` and `etcdutl` are installed there.

### Task 8, 6 points, cluster architecture

The folder `/tmp/exam1/shopchart` contains a Helm chart. Save its rendered manifests, without installing, to `/tmp/exam1/shop.yaml`. Then install it as release `shop` in a new namespace `helm-shop` with 2 replicas.

### Task 9, 5 points, cluster architecture

Write the names of all CRDs in the API group `gateway.networking.k8s.io` to `/tmp/exam1/crds.txt`. Write the documentation of the HTTPRoute field `spec.rules.matches` to `/tmp/exam1/matches.txt`.

### Task 10, 5 points, workloads

In namespace `app-a`, set deployment `site` to never have fewer than its 4 replicas available during an update, and at most one extra. Update it to `nginx:1.29`, wait until it is complete, then return to the previous version.

### Task 11, 5 points, workloads

Create an autoscaler `api` for deployment `api` in namespace `app-b`: from 2 to 5 replicas, at 60% average CPU use, and with a downscale stabilisation window of 60 seconds.

### Task 12, 5 points, workloads

Create a PriorityClass `high` whose value is one less than the highest existing user-defined class. Make deployment `worker` in namespace `app-b` use it.

### Task 13, 7 points, networking

Pods in namespace `vault` refuse all incoming traffic. Create a NetworkPolicy `db-access` there, so that pods labelled `app=api` in namespace `front` can reach pods labelled `app=db` on TCP port 80. Allow nothing else, and do not change the existing policy.

### Task 14, 8 points, networking

Ingress `site` in namespace `front` must be replaced. Create a Gateway `site-gw` of class `traefik`, with an HTTP listener on port 80, and an HTTPRoute `site-route` with the same host and backend as the Ingress. When it works, delete the Ingress. You can test through `http://localhost:30080`.

### Task 15, 5 points, networking

In namespace `app-b`, name port 80 of the container in deployment `api` `http`. Then create a Service `api-np` of type NodePort that uses this named port, with port 80 and node port 30090.

### Task 16, 4 points, storage

Create a StorageClass `fast-local` with provisioner `rancher.io/local-path` that creates volumes only when a pod needs them, and keeps the data after a claim is deleted. Make it the only default class.

### Task 17, 6 points, storage

The volume `ledger-pv` still holds data, but its claim was deleted. Create a claim `ledger` in namespace `store` that uses this volume, asking for 500Mi. Run a pod `ledger-app` from `nginx:1.29` with the volume at `/data`. The existing data must be readable.

## Mark yourself

Run this when the time is over:

```bash
S=0
check() { if bash -c "$3" >/dev/null 2>&1; then echo "PASS $1 ($2)"; S=$((S+$2)); else echo "FAIL $1 ($2)"; fi; }
check "1 node ready" 6 "kubectl wait --for=condition=Ready node/cka-worker2 --timeout=5s"
check "1 kubelet enabled" 2 "docker exec cka-worker2 systemctl is-enabled kubelet"
check "2 queue runs" 8 "kubectl -n orders wait --for=condition=Available deployment/queue --timeout=5s"
check "3 service answers" 7 "docker exec cka-control-plane curl -s -m 3 http://\$(kubectl -n front get svc web -o jsonpath='{.spec.clusterIP}') | grep nginx"
check "4 error lines" 3 "[ \$(grep -c ERROR /tmp/exam1/errors.txt) = 4 ] && [ \$(wc -l < /tmp/exam1/errors.txt) = 4 ]"
check "5 sidecar" 4 "[ \"\$(kubectl -n demo get deploy filelog -o jsonpath='{.spec.template.spec.initContainers[?(@.name==\"tailer\")].restartPolicy}')\" = Always ] && kubectl -n demo logs deploy/filelog -c tailer | grep event"
SA=system:serviceaccount:app-a:releaser
check "6 allowed" 3 "kubectl auth can-i patch deployments -n app-a --as=$SA"
check "6 not elsewhere" 3 "kubectl auth can-i list deployments -n app-a --as=$SA && ! kubectl auth can-i patch deployments -n app-b --as=$SA && ! kubectl auth can-i delete deployments -n app-a --as=$SA"
check "7 snapshot" 6 "docker exec cka-control-plane etcdutl snapshot status /root/exam1.db"
check "7 status file" 2 "docker exec cka-control-plane grep -i revision /root/exam1-status.txt"
check "8 rendered" 2 "grep 'kind: Deployment' /tmp/exam1/shop.yaml"
check "8 release" 4 "helm status shop -n helm-shop && [ \$(kubectl -n helm-shop get deploy -o jsonpath='{.items[0].status.readyReplicas}') = 2 ]"
check "9 crds" 3 "grep httproutes /tmp/exam1/crds.txt && ! grep traefik /tmp/exam1/crds.txt"
check "9 docs" 2 "grep -i matches /tmp/exam1/matches.txt"
check "10 strategy" 2 "[ \"\$(kubectl -n app-a get deploy site -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}/{.spec.strategy.rollingUpdate.maxUnavailable}')\" = 1/0 ]"
check "10 rolled back" 3 "[ \$(kubectl -n app-a get deploy site -o jsonpath='{.spec.template.spec.containers[0].image}') = nginx:1.28 ] && [ \$(kubectl -n app-a get rs -l app=site --no-headers | wc -l) -ge 2 ]"
check "11 autoscaler" 5 "[ \"\$(kubectl -n app-b get hpa api -o jsonpath='{.spec.minReplicas}/{.spec.maxReplicas}/{.spec.metrics[0].resource.target.averageUtilization}/{.spec.behavior.scaleDown.stabilizationWindowSeconds}')\" = 2/5/60/60 ]"
check "12 priority" 5 "[ \$(kubectl get priorityclass high -o jsonpath='{.value}') = 49999 ] && [ \$(kubectl -n app-b get deploy worker -o jsonpath='{.spec.template.spec.priorityClassName}') = high ]"
check "13 allowed" 4 "kubectl -n front exec api -- wget -qO- -T 3 http://db.vault"
check "13 others blocked" 3 "kubectl -n vault get networkpolicy default-deny db-access && ! kubectl -n front exec other -- wget -qO- -T 3 http://db.vault && ! kubectl -n vault exec api -- wget -qO- -T 3 http://db"
check "14 route" 6 "kubectl -n front get gateway site-gw && kubectl -n front get httproute site-route && curl -s -m 3 -H 'Host: site.example.com' http://localhost:30080/ | grep nginx"
check "14 ingress gone" 2 "! kubectl -n front get ingress site"
check "15 nodeport" 5 "[ \"\$(kubectl -n app-b get svc api-np -o jsonpath='{.spec.ports[0].targetPort}/{.spec.ports[0].nodePort}')\" = http/30090 ] && docker exec cka-control-plane curl -s -m 3 localhost:30090 | grep nginx"
check "16 class" 2 "[ \"\$(kubectl get sc fast-local -o jsonpath='{.reclaimPolicy}/{.volumeBindingMode}')\" = Retain/WaitForFirstConsumer ]"
check "16 only default" 2 "[ \"\$(kubectl get sc | grep '(default)' | awk '{print \$1}')\" = fast-local ]"
check "17 data" 6 "kubectl -n store exec ledger-app -- cat /data/accounts.txt | grep balance=42 && [ \$(kubectl -n store get pvc ledger -o jsonpath='{.spec.volumeName}') = ledger-pv ]"
echo "Score: $S of 100"
```

The [solutions](03-Mock-Exam-1-Solutions.md) explain each task and contain the clean-up commands.

## Reading your score

| Score | Next step |
|---|---|
| 85 or more | You are close. Take [mock exam 2](04-Mock-Exam-2.md) in a few days |
| 66 to 84 | A pass, with little margin. Repeat the lessons behind each lost task |
| Below 66 | Repeat the labs of your two weakest domains before another mock |

For each lost task, note whether you did not know it, misread it or ran out of time. Those three need different practice.
