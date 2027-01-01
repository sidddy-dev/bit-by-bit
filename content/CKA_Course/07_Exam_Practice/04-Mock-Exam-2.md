---
title: "Mock exam 2"
date: 2027-01-01
tags: cka, kubernetes, mock-exam, practice
---

18 tasks, two hours, 100 points, and 66 to pass. This one is harder than [the first](02-Mock-Exam-1.md): the cluster does not answer when you begin.

These tasks were written for this course and are not real exam questions.

## Rules

The same as before: a two-hour timer, the official docs only, and no notes. All tasks share one cluster, so **do tasks 1 to 4 first, in that order**.

## Set up

Begin with a fresh [Lab A](../01_Foundations/01-Build-Your-Practice-Cluster.md) and Traefik from the [Ingress lesson](../03_Services_and_Networking/04-Ingress.md). Paste this without studying it:

```bash
E=/tmp/exam2; rm -rf $E; mkdir -p $E/policies $E/kust/base
for n in tiers dev2 agents quota-lab cfg2 web2 np-client np-server state claims busy arch; do kubectl create namespace $n; done
openssl genrsa -out $E/ravi.key 2048 2>/dev/null
openssl req -new -key $E/ravi.key -out $E/ravi.csr -subj '/CN=ravi'
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout $E/portal.key -out $E/portal.crt -subj '/CN=portal.example.com' -addext 'subjectAltName=DNS:portal.example.com' 2>/dev/null
kubectl create deployment store --image=nginx:1.28 --dry-run=client -o yaml > $E/kust/base/deployment.yaml
printf 'apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\nresources:\n- deployment.yaml\n' > $E/kust/base/kustomization.yaml
docker exec cka-worker sh -c 'mkdir -p /mnt/archive && echo old-report > /mnt/archive/report.txt'
kubectl -n tiers create secret generic db --from-literal=pass=s3cret
kubectl cordon cka-worker2 >/dev/null
kubectl -n tiers run tester --image=busybox:1.36 --command -- sleep 86400
kubectl -n web2 create deployment portal --image=nginx:1.29
kubectl -n web2 expose deployment portal --port=80
kubectl -n np-server run server --image=nginx:1.29 --labels=app=server
kubectl -n np-server expose pod server --port=80
kubectl -n np-client run client --image=busybox:1.36 --labels=app=client --command -- sleep 86400
kubectl -n np-client run stranger --image=busybox:1.36 --labels=app=stranger --command -- sleep 86400
for p in tiers/tester np-server/server np-client/client np-client/stranger; do kubectl -n ${p%/*} wait --for=condition=Ready pod/${p#*/} --timeout=120s >/dev/null; done
kubectl uncordon cka-worker2 >/dev/null
kubectl apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: api, namespace: tiers}
spec:
  replicas: 2
  selector: {matchLabels: {app: api}}
  template:
    metadata: {labels: {app: api}}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        env:
        - name: DB_PASSWORD
          valueFrom: {secretKeyRef: {name: db, key: password}}
        readinessProbe: {httpGet: {path: /, port: 8080}, periodSeconds: 3}
---
apiVersion: v1
kind: Service
metadata: {name: api, namespace: tiers}
spec:
  selector: {app: api}
  ports: [{port: 80, targetPort: 8080}]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: default-deny, namespace: np-server}
spec:
  podSelector: {}
  policyTypes: [Ingress]
---
apiVersion: v1
kind: ResourceQuota
metadata: {name: cpu, namespace: quota-lab}
spec:
  hard: {requests.cpu: 500m}
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: report, namespace: quota-lab}
spec:
  replicas: 4
  selector: {matchLabels: {app: report}}
  template:
    metadata: {labels: {app: report}}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        resources: {requests: {cpu: 200m}}
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: data, namespace: claims}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: standrad
  resources: {requests: {storage: 50Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: user, namespace: claims}
spec:
  containers:
  - name: app
    image: nginx:1.29
    volumeMounts: [{name: data, mountPath: /data}]
  volumes: [{name: data, persistentVolumeClaim: {claimName: data}}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: must-run, namespace: busy}
spec:
  replicas: 2
  selector: {matchLabels: {app: must-run}}
  template:
    metadata: {labels: {app: must-run}}
    spec:
      topologySpreadConstraints:
      - {maxSkew: 1, topologyKey: kubernetes.io/hostname, whenUnsatisfiable: ScheduleAnyway, labelSelector: {matchLabels: {app: must-run}}}
      containers: [{name: nginx, image: "nginx:1.29"}]
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: {name: must-run, namespace: busy}
spec:
  minAvailable: 2
  selector: {matchLabels: {app: must-run}}
EOF
cat > $E/policies/one.yaml <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: allow-one, namespace: np-server}
spec:
  podSelector: {}
  policyTypes: [Ingress]
  ingress: [{}]
EOF
cat > $E/policies/two.yaml <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: allow-two, namespace: np-server}
spec:
  podSelector: {matchLabels: {app: server}}
  policyTypes: [Ingress]
  ingress:
  - from:
    - namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: np-client}}
      podSelector: {matchLabels: {app: client}}
    ports: [{protocol: TCP, port: 80}]
EOF
cat > $E/policies/three.yaml <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: allow-three, namespace: np-server}
spec:
  podSelector: {matchLabels: {app: server}}
  policyTypes: [Ingress]
  ingress:
  - from:
    - namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: np-client}}
    - podSelector: {matchLabels: {app: client}}
    ports: [{protocol: TCP, port: 80}]
EOF
kubectl -n busy rollout status deployment must-run --timeout=120s >/dev/null
kubectl -n web2 rollout status deployment portal --timeout=120s >/dev/null
kubectl -n np-client wait --for=condition=Ready pod --all --timeout=90s >/dev/null
kubectl -n kube-system get configmap coredns -o yaml | sed 's/forward \. /forwrd . /' | kubectl apply -f - 2>/dev/null
kubectl -n kube-system scale deployment coredns --replicas=0
sleep 5
kubectl -n kube-system scale deployment coredns --replicas=2
docker exec cka-worker systemctl disable --now containerd 2>/dev/null
kubectl wait --for=condition=Ready=False node/cka-worker --timeout=180s >/dev/null
docker exec cka-control-plane sed -i 's#https://127.0.0.1:2379#https://127.0.0.1:2380#' /etc/kubernetes/manifests/kube-apiserver.yaml
sleep 30
echo "Ready. Start your timer."
```

