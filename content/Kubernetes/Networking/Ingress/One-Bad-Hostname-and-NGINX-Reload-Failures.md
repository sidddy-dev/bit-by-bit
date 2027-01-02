---
title: "One bad hostname: how an NGINX reload failure takes down many sites"
date: 2026-12-31
tags: kubernetes, ingress, nginx, troubleshooting, incident, interview
---

You run a shared Kubernetes cluster that hosts websites for many customers, and all traffic enters through an NGINX ingress controller. You are paged because dozens of sites are down. They fail intermittently: some requests return 404 and others succeed. Where do you look?

The short answer: look at the thing all those sites share. One invalid entry can make NGINX reject the whole new configuration. Running pods keep the old one, while new or restarted pods cannot load the routes. That is why results are mixed, and why restarting the controller can make things much worse.

## Why it matters

This is a favourite troubleshooting question because the obvious moves are wrong. Checking one site finds nothing unusual, caching looks suspicious and restarting the pods feels safe. An interviewer wants to see you reason about shared configuration and blast radius.

It builds on [Ingress and Gateway API](Ingress-Gateway-API-and-TLS-at-the-Edge.md) and the [troubleshooting playbook](../../Troubleshooting/Troubleshooting-Playbook.md).

## The pieces involved

```mermaid
flowchart LR
    I["Ingress objects from all tenants"] --> C["Ingress controller"]
    C -->|builds one config| N["NGINX in each controller pod"]
    LB["Load balancer"] --> N
    N --> S["Customer sites"]
```

