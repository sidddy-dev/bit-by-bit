---
title: "Mock exam 2: solutions"
date: 2027-01-01
tags: cka, kubernetes, mock-exam, solutions
---

Solutions to [mock exam 2](04-Mock-Exam-2.md). As before, the final state counts, not the method.

## Task 1: the API server

`kubectl` is refused, so go to the node. `crictl ps -a` shows `etcd` running and `kube-apiserver` exiting. Its log complains about `127.0.0.1:2380`. That is etcd's port for other members. Clients use 2379, as `etcd.yaml` shows under `--listen-client-urls`.

```bash
docker exec cka-control-plane grep etcd-servers /etc/kubernetes/manifests/kube-apiserver.yaml
docker exec cka-control-plane sed -i 's#https://127.0.0.1:2380#https://127.0.0.1:2379#' /etc/kubernetes/manifests/kube-apiserver.yaml
for i in $(seq 60); do kubectl get --raw /readyz >/dev/null 2>&1 && break; sleep 3; done
kubectl get nodes
```

Lesson: [control plane components](../06_Troubleshooting/03-Control-Plane-Components.md).

## Task 2: the node

The kubelet is running, but its log cannot reach `containerd.sock`. The runtime is stopped and disabled.

```bash
docker exec cka-worker systemctl is-active containerd || true
docker exec cka-worker systemctl enable --now containerd
docker exec cka-worker systemctl restart kubelet
kubectl wait --for=condition=Ready node/cka-worker --timeout=120s
```

## Task 3: DNS

The CoreDNS pods are in `CrashLoopBackOff`, and their log says `Unknown directive 'forwrd'`.

```bash
kubectl -n kube-system logs -l k8s-app=kube-dns --tail=2 || true
kubectl -n kube-system get configmap coredns -o yaml | sed 's/forwrd/forward/' | kubectl apply -f -
kubectl -n kube-system rollout restart deployment coredns
kubectl -n kube-system rollout status deployment coredns --timeout=120s
sleep 15
kubectl -n tiers exec tester -- nslookup kubernetes.default.svc.cluster.local
```

Lesson: [CoreDNS](../03_Services_and_Networking/03-CoreDNS-and-Service-Discovery.md).

## Task 4: drain with a budget

The budget needs 2 available pods and there are only 2, so eviction is refused. Add a third pod first. That changes neither the budget nor the promise.

```bash
kubectl -n busy get pdb must-run
kubectl cordon cka-worker2
kubectl -n busy scale deployment must-run --replicas=3
kubectl -n busy rollout status deployment must-run --timeout=90s | tail -1
kubectl drain cka-worker2 --ignore-daemonsets --delete-emptydir-data --timeout=180s
kubectl get nodes
kubectl -n busy get pods -o wide
```

Cordoning first makes sure that the third pod starts on another node. `--force` is not needed, because no bare pods run there. If drain had asked for it, you should first have checked whose pods would be lost.

Lesson: [upgrading a cluster and maintaining nodes](../05_Cluster_Administration/03-Upgrading-a-Cluster-and-Maintaining-Nodes.md).

## Task 5: the broken tier

There are three faults, one behind the other:

1. `CreateContainerConfigError`: the Secret's key is `pass`, not `password`. You may not change the Secret, so change the deployment.
2. Then the pods run but are `0/1`: the probe uses 8080, and nginx listens on 80.
3. Then there are endpoints, but with port 8080: the Service's `targetPort` is wrong.

```bash
kubectl -n tiers patch deployment api --type=json -p '[
{"op":"replace","path":"/spec/template/spec/containers/0/env/0/valueFrom/secretKeyRef/key","value":"pass"},
{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/port","value":80}]'
kubectl -n tiers patch service api --type=json -p '[{"op":"replace","path":"/spec/ports/0/targetPort","value":80}]'
kubectl -n tiers rollout status deployment api --timeout=120s | tail -1
sleep 2
kubectl -n tiers exec tester -- wget -qO- -T 3 http://api | grep title
```

## Task 6: a new user