## Tasks

### Task 1, 8 points, troubleshooting

`kubectl` does not work. Repair the control plane on `cka-control-plane`.

### Task 2, 6 points, troubleshooting

Node `cka-worker` is not ready. Repair it, so that it also works after a reboot.

### Task 3, 8 points, troubleshooting

Pods cannot resolve any names. Repair cluster DNS.

### Task 4, 5 points, cluster architecture

Take `cka-worker2` out of service and leave it that way. Deployment `must-run` in namespace `busy` must always keep at least 2 available pods. Do not change or delete its disruption budget.

### Task 5, 8 points, troubleshooting

In namespace `tiers`, pod `tester` must get the nginx page from `http://api`. It does not. Repair it without changing the Secret `db` and without deleting the readiness probe.

### Task 6, 7 points, cluster architecture

A user called `ravi` needs access. His key and signing request are `/tmp/exam2/ravi.key` and `/tmp/exam2/ravi.csr`. Create and approve a CertificateSigningRequest `ravi`, and save the certificate as `/tmp/exam2/ravi.crt`. Allow him to get, list and create pods in namespace `dev2`, with a Role and a RoleBinding both called `ravi`.

### Task 7, 6 points, cluster architecture

`/tmp/exam2/kust/base` is a Kustomize base. Create an overlay in `/tmp/exam2/kust/staging` that puts everything in namespace `staging`, uses image tag `1.29` and runs 2 replicas. Do not change the base. Create the namespace and apply the overlay.