Each tenant creates its own Ingress objects. The controller turns all of them into **one** NGINX configuration. To apply a change, NGINX **reloads**: it checks the new configuration and switches to it only if it is valid. If not, it [rolls back and keeps working with the old one](https://nginx.org/en/docs/control.html).

That safety feature has two sides. Traffic keeps flowing, but no later change from any tenant is applied, and nothing looks broken until a pod has to start from scratch.

## How it works

### The limit that was hit

NGINX looks up the right site by the request's `Host` header. To do that quickly, it builds a [hash table of server names](https://nginx.org/en/docs/http/server_names.html#optimization). Each slot in the table, called a bucket, has a fixed size set by `server_names_hash_bucket_size`. A name that does not fit in one bucket stops the whole configuration from loading:

```
[emerg] could not build server_names_hash, you should increase server_names_hash_bucket_size: 128
```

On a 64-bit machine these are the limits. I checked them with `nginx -t` in the `nginx:alpine` image.

| Bucket size | Longest name that loads |
|---|---|
| 128 | 110 characters |
| 256 | 238 characters |
| 512 | A 253-character name fits |

Kubernetes accepts hostnames up to 253 characters, so an Ingress can be perfectly valid to Kubernetes and still be too long for NGINX.

### Why the failures are intermittent

```mermaid
sequenceDiagram
    participant T as Tenant
    participant O as Old pod
    participant R as Restarted pod
    participant U as User
    T->>O: Adds a very long hostname
    O-->>O: Reload fails, old config stays
    Note over R: Starts later and cannot load the routes
    U->>O: Request
    O-->>U: 200
    U->>R: Request
    R-->>U: 404
```

The load balancer spreads requests across all controller pods. A request that reaches an old pod works. A request that reaches a new pod finds no matching route and gets 404 from the default server. A controller typically starts NGINX with a base configuration first, so the new pod can run without your routes.

The longer this goes on, the more old pods are replaced by node drains, autoscaling or crashes. If you restart them all yourself, you remove the last good copies.

### Investigating it

Confirm how many sites are affected, since when and what changed in the last day or two. Then pause anything that would replace controller pods, such as a rollout or a node drain.

Compare the pods. Note their ages and test a suspected good and bad one directly:

```bash
kubectl get pods -n <ingress-namespace> -o wide
kubectl port-forward -n <ingress-namespace> pod/<pod> 8080:80
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: <failing-site>' http://127.0.0.1:8080/
```

Look for reload errors in events and logs:

```bash
kubectl get events -A --field-selector type=Warning --sort-by=.lastTimestamp
kubectl logs -n <ingress-namespace> <pod> | grep -iE 'emerg|reload'
```

Find the hostnames that do not fit:

```bash
kubectl get ingress -A -o json | jq -r '.items[]
  | .metadata.namespace as $ns | .metadata.name as $n
  | .spec.rules[]?.host // empty
  | select(length > 110)
  | "\($ns)/\($n) \(length) \(.)"'
```

This reads `spec.rules` only, so also check server aliases set through annotations or custom resources.

### Fixing it

1. With the owner's agreement, remove or shorten the hostname. This is the smallest change.
2. Raise the bucket size in the controller's ConfigMap. 512 covers any legal hostname.
3. Check that the reload succeeded on every pod.
4. Only then restart the pods that are still broken, one at a time, testing each.
5. Confirm from outside that the sites recover.

```yaml
# F5 NGINX Ingress Controller
data:
  server-names-hash-bucket-size: "512"
```

### Know which controller you have

Two different projects are called the NGINX ingress controller.

| | Community `ingress-nginx` | F5 `nginx-ingress` |
|---|---|---|
| ConfigMap key | `server-name-hash-bucket-size` | `server-names-hash-bucket-size` |
| Bucket size | [Raised automatically](https://github.com/kubernetes/ingress-nginx/blob/controller-v1.11.0/internal/ingress/controller/nginx.go) to fit the longest name | You set it |

So this particular hostname problem is unlikely on a standard `ingress-nginx` setup. The wider failure still applies to it: its own documentation says a broken snippet annotation can [stop all further Ingress changes](https://kubernetes.github.io/ingress-nginx/how-it-works/#avoiding-outage-from-wrong-configuration), which its validating admission webhook is meant to prevent. The community project has also been [retired](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/).

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Restart all controller pods | Test whether a fresh pod loads the config first | A restart can destroy the only working copies |
| Debug one customer's site | Look at what the failing sites share | Many sites failing together rarely means many separate bugs |
| Blame the cache | Compare responses from individual pods | Mixed results can come from mixed configuration |
| Trust a healthy-looking Ingress object | Read controller events and logs | Kubernetes accepting an object does not mean NGINX did |
| Raise the limit just enough | Allow for the longest legal value | The next longer name breaks it again |

## Hands-on lab

Goal: see a failed reload keep the old site working, then stop NGINX from starting.

You need Docker and Python 3. The lab uses port 8099 on your machine.

```bash
LAB=$(mktemp -d) && cd "$LAB" && mkdir extra
LONG=$(python3 -c "print('.'.join(['a'*59]*3+['a'*22])+'.example.com')")   # 214 characters

cat > nginx.conf <<'EOF'
events {}
http {
    server_names_hash_bucket_size 128;
    server { listen 80 default_server; return 404; }
    server { listen 80; server_name site.example.com; return 200 "ok\n"; }
    include /etc/nginx/extra/*.conf;
}
EOF

docker run -d --name hashlab -p 127.0.0.1:8099:80 \
  -v "$LAB/nginx.conf:/etc/nginx/nginx.conf:ro" -v "$LAB/extra:/etc/nginx/extra:ro" nginx:alpine
sleep 2
curl -i -H 'Host: site.example.com' http://127.0.0.1:8099/

echo "server { listen 80; server_name $LONG; return 200; }" > extra/long.conf
docker exec hashlab nginx -s reload; sleep 2
docker logs hashlab 2>&1 | grep emerg
curl -i -H 'Host: site.example.com' http://127.0.0.1:8099/
curl -i -H "Host: $LONG" http://127.0.0.1:8099/

docker restart hashlab; sleep 2
docker ps -a --filter name=hashlab
```

Expected: the first request returns 200. After the reload you see the `emerg` line, the old site still returns 200 and the long name returns 404. After the restart the container shows `Exited`. Plain NGINX refuses to start; an ingress controller instead stays up without your routes.

### Fix it

```bash
sed 's/bucket_size 128/bucket_size 256/' nginx.conf > fixed.conf && cat fixed.conf > nginx.conf
docker start hashlab; sleep 2
curl -i -H 'Host: site.example.com' http://127.0.0.1:8099/
curl -i -H "Host: $LONG" http://127.0.0.1:8099/
```

Both should return 200.

### Break it

- Run the lab with only one `server` block and explain why the error disappears. NGINX builds this table only when several names share a port.
- Make the name 253 characters, with no label longer than 63, and find the bucket size that works.

### Clean up

```bash
docker rm -f hashlab
cd /
rm -rf "$LAB"
```

## A practice scenario

A very long test hostname is added to a development environment that shares a production ingress controller. Nothing fails at first, because running pods reject the reload and carry on. A day later some pods are replaced and their sites start returning 404. Someone restarts every controller pod to fix it, and the outage grows.

The clue is a warning event showing the reload error. The fix is to remove the hostname or raise the limit, confirm the reload and then restart carefully. The lesson is that one tenant's input can poison shared configuration, and the damage stays hidden until pods restart.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| New sites never appear, old ones work | Reloads are failing | Events, controller logs, reload metric |
| 404 on some requests only | Pods hold different configuration | Test each pod separately |
| Restarted pods serve 404 for everything | They could not load the routes | The reload error at startup |
| Same error after raising the limit | ConfigMap not applied, wrong key or name still too long | `nginx -T` inside the pod |

## At scale

- Reject bad input before it is stored. A [ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) can limit hostname length. Set the number to what your bucket size can hold. This example has not been run on a cluster.

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: ingress-host-length
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: ["networking.k8s.io"]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["ingresses"]
  validations:
    - expression: "!has(object.spec.rules) || object.spec.rules.all(r, !has(r.host) || size(r.host) <= 238)"
      message: "Ingress hostnames must be 238 characters or fewer"
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: ingress-host-length
spec:
  policyName: ingress-host-length
  validationActions: ["Deny"]
```

- Page on a failed reload. The metric is `nginx_ingress_controller_nginx_last_reload_status` for F5 and `nginx_ingress_controller_config_last_reload_successful` for `ingress-nginx`, where 0 means failed. Give the alert an owner and a runbook that says not to restart.
- Make readiness prove that routes are loaded, for example by testing a known site.
- Separate development from production, and consider separate controllers for groups of tenants, so one mistake reaches fewer sites.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What happens when NGINX is asked to reload an invalid configuration?
2. Why might one Ingress affect sites owned by other teams?

### Deeper

3. About a hundred sites on a shared cluster return 404 intermittently. What do you do?
4. Why did restarting the controller make it worse?

### Senior and staff

5. How would you stop one tenant's input from breaking everyone?
6. A reload alert fired a day earlier and nobody acted. What do you change?

## Answer outlines

### 1. Invalid reload

It is rejected and the old configuration keeps serving. New changes are not applied.

### 2. Shared effect

The controller builds one configuration from all objects, so one invalid entry invalidates the whole of it.

### 3. Intermittent 404

Scope it and declare an incident. Suspect the shared layer. Freeze pod replacement, compare pods, read events and logs for reload errors, find the bad object, remove it or raise the limit, confirm the reload and only then restart one pod at a time.

### 4. Restarting

Old pods held the last good configuration in memory. Their replacements could not load it.

### 5. Protection

Validate in the product that creates the object, enforce at admission, set safe limits, split controllers and test changes on one replica first.

### 6. Missed alert

Make it page the owning team, link a runbook, include the offending object if possible and review why it was missed without blaming a person. See [blameless postmortems](../../../SRE/Blameless-Postmortems.md).

## Quick recall

- One controller, one configuration, many tenants.
- A failed reload keeps the old configuration.
- Restarted pods cannot use what they cannot load.
- Do not restart before you know a fresh pod works.
- The error names the setting to change.

Review these after 1, 3, 7, 21 and 60 days:

1. Why were only some requests failing?
2. Which object gave the clue?
3. What length fits in a 256-byte bucket?
4. How do the two controllers differ on this limit?
5. Name two ways to stop it happening again.

## Wrapping up and further reading

When many unrelated sites fail together, look for what they share, and be careful with any action that throws away a working copy. Run the lab once; seeing the old site keep answering while the new one returns 404 makes the question easy to explain.

Further reading:

- [NGINX: controlling nginx and reloading configuration](https://nginx.org/en/docs/control.html)
- [NGINX: server names and hash optimisation](https://nginx.org/en/docs/http/server_names.html#optimization)
- [ingress-nginx: how it works](https://kubernetes.github.io/ingress-nginx/how-it-works/)
- [Kubernetes: ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
