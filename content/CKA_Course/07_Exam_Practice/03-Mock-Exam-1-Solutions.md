---
title: "Mock exam 1: solutions"
date: 2027-01-01
tags: cka, kubernetes, mock-exam, solutions
---

Solutions to [mock exam 1](02-Mock-Exam-1.md). There is often more than one right way. What counts is the final state.

In the exam you would edit most files with `vi` or `kubectl edit`. The commands here do the same edits in a form you can paste.

## Task 1: the node

`kubectl describe node cka-worker2` says that the kubelet stopped posting status. On the node, `systemctl status kubelet` shows it is stopped **and** disabled. Starting it is not enough, because it fails again. `journalctl -u kubelet` names a missing file, `/etc/kubernetes/pki/cluster-ca.crt`. `ls /etc/kubernetes/pki` shows the real name.

```bash
docker exec cka-worker2 ls /etc/kubernetes/pki
docker exec cka-worker2 sed -i 's#cluster-ca.crt#ca.crt#' /var/lib/kubelet/config.yaml
docker exec cka-worker2 systemctl enable --now kubelet
docker exec cka-worker2 systemctl restart kubelet
kubectl wait --for=condition=Ready node/cka-worker2 --timeout=90s
```

Two faults in one task are normal. Check again after each repair.

Lesson: [nodes and the kubelet](../06_Troubleshooting/02-Nodes-and-the-kubelet.md).

## Task 2: pods that do not start

The pods are `Pending` with **no events**, which points to the scheduler. Its container exits, and the log or the manifest shows a wrong path to its kubeconfig, `schedular.conf`.

```bash
docker exec cka-control-plane sh -c 'ls /etc/kubernetes/*.conf; grep -n schedular /etc/kubernetes/manifests/kube-scheduler.yaml'
docker exec cka-control-plane sed -i 's#schedular.conf#scheduler.conf#' /etc/kubernetes/manifests/kube-scheduler.yaml
kubectl -n orders wait --for=condition=Available deployment/queue --timeout=180s
```

The wrong name appears several times: in the flags, the mount and the volume. Repair all of them.

Lesson: [control plane components](../06_Troubleshooting/03-Control-Plane-Components.md).

## Task 3: the Service

`kubectl -n front get endpointslices` shows no addresses. The selector wants `tier=web`, but the pods have `tier=ui`. After repairing that, there is still no port, because `targetPort` is `http` and the container's port is named `web`.

```bash
kubectl -n front get pods --show-labels
kubectl -n front patch service web --type=json -p '[{"op":"replace","path":"/spec/selector/tier","value":"ui"},{"op":"replace","path":"/spec/ports/0/targetPort","value":"web"}]'
sleep 3
kubectl -n front get endpointslices -l kubernetes.io/service-name=web
```

Lesson: [Services and EndpointSlices](../03_Services_and_Networking/02-Services-and-EndpointSlices.md).

## Task 4: log lines

```bash
kubectl -n demo logs chatty | grep ERROR > /tmp/exam1/errors.txt
cat /tmp/exam1/errors.txt
```

## Task 5: the sidecar

Both containers need a shared volume, mounted at the folder of the log file. The sidecar is an init container with `restartPolicy: Always`.

```bash
kubectl -n demo patch deployment filelog --patch '
spec:
  template:
    spec:
      volumes:
      - name: logs
        emptyDir: {}
      initContainers:
      - name: tailer
        image: busybox:1.36
        restartPolicy: Always
        command: [sh, -c, "tail -n+1 -F /var/log/app/app.log"]
        volumeMounts:
        - {name: logs, mountPath: /var/log/app}
      containers:
      - name: app
        volumeMounts:
        - {name: logs, mountPath: /var/log/app}
'
kubectl -n demo rollout status deployment filelog --timeout=120s
sleep 35
kubectl -n demo logs deployment/filelog -c tailer --tail=2
```

With `kubectl edit` you would add the same lines by hand. `-F` keeps trying until the file exists. The pause lets the old pod finish stopping, because `kubectl logs deployment/...` might otherwise choose it.

## Task 6: RBAC

```bash
kubectl -n app-a create serviceaccount releaser
kubectl -n app-a create role releaser --verb=get,list,patch --resource=deployments
kubectl -n app-a create rolebinding releaser --role=releaser --serviceaccount=app-a:releaser
kubectl auth can-i patch deployments -n app-a --as=system:serviceaccount:app-a:releaser
```

## Task 7: etcd snapshot

The certificate paths come from `/etc/kubernetes/manifests/etcd.yaml`.

```bash
docker exec cka-control-plane sh -c 'etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /root/exam1.db 2>/dev/null
etcdutl snapshot status /root/exam1.db --write-out=table > /root/exam1-status.txt
cat /root/exam1-status.txt'
```

Lesson: [etcd backup and restore](../05_Cluster_Administration/04-etcd-Backup-and-Restore.md).

## Task 8: Helm

```bash
helm template shop /tmp/exam1/shopchart -n helm-shop --set replicaCount=2 > /tmp/exam1/shop.yaml
helm install shop /tmp/exam1/shopchart -n helm-shop --create-namespace --set replicaCount=2 --wait --timeout 3m >/dev/null
kubectl -n helm-shop get deployment
```

`helm show values` tells you that the setting is called `replicaCount`.

## Task 9: CRDs

```bash
kubectl get crds -o name | grep 'gateway.networking.k8s.io' > /tmp/exam1/crds.txt
kubectl explain httproute.spec.rules.matches > /tmp/exam1/matches.txt
cat /tmp/exam1/crds.txt
```

