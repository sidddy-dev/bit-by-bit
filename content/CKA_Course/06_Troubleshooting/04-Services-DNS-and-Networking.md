---
title: "Troubleshooting Services, DNS and networking"
date: 2027-01-01
tags: cka, kubernetes, troubleshooting, services, dns, networking
---

"The website is down." The pods are green and the nodes are ready. Something between the user and the pod is broken, and there are only a few places it can be.

Exam domain: Troubleshooting, 30%. Competency: troubleshoot services and networking.

## Walk the path, from the inside out

```mermaid
flowchart LR
    U["User"] --> G["Gateway or Ingress"]
    G --> D["Name"]
    D --> S["Service"]
    S --> E["Endpoints"]
    E --> P["Pod"]
```

Start at the pod and move outward. The first test that fails is next to the fault.

| Step | Test | If it fails |
|---|---|---|
| 1. The application | `kubectl exec POD -- wget -qO- localhost:PORT` | The application, or its port |
| 2. The pod's address | From another pod: `wget -T 3 http://POD_IP:PORT` | Network policy, network plugin, or it listens only on `127.0.0.1` |
| 3. Endpoints | `kubectl get endpointslices -l kubernetes.io/service-name=SVC` | Selector, readiness or `targetPort` |
| 4. The Service's address | `wget -T 3 http://CLUSTER_IP:PORT` | kube-proxy, or the wrong `port` |
| 5. The name | `nslookup SVC.NS.svc.cluster.local` | CoreDNS |
| 6. From outside | `curl http://NODE_IP:NODEPORT` | Service type, firewall, Ingress or Gateway |

Always set a short timeout. The difference between two failures is itself a clue:

| Result | Usually means |
|---|---|
| Connection refused, at once | You reached something, but nothing listens there, or the Service has no endpoints |
| Timeout | Packets are dropped: a network policy, a firewall or a broken route |
| Could not resolve host | DNS |
| HTTP 404 | You reached a web server; the path or host rule is wrong |
| HTTP 502 or 503 | The proxy is fine, the backend is not |

## A temporary client

```sh
kubectl run tmp --rm -it --restart=Never --image=busybox:1.36 -- sh
```

Run it in the **same namespace as the real client**, because names and policies depend on the namespace. If policies choose by label, give it the client's labels too, with `--labels`.

## Lab: one application, four faults

```bash
kubectl create namespace shopnet
kubectl -n shopnet apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: web}
spec:
  replicas: 2
  selector: {matchLabels: {app: web}}
  template:
    metadata: {labels: {app: web}}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        readinessProbe: {httpGet: {path: /ready, port: 80}, periodSeconds: 3}
---
apiVersion: v1
kind: Service
metadata: {name: web}
spec:
  selector: {app: website}
  ports: [{port: 80, targetPort: 8080}]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: web}
spec:
  podSelector: {matchLabels: {app: web}}
  policyTypes: [Ingress]
  ingress:
  - from: [{podSelector: {matchLabels: {role: frontend}}}]
    ports: [{port: 80}]
---
apiVersion: v1
kind: Pod
metadata: {name: client, labels: {role: front}}
spec:
  containers: [{name: c, image: "busybox:1.36", command: [sleep, "3600"]}]
EOF
kubectl -n shopnet wait --for=condition=Ready pod/client --timeout=90s
sleep 10
kubectl -n shopnet exec client -- wget -qO- -T 3 http://web || true
```

It must work from `client`. You may change the Service, the Deployment and the labels, but **not** the network policy. Stop here and try it.

### Investigation

```bash
kubectl -n shopnet get pods --show-labels
kubectl -n shopnet get endpointslices -l kubernetes.io/service-name=web
kubectl -n shopnet get service web -o jsonpath='{.spec.selector} {.spec.ports[0].targetPort}{"\n"}'
kubectl -n shopnet describe pod -l app=web | grep -E 'Readiness probe failed' | tail -1
kubectl -n shopnet describe networkpolicy web | sed -n '/Spec:/,$p'
```

| Fault | Clue |
|---|---|
| Selector `app=website` | Does not match the pods' `app=web`; no endpoints |
| Readiness probe on `/ready` | Pods are `0/1`, with a 404 in the event |
| `targetPort: 8080` | nginx listens on 80 |
| Client's label is `role=front` | The policy allows `role=frontend` |

### Repair

```bash
kubectl -n shopnet patch service web --type=json -p '[{"op":"replace","path":"/spec/selector","value":{"app":"web"}},{"op":"replace","path":"/spec/ports/0/targetPort","value":80}]'
kubectl -n shopnet patch deployment web --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/"}]'
kubectl -n shopnet rollout status deployment web --timeout=90s
kubectl -n shopnet label pod client role=frontend --overwrite
sleep 3
kubectl -n shopnet exec client -- wget -qO- -T 3 http://web | grep title
kubectl delete namespace shopnet --timeout=120s
```

Real faults often come in groups. After each repair, test again, and let the **new** error message lead you.

## kube-proxy

If a Service fails from one node and works from others:

```sh
kubectl -n kube-system get pods -l k8s-app=kube-proxy -o wide
kubectl -n kube-system logs KUBE_PROXY_POD
iptables-save | grep SERVICE_NAME
```

The last command runs on the node and applies to the `iptables` mode; for `nftables` use `nft list ruleset`. Repair the settings in the `kube-proxy` ConfigMap, then run `kubectl -n kube-system rollout restart daemonset kube-proxy`.

## CoreDNS

```sh
kubectl -n kube-system get pods,endpointslices -l k8s-app=kube-dns
kubectl -n kube-system logs -l k8s-app=kube-dns
kubectl -n kube-system get configmap coredns -o yaml
```

Things that break it: zero replicas, a typing error in the Corefile, a `forward` address that does not answer, a wrong selector on the `kube-dns` Service, or an egress policy that forgot port 53. Test one inside name and one outside name, because they fail for different reasons.

Also compare the pod's `/etc/resolv.conf` with the `kube-dns` Service's address. If they differ, `clusterDNS` in `/var/lib/kubelet/config.yaml` is wrong.

## Between nodes

If pods on one node cannot reach pods on another, look at the network plugin's pod on both nodes, the routes with `ip route`, and any firewall. See [how pods connect](../03_Services_and_Networking/01-How-Pods-Connect.md).

## Check yourself

1. A Service's address gives "connection refused". What do you check first?
2. A connection by pod address times out from one namespace only. What do you suspect?
3. The slice has addresses and the Service still fails. What is next?

Answers: the EndpointSlice; a network policy; the port in the slice, then the application's real port, then kube-proxy.

Next: [logs and resource usage](05-Logs-and-Resource-Usage.md).

## Further reading

- [Debug services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Debugging DNS resolution](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [Network debugging tools](../../Networking/Network-Debugging-ping-mtr-ss-tcpdump-and-curl-Timing.md) in this notebook
