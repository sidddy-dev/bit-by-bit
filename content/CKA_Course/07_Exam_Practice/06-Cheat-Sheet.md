---
title: "CKA cheat sheet"
date: 2027-01-01
tags: cka, kubernetes, cheat-sheet, kubectl
---

One page to review in the last days. You may not bring it to the exam, so use it to find gaps: cover the right column and say it aloud.

## Generate YAML

```sh
kubectl run web --image=nginx --port=80 --labels=app=web --dry-run=client -o yaml
kubectl run tmp --rm -it --restart=Never --image=busybox:1.36 -- sh
kubectl create deployment web --image=nginx --replicas=3 --dry-run=client -o yaml
kubectl expose deployment web --port=80 --target-port=8080 --type=NodePort
kubectl create service nodeport web --tcp=80:8080 --node-port=30080
kubectl create job one --image=busybox -- date
kubectl create job now --from=cronjob/nightly
kubectl create cronjob nightly --image=busybox --schedule='0 2 * * *' -- date
kubectl create configmap app --from-literal=K=V --from-file=app.conf
kubectl create secret generic db --from-literal=password=X
kubectl create secret tls web-tls --cert=tls.crt --key=tls.key
kubectl create ingress web --class=NAME --rule='host.example.com/*=web:80,tls=web-tls'
kubectl create role r --verb=get,list --resource=pods,deployments.apps
kubectl create rolebinding rb --role=r --serviceaccount=NS:SA
kubectl create clusterrolebinding crb --clusterrole=view --user=asha
kubectl create quota q --hard=pods=5,requests.cpu=1
kubectl create priorityclass high --value=1000
kubectl create poddisruptionbudget p --selector=app=web --min-available=1
kubectl autoscale deployment web --min=2 --max=5 --cpu=60%
kubectl create token SA
```

## Change and inspect

```sh
kubectl set image deployment/web nginx=nginx:1.29
kubectl set resources deployment web --requests=cpu=100m,memory=64Mi --limits=memory=128Mi
kubectl rollout status|history|undo|restart|pause|resume deployment web
kubectl scale deployment web --replicas=5
kubectl label node N disk=ssd
kubectl label node N disk-
kubectl taint node N key=value:NoSchedule
kubectl taint node N key=value:NoSchedule-
kubectl replace --force -f pod.yaml
kubectl explain pod.spec.affinity --recursive
kubectl auth can-i create pods -n NS --as=system:serviceaccount:NS:SA
kubectl get pods -A --sort-by=.metadata.creationTimestamp
kubectl get events -A --sort-by=.metadata.creationTimestamp
kubectl top pods -A --sort-by=cpu
kubectl logs POD -c C                # the crashed run, while it waits to restart
kubectl logs POD -c C --previous     # the crashed run, once it is running again
kubectl debug -it POD --image=busybox:1.36 --target=C -- sh
```

## Cluster work

```sh
kubeadm init --pod-network-cidr=CIDR --control-plane-endpoint=LB:6443 --upload-certs
kubeadm token create --print-join-command
kubeadm init phase upload-certs --upload-certs
kubeadm certs check-expiration
kubeadm certs renew all
kubeadm upgrade plan
kubeadm upgrade apply v1.37.x      # first control plane node only
kubeadm upgrade node               # every other node
kubectl drain N --ignore-daemonsets --delete-emptydir-data
kubectl uncordon N
```

Upgrade order for each node: repository, `kubeadm` package, `kubeadm upgrade`, drain, `kubelet` and `kubectl` packages, `daemon-reload`, restart the kubelet, uncordon.

```sh
etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt \
  --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key \
  snapshot save /path/snap.db
etcdutl snapshot status /path/snap.db --write-out=table
etcdutl snapshot restore /path/snap.db --data-dir /var/lib/etcd-new
```

After a restore, change the `hostPath` of `etcd-data` in `/etc/kubernetes/manifests/etcd.yaml`.

## On a node

```sh
systemctl status kubelet
systemctl enable --now kubelet
journalctl -u kubelet --no-pager | tail -30
systemctl cat kubelet
crictl ps -a
crictl logs ID
openssl x509 -in FILE -noout -subject -dates -ext subjectAltName
```

## Paths

| What | Where |
|---|---|
| Static pods | `/etc/kubernetes/manifests` |
| Certificates | `/etc/kubernetes/pki`, `/etc/kubernetes/pki/etcd` |
| Admin kubeconfig | `/etc/kubernetes/admin.conf` |
| kubelet settings | `/var/lib/kubelet/config.yaml` |
| kubelet's kubeconfig | `/etc/kubernetes/kubelet.conf` |
| Network plugin | `/etc/cni/net.d`, `/opt/cni/bin` |
| Logs | `/var/log/pods`, `/var/log/containers` |
| Kernel settings | `/etc/sysctl.d` |

## Ports

| Port | What |
|---|---|
| 6443 | API server |
| 2379, 2380 | etcd clients, etcd members |
| 10250 | kubelet |
| 10257, 10259 | Controller manager, scheduler |
| 30000 to 32767 | NodePort |

## Symptom to cause

| Symptom | First thought |
|---|---|
| `Pending`, with an event | Resources, taint, selector or claim |
| `Pending`, no event | Scheduler |
| `CrashLoopBackOff` | `kubectl logs`, then `--previous` |
| `CreateContainerConfigError` | Missing ConfigMap, Secret or key |
| `ImagePullBackOff` | Name, tag or registry login |
| `Running`, `0/1` | Readiness probe |
| Exit code 137 | Memory limit |
| Too few pods, none failing | Quota; describe the ReplicaSet |
| Deployment without a ReplicaSet | Controller manager |
| Service without endpoints | Selector, or pods not ready |
| Endpoints exist, but refused | `targetPort` |
| Timeout | Network policy, firewall or route |
| Address works, name does not | CoreDNS |
| Node `NotReady` | kubelet, then containerd, then network plugin |
| `kubectl` refused | API server; use `crictl` |
| Claim `Pending`, waiting for first consumer | Normal; create the pod |
| Volume `Released` | Remove `claimRef` |

## YAML you cannot generate

Know which docs page has each of these, and practise finding it in under 30 seconds:

- PersistentVolume and PersistentVolumeClaim
- StorageClass, with the default annotation `storageclass.kubernetes.io/is-default-class`
- NetworkPolicy
- DaemonSet and StatefulSet
- Gateway and HTTPRoute
- Node affinity and topology spread constraints
- Sidecar: an init container with `restartPolicy: Always`
- HPA `behavior.scaleDown.stabilizationWindowSeconds`
- CertificateSigningRequest

## Small rules that decide marks

- One dash or two under `from` in a NetworkPolicy: **and** or **or**.
- An egress deny also blocks DNS.
- A toleration does not attract.
- `Role` with `RoleBinding` for one namespace; `ClusterRoleBinding` for all.
- Deployments are in the API group `apps`.
- `volume.secret.secretName`, but `volume.configMap.name`.
- Environment variables do not update; mounted files do, except with `subPath`.
- HPA percentages are of the **request**.
- `requiredDuring...` blocks, `preferredDuring...` only suggests.
- `enable` a service as well as starting it.

Next: [exam day](07-Exam-Day.md).
