---
title: "Kubernetes security: authentication, RBAC, pod security and admission"
date: 2026-12-29
tags: kubernetes, security, rbac, admission-control, interview
---

An attacker finds a bug in your web application and gets a shell inside its container. Can they read other services' secrets, start new pods or take over the node? The answer depends on a handful of settings, and the defaults do not cover all of them.

The short answer: every request to the cluster is **authenticated** (who are you), **authorised** (may you do this) and passed through **admission** (is this object acceptable). Separately, the pod's security settings decide what a compromised container can do on its node.

## Why it matters

Cluster security is a standard senior interview area. Interviewers expect you to place each control at the right step and to think about what happens after one of them fails.

This builds on [control loops](../Fundamentals/Kubernetes-Architecture-and-Control-Loops.md) and [secrets](ConfigMaps-Secrets-and-Encryption-at-Rest.md). For the EKS login flow, read [how kubectl talks to EKS](Authentication/How_Kubectl_Talks_to_EKS_Cluster.md).

## The pieces involved

```mermaid
flowchart LR
    R["Request"] --> AN["Authentication"]
    AN --> AZ["Authorisation (RBAC)"]
    AZ --> M["Mutating admission"]
    M --> V["Validating admission"]
    V --> E[("etcd")]
```

## Authentication

Kubernetes has no user objects for people. It trusts an identity proved by a client certificate, an OIDC token from your identity provider or a cloud integration.

Programs inside the cluster use **ServiceAccounts**. A pod gets a signed token for its account, mounted as a file. Modern tokens expire, are tied to the pod and are meant for one **audience**. Set `automountServiceAccountToken: false` for pods that do not call the API.

## Authorisation with RBAC

| Object | Scope | Holds |
|---|---|---|
| Role | One namespace | Permissions |
| ClusterRole | Cluster | Permissions |
| RoleBinding | One namespace | Who gets a Role or ClusterRole there |
| ClusterRoleBinding | Cluster | Who gets a ClusterRole everywhere |

Rules only **add** permissions; there is no deny.

Permissions that are stronger than they look:

- `create` on pods: can mount any Secret or ServiceAccount in the namespace.
- `create` on `pods/exec`: a shell in running pods.
- `get` or `list` on Secrets.
- `escalate`, `bind` and `impersonate`: ways to gain more rights.
- `*` in verbs or resources: includes things added in the future.

## Pod security

A container shares the node's kernel. These settings limit what it can do:

```yaml
securityContext:
  runAsNonRoot: true
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities:
    drop: ["ALL"]
  seccompProfile:
    type: RuntimeDefault
```

Avoid `privileged`, `hostNetwork`, `hostPID` and `hostPath`. Each one opens a path to the node.

**Pod Security Standards** define three levels: `privileged`, `baseline` and `restricted`. The built-in admission controller applies them through namespace labels, in `enforce`, `warn` or `audit` mode. `restricted` does not require a read-only root filesystem; add that yourself.

## Admission control

- **Built in:** Pod Security, resource quota and others.
- **ValidatingAdmissionPolicy:** rules written in CEL, run inside the API server.
- **Webhooks:** your own service, or tools such as Kyverno and Gatekeeper.

A webhook with `failurePolicy: Fail` that is down can block all deployments, including its own repair. Exclude its namespace and run more than one replica.

## Defence in layers

| Layer | Control |
|---|---|
| Supply chain | Small images, scanning, signing, admission that checks signatures |
| API | Private endpoint, short-lived identity, least privilege |
| Workload | Restricted pod security |
| Network | [Default deny policies](../Networking/Services-DNS-kube-proxy-and-Network-Policy.md) |
| Node and cloud | Patched nodes, per-workload cloud identity, blocked metadata access |
| Detection | Audit logs and runtime monitoring |

## Hands-on lab

Goal: see RBAC, the pod's token and two kinds of admission refusal.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

echo "--- RBAC"
k create namespace shop
k -n shop create serviceaccount reporter
k -n shop create role pod-reader --verb=get,list --resource=pods
k -n shop create rolebinding reporter --role=pod-reader --serviceaccount=shop:reporter
WHO=system:serviceaccount:shop:reporter
for q in "list pods -n shop" "delete pods -n shop" "list pods -n default" "get secrets -n shop"; do
  echo "can reporter $q? $(k auth can-i $q --as=$WHO)"
done