```bash
REQ=$(base64 < /tmp/exam2/ravi.csr | tr -d '\n')
kubectl apply -f - <<EOF
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata: {name: ravi}
spec:
  request: $REQ
  signerName: kubernetes.io/kube-apiserver-client
  usages: [client auth]
EOF
kubectl certificate approve ravi
sleep 2
kubectl get csr ravi -o jsonpath='{.status.certificate}' | base64 -d > /tmp/exam2/ravi.crt
kubectl -n dev2 create role ravi --verb=get,list,create --resource=pods
kubectl -n dev2 create rolebinding ravi --role=ravi --user=ravi
kubectl auth can-i create pods -n dev2 --as=ravi
```

Copy the YAML from the docs page about certificate signing requests. Nobody remembers `signerName`.

Lesson: [certificates and kubeconfig](../05_Cluster_Administration/05-Certificates-and-kubeconfig.md).

## Task 7: Kustomize

```bash
mkdir -p /tmp/exam2/kust/staging
cat > /tmp/exam2/kust/staging/kustomization.yaml <<'EOF'
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: staging
resources:
- ../base
images:
- {name: nginx, newTag: "1.29"}
replicas:
- {name: store, count: 2}
EOF
kubectl create namespace staging
kubectl apply -k /tmp/exam2/kust/staging
kubectl -n staging rollout status deployment store --timeout=90s | tail -1
```

The tag needs quotes, because it must be text and not a number.

## Task 8: join command

```bash
docker exec cka-control-plane kubeadm token create --print-join-command 2>/dev/null > /tmp/exam2/join.sh
cut -c1-50 /tmp/exam2/join.sh
```

## Task 9: certificate

```bash
docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver.crt -noout -enddate > /tmp/exam2/expiry.txt
docker exec cka-control-plane kubeadm certs renew apiserver 2>&1 | tail -1
cat /tmp/exam2/expiry.txt
```

Write the date first: after the renewal the old one is gone. On a real cluster, then restart the API server by moving its manifest out and back.

## Task 10: DaemonSet

```bash
kubectl apply -f - <<'EOF'
apiVersion: apps/v1
kind: DaemonSet
metadata: {name: probe, namespace: agents}
spec:
  selector: {matchLabels: {app: probe}}
  template:
    metadata: {labels: {app: probe}}
    spec:
      tolerations:
      - {key: node-role.kubernetes.io/control-plane, operator: Exists, effect: NoSchedule}
      containers:
      - name: probe
        image: busybox:1.36
        command: [sleep, "86400"]
        resources: {requests: {cpu: 10m, memory: 16Mi}}
EOF
kubectl -n agents rollout status daemonset probe --timeout=90s | tail -1
```

## Task 11: the quota

`kubectl -n quota-lab describe replicaset` says `exceeded quota`. Four pods at 200m need 800m, and the quota is 500m. So each pod may request at most 125m. Choose 100m.

Changing the request alone is not enough. The two old pods still hold 400m, only one new pod fits next to them, and the rolling update waits forever for room that never comes. Scale to 0 first, so that the old pods give their share back:

```bash
kubectl -n quota-lab set resources deployment report --requests=cpu=100m
kubectl -n quota-lab scale deployment report --replicas=0
sleep 10
kubectl -n quota-lab scale deployment report --replicas=4
kubectl -n quota-lab rollout status deployment report --timeout=180s | tail -1
kubectl -n quota-lab get deployment report
```

This causes a short interruption. In production you would change the strategy to `maxUnavailable: 50%` instead, or ask for a temporarily larger quota.

## Task 12: configuration

```bash
kubectl -n cfg2 create configmap app --from-literal=app.properties=mode=fast
kubectl -n cfg2 create secret generic key --from-literal=token=abc
kubectl -n cfg2 apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: app}
spec:
  containers:
  - name: app
    image: nginx:1.29
    env:
    - name: TOKEN
      valueFrom: {secretKeyRef: {name: key, key: token}}
    volumeMounts: [{name: conf, mountPath: /etc/app}]
  volumes: [{name: conf, configMap: {name: app}}]
EOF
kubectl -n cfg2 wait --for=condition=Ready pod/app --timeout=60s
```