## Task 10: rollout

"Never fewer than 4" means `maxUnavailable: 0`, and "at most one extra" means `maxSurge: 1`.

```bash
kubectl -n app-a patch deployment site -p '{"spec":{"strategy":{"rollingUpdate":{"maxSurge":1,"maxUnavailable":0}}}}'
kubectl -n app-a set image deployment/site nginx=nginx:1.29
kubectl -n app-a rollout status deployment site --timeout=180s | tail -1
kubectl -n app-a rollout undo deployment site
kubectl -n app-a rollout status deployment site --timeout=180s | tail -1
```

## Task 11: autoscaler

```bash
kubectl -n app-b autoscale deployment api --min=2 --max=5 --cpu=60%
kubectl -n app-b patch hpa api --type=merge -p '{"spec":{"behavior":{"scaleDown":{"stabilizationWindowSeconds":60}}}}'
kubectl -n app-b get hpa api
```

Generating the object and patching or editing in the `behavior` part is faster than writing it all.

## Task 12: priority

```bash
kubectl get priorityclasses --sort-by=.value
kubectl create priorityclass high --value=49999
kubectl -n app-b patch deployment worker -p '{"spec":{"template":{"spec":{"priorityClassName":"high"}}}}'
kubectl -n app-b rollout status deployment worker --timeout=90s | tail -1
```

The classes that begin with `system-` are not user-defined. The highest of the others is 50000.

## Task 13: network policy

The two selectors are in **one** list item, because both conditions must hold.

```bash
kubectl apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: db-access, namespace: vault}
spec:
  podSelector: {matchLabels: {app: db}}
  policyTypes: [Ingress]
  ingress:
  - from:
    - namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: front}}
      podSelector: {matchLabels: {app: api}}
    ports:
    - {protocol: TCP, port: 80}
EOF
sleep 3
kubectl -n front exec api -- wget -qO- -T 3 http://db.vault | grep title
```

Lesson: [network policies](../03_Services_and_Networking/06-Network-Policies.md).

## Task 14: from Ingress to Gateway

Read the Ingress first with `kubectl -n front get ingress site -o yaml`.

```bash
kubectl apply -f - <<'EOF'
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata: {name: site-gw, namespace: front}
spec:
  gatewayClassName: traefik
  listeners:
  - {name: http, protocol: HTTP, port: 80}
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata: {name: site-route, namespace: front}
spec:
  parentRefs: [{name: site-gw}]
  hostnames: [site.example.com]
  rules:
  - matches:
    - path: {type: PathPrefix, value: /}
    backendRefs:
    - {name: shop, port: 80}
EOF
kubectl -n front wait --for=condition=Programmed gateway/site-gw --timeout=60s
kubectl -n front delete ingress site
sleep 5
curl -s -H 'Host: site.example.com' http://localhost:30080/ | grep title
```

Testing once more after the deletion matters: before it, you could have been testing the Ingress.

Lesson: [the Gateway API](../03_Services_and_Networking/05-Gateway-API.md).

## Task 15: NodePort with a named port

```bash
kubectl -n app-b patch deployment api -p '{"spec":{"template":{"spec":{"containers":[{"name":"nginx","ports":[{"name":"http","containerPort":80}]}]}}}}'
kubectl -n app-b rollout status deployment api --timeout=90s | tail -1
kubectl -n app-b expose deployment api --name=api-np --type=NodePort --port=80 --target-port=http
kubectl -n app-b patch service api-np --type=json -p '[{"op":"replace","path":"/spec/ports/0/nodePort","value":30090}]'
```

## Task 16: StorageClass

```bash
kubectl apply -f - <<'EOF'
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: fast-local
  annotations: {storageclass.kubernetes.io/is-default-class: "true"}
provisioner: rancher.io/local-path
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
EOF
kubectl annotate storageclass standard storageclass.kubernetes.io/is-default-class=false --overwrite
kubectl get storageclass
```

"The only default" means you must also remove the mark from the old one.

## Task 17: recover a volume

The volume is `Released`, because it still points at the old claim. Remove `claimRef`, then create a claim with the same class and mode.

```bash
kubectl patch pv ledger-pv --type=json -p '[{"op":"remove","path":"/spec/claimRef"}]'
kubectl apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: ledger, namespace: store}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ledger
  volumeName: ledger-pv
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: ledger-app, namespace: store}
spec:
  containers:
  - name: app
    image: nginx:1.29
    volumeMounts: [{name: data, mountPath: /data}]
  volumes:
  - {name: data, persistentVolumeClaim: {claimName: ledger}}
EOF
kubectl -n store wait --for=condition=Ready pod/ledger-app --timeout=90s
kubectl -n store exec ledger-app -- cat /data/accounts.txt
```

Lesson: [volumes and claims](../04_Storage/01-Volumes-PersistentVolumes-and-Claims.md).

## Clean up

Run this **after** marking yourself:

```sh
helm uninstall shop -n helm-shop
kubectl delete namespace app-a app-b orders front store demo vault helm-shop
kubectl delete pv ledger-pv
kubectl delete priorityclass tier-1 tier-2 high
kubectl delete storageclass fast-local
kubectl annotate storageclass standard storageclass.kubernetes.io/is-default-class=true --overwrite
docker exec cka-worker rm -rf /mnt/ledger
rm -rf /tmp/exam1
```

Or delete the cluster and create it again, which is quicker and gives you the practice.

Next: [mock exam 2](04-Mock-Exam-2.md).
