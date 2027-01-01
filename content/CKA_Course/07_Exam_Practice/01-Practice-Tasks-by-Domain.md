---
title: "Practice tasks by domain"
date: 2027-01-01
tags: cka, kubernetes, practice, exam
---

Short drills, grouped like the exam. Each has a target time. Do them on [Lab A](../01_Foundations/01-Build-Your-Practice-Cluster.md) with only the official docs open, and look at the solutions only after an honest try.

These tasks were written for this course. They are not real exam questions, which candidates agree to keep secret.

## Set up

```bash
kubectl create namespace drills
mkdir -p /tmp/drills
```

## The tasks

### Workloads and scheduling

1. (4 min) In `drills`, create a deployment `cache` with 2 replicas of `nginx:1.28`. Each container requests 50m CPU and 32Mi memory and is limited to 64Mi memory. Then change the image to `nginx:1.29` and wait for the rollout.
2. (3 min) Create a CronJob `report` in `drills` that prints the date every 10 minutes with `busybox:1.36`, never runs twice at the same time, and keeps one successful Job. Start one run of it now, as Job `report-now`.
3. (4 min) Run a pod `pinned` from `nginx:1.29` that may only run on nodes labelled `zone=blue`. Give `cka-worker` that label.
4. (4 min) Create a pod `slow` from `nginx:1.29` that is allowed 60 seconds to start, checked by HTTP on port 80, and is restarted if it later stops answering.
5. (3 min) Write the names of all pods in `kube-system` that have the QoS class `BestEffort`, one per line, to `/tmp/drills/besteffort.txt`.

### Services and networking

6. (3 min) Make deployment `cache` available inside the cluster as Service `cache` on port 8080. Save the addresses behind it to `/tmp/drills/endpoints.txt`.
7. (5 min) Allow only pods labelled `access=yes` in the same namespace to reach the `cache` pods on port 80.
8. (3 min) Look up the full DNS name of the `cache` Service from inside a pod, and save the output to `/tmp/drills/dns.txt`.

### Storage

9. (5 min) Create a claim `notes` of 50Mi from the default class, and a pod `writer` from `busybox:1.36` that writes `hello` to `/notes/file` and then sleeps.
10. (3 min) Protect the volume behind `notes`, so that deleting the claim keeps the data.

### Cluster architecture, installation and configuration

11. (4 min) ServiceAccount `auditor` in `drills` may read pods and their logs in every namespace, and nothing else.
12. (3 min) Print a complete command that would join a new worker, into `/tmp/drills/join.txt`.
13. (3 min) Write the day the API server's certificate expires to `/tmp/drills/expiry.txt`.
14. (3 min) Write the cluster's pod range and Service range to `/tmp/drills/ranges.txt`.
15. (3 min) Take `cka-worker2` out of service for maintenance, then bring it back.

### Troubleshooting

16. (2 min) Write the name of the node with the highest memory use to `/tmp/drills/node.txt`.
17. (3 min) Save every warning event of the whole cluster, oldest first, to `/tmp/drills/warnings.txt`.
18. (4 min) On `cka-worker`, find the container ID of its `kube-proxy` with `crictl`, and save the last five lines of its log to `/tmp/drills/proxy.log` on your machine.

## Solutions

### 1. Deployment

```bash
kubectl -n drills create deployment cache --image=nginx:1.28 --replicas=2
kubectl -n drills set resources deployment cache --requests=cpu=50m,memory=32Mi --limits=memory=64Mi
kubectl -n drills set image deployment/cache nginx=nginx:1.29
kubectl -n drills rollout status deployment cache --timeout=120s
```

### 2. CronJob

```bash
kubectl -n drills create cronjob report --image=busybox:1.36 --schedule='*/10 * * * *' -- date
kubectl -n drills patch cronjob report -p '{"spec":{"concurrencyPolicy":"Forbid","successfulJobsHistoryLimit":1}}'
kubectl -n drills create job report-now --from=cronjob/report
kubectl -n drills wait --for=condition=Complete job/report-now --timeout=60s
```

### 3. Node selection

```bash
kubectl label node cka-worker zone=blue
kubectl -n drills run pinned --image=nginx:1.29 --overrides='{"spec":{"nodeSelector":{"zone":"blue"}}}'
kubectl -n drills wait --for=condition=Ready pod/pinned --timeout=60s
kubectl -n drills get pod pinned -o wide
```

### 4. Probes

```bash
kubectl -n drills apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: slow}
spec:
  containers:
  - name: slow
    image: nginx:1.29
    startupProbe:
      httpGet: {path: /, port: 80}
      periodSeconds: 5
      failureThreshold: 12
    livenessProbe:
      httpGet: {path: /, port: 80}
EOF
kubectl -n drills wait --for=condition=Ready pod/slow --timeout=90s
```

12 checks, 5 seconds apart, make 60 seconds.

### 5. QoS class

```bash
kubectl -n kube-system get pods -o jsonpath='{range .items[?(@.status.qosClass=="BestEffort")]}{.metadata.name}{"\n"}{end}' > /tmp/drills/besteffort.txt
cat /tmp/drills/besteffort.txt
```

### 6. Service