## Task 13: Ingress with HTTPS

```bash
kubectl -n web2 create secret tls portal-tls --cert=/tmp/exam2/portal.crt --key=/tmp/exam2/portal.key
kubectl -n web2 create ingress portal --class=traefik --rule='portal.example.com/*=portal:80,tls=portal-tls'
sleep 5
docker exec cka-control-plane curl -skv --resolve portal.example.com:30443:127.0.0.1 https://portal.example.com:30443/ 2>&1 | grep -E 'subject:|title'
```

`kubectl create ingress --help` has an example with `tls=`.

## Task 14: choosing a policy

- `one.yaml` allows everything to every pod.
- `three.yaml` has two items under `from`. It allows **any** pod in `np-client`, and also `app=client` pods in `np-server`. That is too much.
- `two.yaml` joins both conditions in one item. That is the right one.

```bash
kubectl apply -f /tmp/exam2/policies/two.yaml
sleep 3
kubectl -n np-client exec client -- wget -qO- -T 3 http://server.np-server | grep title
kubectl -n np-client exec stranger -- wget -qO- -T 3 http://server.np-server || echo "stranger blocked"
```

## Task 15: StatefulSet

```bash
kubectl -n state apply -f - <<'EOF'
apiVersion: v1
kind: Service
metadata: {name: cache}
spec:
  clusterIP: None
  selector: {app: cache}
  ports: [{port: 80}]
---
apiVersion: apps/v1
kind: StatefulSet
metadata: {name: cache}
spec:
  serviceName: cache
  replicas: 2
  selector: {matchLabels: {app: cache}}
  template:
    metadata: {labels: {app: cache}}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        volumeMounts: [{name: data, mountPath: /data}]
  volumeClaimTemplates:
  - metadata: {name: data}
    spec:
      storageClassName: standard
      accessModes: [ReadWriteOnce]
      resources: {requests: {storage: 50Mi}}
EOF
kubectl -n state rollout status statefulset cache --timeout=180s | tail -1
sleep 5
kubectl -n tiers exec tester -- nslookup cache-1.cache.state.svc.cluster.local > /tmp/exam2/dns.txt
cat /tmp/exam2/dns.txt
```

The second pod is `cache-1`, because counting starts at 0.

## Task 16: a volume by hand

```bash
kubectl apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolume
metadata: {name: archive-pv}
spec:
  capacity: {storage: 200Mi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: archive
  hostPath: {path: /mnt/archive}
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions: [{key: kubernetes.io/hostname, operator: In, values: [cka-worker]}]
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: archive, namespace: arch}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: archive
  resources: {requests: {storage: 200Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: reader, namespace: arch}
spec:
  containers:
  - name: reader
    image: nginx:1.29
    volumeMounts: [{name: a, mountPath: /archive}]
  volumes: [{name: a, persistentVolumeClaim: {claimName: archive}}]
EOF
kubectl -n arch wait --for=condition=Ready pod/reader --timeout=90s
kubectl -n arch exec reader -- cat /archive/report.txt
```

## Task 17: the claim

The claim names a class `standrad` that does not exist. A claim's class cannot be changed after it is set, so recreate it. The pod still uses the claim, so delete the pod too, or the claim stays in `Terminating`.

```bash
kubectl -n claims get pod user -o yaml > /tmp/exam2/user.yaml
kubectl -n claims delete pod user --grace-period=0 --force
kubectl -n claims delete pvc data
kubectl -n claims apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: data}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: standard
  resources: {requests: {storage: 50Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: user}
spec:
  containers:
  - name: app
    image: nginx:1.29
    volumeMounts: [{name: data, mountPath: /data}]
  volumes: [{name: data, persistentVolumeClaim: {claimName: data}}]
EOF
kubectl -n claims wait --for=condition=Ready pod/user --timeout=120s
```

## Clean up

After marking, delete the cluster:

```sh
kind delete cluster --name cka
rm -rf /tmp/exam2
```

Next: [the cheat sheet](06-Cheat-Sheet.md).