### Task 8, 3 points, cluster architecture

Write a complete command that joins a new worker node to this cluster to `/tmp/exam2/join.sh`.

### Task 9, 4 points, cluster architecture

Write the expiry date of the API server's serving certificate, as `openssl` prints it, to `/tmp/exam2/expiry.txt`. Then renew only that certificate.

### Task 10, 5 points, workloads

Create a DaemonSet `probe` in namespace `agents`, with image `busybox:1.36` running `sleep 86400`, and requests of 10m CPU and 16Mi memory. It must run on every node, including the control plane.

### Task 11, 5 points, workloads

Deployment `report` in namespace `quota-lab` should have 4 running pods. Make it so without changing the quota or the number of replicas.

### Task 12, 5 points, workloads

In namespace `cfg2`, create a ConfigMap `app` with the key `app.properties` holding the text `mode=fast`, and a Secret `key` with `token=abc`. Run a pod `app` from `nginx:1.29` with the ConfigMap mounted at `/etc/app` and the Secret's value in the variable `TOKEN`.

### Task 13, 7 points, networking

Make Service `portal` in namespace `web2` available through an Ingress `portal` with class `traefik`, for host `portal.example.com` and all paths, with HTTPS. Use the certificate `/tmp/exam2/portal.crt` and its key, in a Secret `portal-tls`.

### Task 14, 6 points, networking

The folder `/tmp/exam2/policies` contains three network policies. Apply only the one that lets pods labelled `app=client` in namespace `np-client` reach the `server` pod on port 80, and allows nothing more than necessary. Do not change the files or the existing policy.

### Task 15, 7 points, networking

In namespace `state`, create a headless Service `cache` and a StatefulSet `cache` with 2 replicas of `nginx:1.29`. Each pod gets its own 50Mi volume at `/data`, from the class `standard`. Look up the DNS name of the **second** pod from inside the cluster, and save the output to `/tmp/exam2/dns.txt`.

### Task 16, 5 points, storage

Create a PersistentVolume `archive-pv` of 200Mi, mode ReadWriteOnce, class `archive`, that keeps its data, for the folder `/mnt/archive` on node `cka-worker`. Create a claim `archive` in namespace `arch` that binds to it, and a pod `reader` from `nginx:1.29` that mounts it at `/archive`.

### Task 17, 5 points, storage

Pod `user` in namespace `claims` does not start. Repair the cause. The names of the pod and the claim must stay the same, and the claim must use the class `standard`.

### Task 18, 0 points, a breath

Read your answers again. Compare names, namespaces and file paths with the tasks. In the real exam, this is worth more than starting a last difficult task with four minutes left.

## Mark yourself