```bash
kubectl -n drills expose deployment cache --port=8080 --target-port=80
sleep 2
kubectl -n drills get endpointslices -l kubernetes.io/service-name=cache -o jsonpath='{range .items[*].endpoints[*]}{.addresses[0]}{"\n"}{end}' > /tmp/drills/endpoints.txt
cat /tmp/drills/endpoints.txt
```

### 7. Network policy

```bash
kubectl -n drills apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: cache-access}
spec:
  podSelector: {matchLabels: {app: cache}}
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector: {matchLabels: {access: "yes"}}
    ports:
    - {protocol: TCP, port: 80}
EOF
sleep 3
kubectl -n drills run good --image=busybox:1.36 --labels=access=yes --command -- sleep 3600
kubectl -n drills run bad --image=busybox:1.36 --command -- sleep 3600
kubectl -n drills wait --for=condition=Ready pod/good pod/bad --timeout=60s
kubectl -n drills exec good -- wget -qO- -T 3 http://cache:8080 | grep title
kubectl -n drills exec bad -- wget -qO- -T 3 http://cache:8080 || echo blocked
```

`yes` needs quotes, because YAML reads a bare `yes` as true. The policy names port 80, the pod's port, although clients call 8080.

### 8. DNS

```bash
kubectl -n drills exec good -- nslookup cache.drills.svc.cluster.local > /tmp/drills/dns.txt
cat /tmp/drills/dns.txt
```

### 9. Claim

```bash
kubectl -n drills apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: notes}
spec:
  accessModes: [ReadWriteOnce]
  resources: {requests: {storage: 50Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: writer}
spec:
  containers:
  - name: c
    image: busybox:1.36
    command: [sh, -c, "echo hello > /notes/file; sleep 3600"]
    volumeMounts: [{name: data, mountPath: /notes}]
  volumes:
  - {name: data, persistentVolumeClaim: {claimName: notes}}
EOF
kubectl -n drills wait --for=condition=Ready pod/writer --timeout=90s
kubectl -n drills exec writer -- cat /notes/file
```

Do not call the volume `n` or `y`. YAML reads those, like `yes`, `no`, `on` and `off`, as true or false, and the pod is refused with "cannot unmarshal bool".

### 10. Reclaim policy

```bash
PV=$(kubectl -n drills get pvc notes -o jsonpath='{.spec.volumeName}')
kubectl patch pv "$PV" -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'
kubectl get pv "$PV"
```

### 11. RBAC

```bash
kubectl -n drills create serviceaccount auditor
kubectl create clusterrole drill-auditor --verb=get,list,watch --resource=pods,pods/log
kubectl create clusterrolebinding drill-auditor --clusterrole=drill-auditor --serviceaccount=drills:auditor
kubectl auth can-i get pods/log -n kube-system --as=system:serviceaccount:drills:auditor
kubectl auth can-i get secrets -n kube-system --as=system:serviceaccount:drills:auditor || true
```

"In every namespace" means a ClusterRoleBinding.

### 12. Join command

```bash
docker exec cka-control-plane kubeadm token create --print-join-command > /tmp/drills/join.txt 2>/dev/null
cut -c1-60 /tmp/drills/join.txt
```

### 13. Certificate expiry

```bash
docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver.crt -noout -enddate | cut -d= -f2 > /tmp/drills/expiry.txt
cat /tmp/drills/expiry.txt
```

### 14. Address ranges

```bash
kubectl -n kube-system get configmap kubeadm-config -o jsonpath='{.data.ClusterConfiguration}' | grep -E 'podSubnet|serviceSubnet' > /tmp/drills/ranges.txt
cat /tmp/drills/ranges.txt
```

### 15. Node maintenance

```bash
kubectl drain cka-worker2 --ignore-daemonsets --delete-emptydir-data --force --timeout=120s
kubectl get node cka-worker2
kubectl uncordon cka-worker2
```

`--force` is needed here because of the bare pods. They are lost, so in a real task check first whether that is allowed.

### 16. Busiest node

```bash
kubectl top nodes --sort-by=memory --no-headers | head -1 | awk '{print $1}' > /tmp/drills/node.txt
cat /tmp/drills/node.txt
```

### 17. Warning events

```bash
kubectl get events -A --field-selector type=Warning --sort-by=.metadata.creationTimestamp > /tmp/drills/warnings.txt
tail -3 /tmp/drills/warnings.txt
```

### 18. crictl

```bash
docker exec cka-worker sh -c 'crictl logs --tail 5 $(crictl ps --name kube-proxy -q) 2>&1' > /tmp/drills/proxy.log
wc -l /tmp/drills/proxy.log
```

## Clean up

```bash
PV=$(kubectl -n drills get pvc notes -o jsonpath='{.spec.volumeName}')
kubectl delete namespace drills --timeout=120s
kubectl delete pv "$PV"
kubectl delete clusterrolebinding drill-auditor
kubectl delete clusterrole drill-auditor
kubectl label node cka-worker zone-
rm -rf /tmp/drills
```

## How to use these

Do all 18 once. A few days later, repeat only those that were wrong or slow. When every one is right within its time, take [mock exam 1](02-Mock-Exam-1.md).