echo "--- the token inside a pod"
k -n shop run probe --image=busybox:1.36 --overrides='{"spec":{"serviceAccountName":"reporter","terminationGracePeriodSeconds":1}}' -- sleep 3600
k -n shop wait --for=condition=Ready pod/probe --timeout=180s
payload=$(k -n shop exec probe -- cat /var/run/secrets/kubernetes.io/serviceaccount/token | cut -d. -f2 | tr '_-' '/+')
while [ $(( ${#payload} % 4 )) -ne 0 ]; do payload="$payload="; done
echo "$payload" | base64 -d; echo

echo "--- pod security"
k label namespace shop pod-security.kubernetes.io/enforce=restricted
k -n shop run risky --image=busybox:1.36 --privileged -- sleep 60

k -n shop apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: hardened
spec:
  automountServiceAccountToken: false
  terminationGracePeriodSeconds: 1
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: app
      image: busybox:1.36
      command: ["sleep", "3600"]
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
EOF
k -n shop wait --for=condition=Ready pod/hardened --timeout=120s
k -n shop exec hardened -- id
k -n shop exec hardened -- touch /tmp/x
k -n shop exec hardened -- ls /var/run/secrets

echo "--- a custom admission rule"
k apply -f - <<'EOF'
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: no-latest-tag
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  validations:
    - expression: "object.spec.containers.all(c, !c.image.endsWith(':latest'))"
      message: "images must not use the latest tag"
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: no-latest-tag
spec:
  policyName: no-latest-tag
  validationActions: ["Deny"]
EOF
for i in $(seq 1 30); do
  k run floating --image=nginx:latest --dry-run=server >/dev/null 2>&1 || break
  sleep 2
done
k run floating --image=nginx:latest --dry-run=server
k run untagged --image=nginx --dry-run=server
```

Expected: `reporter` may only list pods in `shop`. The token payload shows the service account, pod name, audience and expiry. The privileged pod is refused with a list of violations. The hardened pod runs as user 1000, cannot write to its filesystem and has no token. The `latest` image is refused.

The last command succeeds, although `nginx` with no tag also means `latest`. The rule has a hole, which is the point of testing policies with cases that should fail.

The token may show an expiry a year ahead. By default the API server extends it for older clients, and `warnafter`, about an hour out, marks the intended lifetime.

### Break it

- Fix the rule so that untagged images are refused too, or require a digest.
- Add `create` on pods to `reporter` and work out what it can now reach.
- Change the label mode from `enforce` to `warn` and apply the risky pod.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `Unauthorized` (401) | Identity not proved | Token or certificate, expiry |
| `Forbidden` (403) | No RBAC rule | `kubectl auth can-i ... --as` |
| Deployment exists but no pods | Admission refused the pods | ReplicaSet events |
| All creates time out | Admission webhook down | Webhook configurations |
| App fails after hardening | Writes to the root filesystem or needs a port below 1024 | Mount an `emptyDir`, change the port |

## Production notes

- Roll out `restricted` with `warn` and `audit` first.
- Review ClusterRoleBindings regularly, above all `cluster-admin`.
- Avoid long-lived ServiceAccount token Secrets; request short-lived tokens or use OIDC.
- Give each workload its own ServiceAccount and cloud role.
- Keep audit logs outside the cluster.

## Interview questions

### Basic

1. Authentication or authorisation?
2. Role or ClusterRole?
3. What is a ServiceAccount?

### Intermediate

4. What does admission control add to RBAC?
5. Why is `create pods` a powerful permission?

### Senior and staff

6. A container is compromised. What limits the damage?
7. How do you introduce pod security to 200 running services?

### Scenario

8. A CI system needs to deploy to the cluster. How do you give it access?

## Answer outlines

### 1. Difference

Who you are against what you may do.

### 2. Scope

A Role lives in a namespace; a ClusterRole can be bound in one namespace or everywhere.

### 3. ServiceAccount

An identity for workloads, with a token the pod presents.

### 4. Admission

RBAC decides verbs on resources; admission inspects the content of the object.

### 5. Pods

A pod can use any secret or account in its namespace, and weak pod security lets it reach the node.

### 6. Limits

No token, narrow RBAC, restricted pod settings, network policy, scoped cloud identity and detection.

### 7. Rollout

Warn and audit, measure violations, fix by owner, provide good defaults in templates, then enforce with tracked exceptions.

### 8. CI

Federate with OIDC for short-lived credentials, bind a namespaced role with only what deploys need, or use GitOps so CI needs no cluster access. Avoid a permanent admin token.

## Quick recall

- Authenticate, authorise, admit.
- RBAC only adds.
- Creating pods is nearly reading secrets.
- Drop capabilities, no root, no token.
- Test that policies refuse.

Review these after 1, 3, 7, 21 and 60 days:

1. The order of the request checks?
2. Name three risky permissions.
3. What does `restricted` require?
4. Why can a webhook take down deployments?
5. What is inside a ServiceAccount token?

## Wrapping up and further reading

Assume something will be compromised and ask what it can reach next. Each layer should answer "not much".

Further reading:

- [Kubernetes: controlling access to the API](https://kubernetes.io/docs/concepts/security/controlling-access/)
- [Kubernetes: RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Kubernetes: Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Kubernetes: ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