```bash
S=0
check() { if bash -c "$3" >/dev/null 2>&1; then echo "PASS $1 ($2)"; S=$((S+$2)); else echo "FAIL $1 ($2)"; fi; }
check "1 api server" 8 "kubectl get --raw /readyz"
check "2 node ready" 4 "kubectl wait --for=condition=Ready node/cka-worker --timeout=5s"
check "2 runtime enabled" 2 "docker exec cka-worker systemctl is-enabled containerd"
check "3 dns" 8 "kubectl -n tiers exec tester -- nslookup kubernetes.default.svc.cluster.local"
check "4 drained" 5 "[ \$(kubectl get node cka-worker2 -o jsonpath='{.spec.unschedulable}') = true ] && [ -z \"\$(kubectl -n busy get pods --field-selector spec.nodeName=cka-worker2 -o name)\" ] && [ \$(kubectl -n busy get deploy must-run -o jsonpath='{.status.availableReplicas}') -ge 2 ] && [ \$(kubectl -n busy get pdb must-run -o jsonpath='{.spec.minAvailable}') = 2 ]"
check "5 api answers" 8 "kubectl -n tiers exec tester -- wget -qO- -T 3 http://api | grep nginx && kubectl -n tiers get deploy api -o jsonpath='{.spec.template.spec.containers[0].readinessProbe}' | grep httpGet && [ \"\$(kubectl -n tiers get secret db -o jsonpath='{.data}')\" = '{\"pass\":\"czNjcmV0\"}' ]"
check "6 certificate" 4 "openssl x509 -in /tmp/exam2/ravi.crt -noout -subject | grep ravi"
check "6 rights" 3 "kubectl auth can-i create pods -n dev2 --as=ravi && ! kubectl auth can-i delete pods -n dev2 --as=ravi && ! kubectl auth can-i list pods -n default --as=ravi"
check "7 overlay" 6 "[ \"\$(kubectl -n staging get deploy store -o jsonpath='{.spec.template.spec.containers[0].image}/{.status.readyReplicas}')\" = nginx:1.29/2 ] && grep 'nginx:1.28' /tmp/exam2/kust/base/deployment.yaml"
check "8 join command" 3 "grep -E 'kubeadm join .*--token .*--discovery-token-ca-cert-hash' /tmp/exam2/join.sh"
check "9 expiry" 2 "grep GMT /tmp/exam2/expiry.txt"
check "9 renewed" 2 "[ \"\$(docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver.crt -noout -enddate)\" != \"\$(docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver-kubelet-client.crt -noout -enddate)\" ]"
check "10 daemonset" 5 "[ \$(kubectl -n agents get ds probe -o jsonpath='{.status.numberReady}') = 3 ] && [ \"\$(kubectl -n agents get ds probe -o jsonpath='{.spec.template.spec.containers[0].resources.requests.cpu}')\" = 10m ]"
check "11 report" 5 "[ \$(kubectl -n quota-lab get deploy report -o jsonpath='{.spec.replicas}{.status.readyReplicas}') = 44 ] && [ \$(kubectl -n quota-lab get quota cpu -o jsonpath='{.spec.hard.requests\\.cpu}') = 500m ]"
check "12 config" 5 "kubectl -n cfg2 exec app -- cat /etc/app/app.properties | grep mode=fast && [ \"\$(kubectl -n cfg2 exec app -- printenv TOKEN)\" = abc ]"
check "13 https" 7 "docker exec cka-control-plane curl -skv -m 5 --resolve portal.example.com:30443:127.0.0.1 https://portal.example.com:30443/any 2>&1 | grep 'subject: CN=portal.example.com' && kubectl -n web2 get ingress portal"
check "14 policy" 6 "kubectl -n np-server get networkpolicy default-deny allow-two && ! kubectl -n np-server get networkpolicy allow-one && ! kubectl -n np-server get networkpolicy allow-three"
check "15 statefulset" 4 "[ \$(kubectl -n state get sts cache -o jsonpath='{.status.readyReplicas}') = 2 ] && [ \"\$(kubectl -n state get svc cache -o jsonpath='{.spec.clusterIP}')\" = None ] && kubectl -n state exec cache-1 -- ls /data"
check "15 dns" 3 "grep 'cache-1.cache.state.svc.cluster.local' /tmp/exam2/dns.txt && grep Address /tmp/exam2/dns.txt"
check "16 volume" 5 "kubectl -n arch exec reader -- cat /archive/report.txt | grep old-report && [ \$(kubectl get pv archive-pv -o jsonpath='{.spec.persistentVolumeReclaimPolicy}') = Retain ]"
check "17 claim" 5 "kubectl -n claims wait --for=condition=Ready pod/user --timeout=5s && [ \$(kubectl -n claims get pvc data -o jsonpath='{.spec.storageClassName}') = standard ]"
echo "Score: $S of 100"
```

The [solutions](05-Mock-Exam-2-Solutions.md) explain each task.
