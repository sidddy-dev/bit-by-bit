---
title: "CoreDNS and service discovery"
date: 2027-01-01
tags: cka, kubernetes, coredns, dns, networking
---

Your application connects to `http://orders`. That is not a real internet name, yet it works, because every cluster runs its own DNS server. It is called **CoreDNS**, and when it fails, everything seems to fail at once.

Exam domain: Services and Networking, 20%. Competency: understand and use CoreDNS.

## The names

| Object | Name | Answer |
|---|---|---|
| Service | `web.shop.svc.cluster.local` | Its ClusterIP |
| Headless Service | `db.shop.svc.cluster.local` | The addresses of its ready pods |
| StatefulSet pod | `db-0.db.shop.svc.cluster.local` | That pod's address |
| Pod by address | `10-244-1-5.shop.pod.cluster.local` | `10.244.1.5` |

The parts are: name, namespace, kind, cluster domain. Pods that belong to a Deployment do not get useful names of their own.

## Why the short name works

The kubelet writes `/etc/resolv.conf` into each pod:

```text
search shop.svc.cluster.local svc.cluster.local cluster.local
nameserver 10.96.0.10
options ndots:5
```

- `nameserver` is the ClusterIP of the DNS Service. It is still called `kube-dns` for historical reasons.
- `search` is a list of endings to try, so `web` becomes `web.shop.svc.cluster.local`.
- `ndots:5` means that a name with fewer than five dots is tried with those endings first.

So from the same namespace use `web`; from another use `web.shop`. The full name works everywhere.

The cost of `ndots:5` is that `api.example.com` causes several failed lookups first. A final dot, `api.example.com.`, avoids them.

## Hands-on lab

```bash
kubectl create namespace shop
kubectl create namespace other
kubectl -n shop create deployment web --image=nginx:1.29
kubectl -n shop expose deployment web --port=80
kubectl -n other run client --image=busybox:1.36 --command -- sleep 3600
kubectl -n other wait --for=condition=Ready pod/client --timeout=90s
kubectl -n other exec client -- cat /etc/resolv.conf
kubectl -n other exec client -- nslookup web.shop.svc.cluster.local
kubectl -n other exec client -- nslookup web || true
kubectl -n other exec client -- wget -qO- -T 3 http://web.shop | grep title
```

`web` alone fails, because the client is in another namespace. That is one of the most common "DNS problems", and nothing is broken.

Small images behave differently with search lists. If a result from `busybox` looks odd, test the full name before blaming the cluster.

## How CoreDNS runs

```bash
kubectl -n kube-system get deployment,service,configmap -l k8s-app=kube-dns
kubectl -n kube-system get configmap coredns -o jsonpath='{.data.Corefile}'
kubectl -n kube-system get endpointslices -l k8s-app=kube-dns
```

It is an ordinary Deployment, a Service and a ConfigMap. The ConfigMap holds the **Corefile**:

| Line | Does |
|---|---|
| `kubernetes cluster.local ...` | Answers for Services and pods |
| `forward . /etc/resolv.conf` | Sends every other name to the node's DNS servers |
| `cache 30` | Keeps answers for up to 30 seconds |
| `errors` | Logs failures |
| `loop` | Stops the server if it would forward to itself |
| `reload` | Picks up changes to the Corefile without a restart |

## Changing the Corefile

Always keep a copy first. This adds a second domain that answers like the cluster's own, a neat small task:

```bash
kubectl -n kube-system get configmap coredns -o yaml > /tmp/coredns-backup.yaml
kubectl -n kube-system get configmap coredns -o yaml | sed 's/kubernetes cluster.local/kubernetes cluster.local lab.internal/' | kubectl apply -f -
kubectl -n kube-system rollout restart deployment coredns
kubectl -n kube-system rollout status deployment coredns --timeout=90s
kubectl -n other exec client -- nslookup web.shop.svc.lab.internal
```

To send one company domain to its own server, you would add a block instead:

```text
corp.example:53 {
    errors
    cache 30
    forward . 10.0.0.53
}
```

Put the original back:

```bash
kubectl replace --force -f /tmp/coredns-backup.yaml
kubectl -n kube-system rollout restart deployment coredns
kubectl -n kube-system rollout status deployment coredns --timeout=90s
```

## Break it

```bash
kubectl -n kube-system scale deployment coredns --replicas=0
sleep 8
kubectl -n other exec client -- nslookup web.shop.svc.cluster.local || true
IP=$(kubectl -n shop get service web -o jsonpath='{.spec.clusterIP}')
kubectl -n other exec client -- wget -qO- -T 3 "http://$IP" | grep title
kubectl -n kube-system scale deployment coredns --replicas=2
kubectl -n kube-system rollout status deployment coredns --timeout=90s
```

By name it fails and by address it works. That one comparison separates a DNS fault from a Service fault.

## Pod DNS settings

| `dnsPolicy` | Meaning |
|---|---|
| `ClusterFirst` | Use CoreDNS; the default |
| `Default` | Use the node's DNS settings. Despite the name, it is not the default |
| `ClusterFirstWithHostNet` | Use CoreDNS even with `hostNetwork: true` |
| `None` | Use only what you write in `dnsConfig` |

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| All names fail | CoreDNS pods down, or the `kube-dns` Service has no endpoints |
| Cluster names work, outside names fail | The `forward` target is wrong or unreachable |
| CoreDNS is `Pending` | No network plugin yet, or no node will take it |
| CoreDNS is in `CrashLoopBackOff` | A Corefile typing error, or a forwarding loop; read its logs |
| One namespace cannot resolve | An egress network policy that forgot port 53 |

## Clean up

```bash
kubectl delete namespace shop other --timeout=120s
rm -f /tmp/coredns-backup.yaml
```

## Check yourself

1. How does a pod in namespace `a` reach Service `api` in namespace `b`?
2. Names fail but addresses work. What do you check?
3. Where is CoreDNS configured?

Answers: `api.b` or `api.b.svc.cluster.local`; CoreDNS pods, the `kube-dns` Service and its endpoints, and any egress policy; the `coredns` ConfigMap in `kube-system`.

Next: [Ingress](04-Ingress.md).

## Further reading

- [DNS for Services and pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Debugging DNS resolution](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [Customising the DNS service](https://kubernetes.io/docs/tasks/administer-cluster/dns-custom-nameservers/)
