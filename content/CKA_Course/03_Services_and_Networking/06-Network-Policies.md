---
title: "Network policies"
date: 2027-01-01
tags: cka, kubernetes, networkpolicy, security, networking
---

By default, any pod can talk to any other pod. If one web server is broken into, the attacker can reach your database directly. A **NetworkPolicy** is a list of allowed connections for a group of pods.

Exam domain: Services and Networking, 20%. Competency: define and enforce network policies.

## Four rules that explain everything

1. A pod with no policy accepts everything.
2. As soon as one policy selects a pod for a direction, that pod is **isolated** in that direction: only listed traffic is allowed.
3. Policies only add permissions. There is no "deny" rule. If any policy allows a connection, it is allowed.
4. A connection needs both ends to agree: the sender's egress and the receiver's ingress. Replies are always allowed.

`Ingress` here means "coming in". It has nothing to do with the Ingress resource.

A network plugin must enforce policies. Calico, Cilium and kind's default do. Flannel alone does not, and then a policy is accepted and has **no effect**, without any error.

## Reading a policy

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: db
  namespace: shop
spec:
  podSelector:
    matchLabels: {app: db}
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector:
        matchLabels: {app: api}
    ports:
    - {protocol: TCP, port: 5432}
```

In words: for pods labelled `app=db` in namespace `shop`, allow incoming TCP 5432 from pods labelled `app=api` in the same namespace, and nothing else.

- `podSelector: {}` means every pod in the namespace.
- The port is the **pod's** port, not the Service's.
- `ports` and `from` in one rule must both match.

### One dash changes the meaning

```yaml
  - from:
    - namespaceSelector:
        matchLabels: {team: web}
      podSelector:
        matchLabels: {app: api}
```

One item: pods labelled `app=api` **and** in a namespace labelled `team=web`.

```yaml
  - from:
    - namespaceSelector:
        matchLabels: {team: web}
    - podSelector:
        matchLabels: {app: api}
```

Two items: any pod in a `team=web` namespace, **or** any `app=api` pod in this namespace. This is the most common mistake in the whole topic. `kubectl describe networkpolicy` shows how Kubernetes understood it.

Namespaces are chosen by label, not by name. Every namespace automatically has the label `kubernetes.io/metadata.name` with its own name.

## Hands-on lab

### Step 1: three pods

```bash
kubectl create namespace shop
kubectl create namespace outside
kubectl -n shop run db --image=nginx:1.29 --labels=app=db --port=80 --expose
kubectl -n shop run api --image=busybox:1.36 --labels=app=api --command -- sleep 3600
kubectl -n shop run web --image=busybox:1.36 --labels=app=web --command -- sleep 3600
kubectl -n outside run api --image=busybox:1.36 --labels=app=api --command -- sleep 3600
kubectl -n shop wait --for=condition=Ready pod --all --timeout=90s
kubectl -n outside wait --for=condition=Ready pod --all --timeout=90s
cat > /tmp/try.sh <<'EOF'
for p in shop/api shop/web outside/api; do
  if kubectl -n ${p%/*} exec ${p#*/} -- wget -qO- -T 3 http://db.shop >/dev/null 2>&1; then echo "$p -> db allowed"; else echo "$p -> db blocked"; fi
done
EOF
bash /tmp/try.sh
```

All three are allowed.

### Step 2: deny by default

```bash
kubectl -n shop apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: default-deny}
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
EOF
sleep 3
bash /tmp/try.sh
```

Everything is blocked. Even DNS fails for pods in `shop`, because it is outgoing traffic too.

### Step 3: open only what is needed

```bash
kubectl -n shop apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: allow-dns}
spec:
  podSelector: {}
  policyTypes: [Egress]
  egress:
  - to:
    - namespaceSelector:
        matchLabels: {kubernetes.io/metadata.name: kube-system}
    ports:
    - {protocol: UDP, port: 53}
    - {protocol: TCP, port: 53}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: api-to-db}
spec:
  podSelector:
    matchLabels: {app: api}
  policyTypes: [Egress]
  egress:
  - to:
    - podSelector:
        matchLabels: {app: db}
    ports:
    - {protocol: TCP, port: 80}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: db-from-api}
spec:
  podSelector:
    matchLabels: {app: db}
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector:
        matchLabels: {app: api}
    ports:
    - {protocol: TCP, port: 80}
EOF
sleep 3
bash /tmp/try.sh
```

Only `shop/api` gets through. The pod in `outside` has the right label but the wrong namespace.

### Step 4: allow another namespace

```bash
kubectl -n shop apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: db-from-outside}
spec:
  podSelector:
    matchLabels: {app: db}
  policyTypes: [Ingress]
  ingress:
  - from:
    - namespaceSelector:
        matchLabels: {kubernetes.io/metadata.name: outside}
      podSelector:
        matchLabels: {app: api}
    ports:
    - {protocol: TCP, port: 80}
EOF
sleep 3
bash /tmp/try.sh
kubectl -n shop describe networkpolicy db-from-outside | sed -n '/Spec:/,$p'
```

### Break it

Remove the `allow-dns` policy and run the test again. Then repeat it using the database's pod address instead of its name, and explain the difference.

### Clean up

```bash
kubectl delete namespace shop outside --timeout=120s
rm -f /tmp/try.sh
```

## Outside addresses

`ipBlock` matches address ranges outside the cluster. Do not use it for pods, because their addresses change:

```yaml
  egress:
  - to:
    - ipBlock:
        cidr: 10.0.0.0/8
        except: [10.5.0.0/16]
    ports:
    - {protocol: TCP, port: 443}
```

## Choosing between several policies

A task may show you some policy files and ask for the one that allows the needed traffic and nothing extra. Read each for:

1. `podSelector`: does it select the right pods?
2. `from`: is it one item with two selectors, or two items?
3. Does an empty `from` or `{}` let everybody in?
4. Are the ports the pod's ports?

Prefer the narrowest one that works. Do not delete an existing deny policy to make things work.

An empty rule and a missing rule are opposites: `ingress: []` allows nothing, while `ingress: [{}]` allows everything.

## Common mistakes

| Mistake | Result |
|---|---|
| Forgetting DNS after an egress deny | Names stop resolving; everything looks broken |
| Opening only one side when both directions are denied | Still blocked |
| Using the Service's port instead of the pod's | Blocked |
| Putting the policy in the client's namespace | It must be in the namespace of the pods it selects |
| Testing with `ping` | Policies are about TCP, UDP and SCTP; test the real port |

## Check yourself

1. How do you deny all incoming traffic to a namespace?
2. Two policies select one pod. One allows port 80, the other port 443. What is allowed?
3. A policy exists but nothing is blocked. Why?

Answers: a policy with `podSelector: {}`, `policyTypes: [Ingress]` and no rules; both ports; the network plugin does not enforce policies, or the selector matches no pods, or another policy allows it.

Next: [volumes, PersistentVolumes and claims](../04_Storage/01-Volumes-PersistentVolumes-and-Claims.md).

## Further reading

- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Declare a network policy](https://kubernetes.io/docs/tasks/administer-cluster/declare-network-policy/)
