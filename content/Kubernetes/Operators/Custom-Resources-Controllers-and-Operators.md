---
title: "Custom resources, controllers and operators"
date: 2026-12-29
tags: kubernetes, operators, crd, controllers, interview
---

Running a database on Kubernetes takes more than starting pods. Someone has to add replicas in the right order, fail over, take backups and upgrade versions. Could the cluster do that work itself?

The short answer: a **custom resource definition** teaches the API server a new kind of object, and a **controller** watches those objects and keeps reality matching them. An **operator** is a controller that carries operational knowledge about one application.

## Why it matters

Much of a modern platform is operators: certificates, secrets, databases, GitOps. Interviewers ask how reconciliation works and what goes wrong with finalizers.

This builds on [control loops](../Fundamentals/Kubernetes-Architecture-and-Control-Loops.md).

## The pieces involved

```mermaid
flowchart LR
    U["User applies a Website"] --> API["API server"]
    API -->|watch| C["Controller"]
    C -->|create and update| Ch["Deployment, Service"]
    Ch -->|current state| C
    C -->|write status| API
```

| Piece | Purpose |
|---|---|
| CustomResourceDefinition | Declares the new type and its schema |
| Custom resource | One object of that type |
| `spec` | What the user wants |
| `status` | What the controller observed |
| Controller | Makes the two agree |
| Owner reference | Marks children, which are deleted with the parent |
| Finalizer | Blocks deletion until cleanup is done |

A CRD without a controller only stores data.

## How reconciliation works

A good reconcile function:

1. Reads the object. If it is gone, stops.
2. Compares what should exist with what does.
3. Makes the smallest changes to close the gap.
4. Updates status.
5. Returns; if something failed, it is retried with a growing delay.

It is **level based**: it looks at current state, not at which event woke it, so a missed event does no harm. It must be **idempotent**, because it runs again and again.

Real controllers use watches with a local cache and a work queue, usually through **controller-runtime** and **Kubebuilder**, or the **Operator SDK**. Only one replica acts at a time, through leader election.

### Status and generations

The `status` subresource is written separately from `spec`. `metadata.generation` rises when the spec changes; a controller records `observedGeneration` so you can tell whether status is up to date.

### Finalizers

With a finalizer, `delete` only sets a deletion timestamp. The controller cleans up external things, such as a cloud load balancer, then removes the finalizer. If the controller is gone, the object stays in `Terminating`.

### Versions

A CRD can serve several versions but stores one. Changing the shape needs a conversion webhook. Treat the schema as a public API.

## When not to write one

If installing manifests is enough, use Helm or Kustomize. Write an operator when there are ongoing decisions: failover, ordered upgrades, backups, syncing with an outside system. An operator is software you must test, upgrade and support, and it often has broad permissions.

## Hands-on lab

Goal: define a type and drive it with a controller small enough to read.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured. The shell loop stands in for a real controller.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

k apply -f - <<'EOF'
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: websites.example.com
spec:
  group: example.com
  scope: Namespaced
  names:
    kind: Website
    plural: websites
    singular: website
  versions:
    - name: v1
      served: true
      storage: true
      subresources:
        status: {}
      additionalPrinterColumns:
        - name: Wanted
          type: integer
          jsonPath: .spec.replicas
        - name: Ready
          type: integer
          jsonPath: .status.readyReplicas
      schema:
        openAPIV3Schema:
          type: object
          required: ["spec"]
          properties:
            spec:
              type: object
              required: ["replicas", "tier"]
              properties:
                replicas:
                  type: integer
                  minimum: 1
                  maximum: 5
                tier:
                  type: string
                  x-kubernetes-validations:
                    - rule: self == oldSelf
                      message: tier cannot be changed
            status:
              type: object
              properties:
                readyReplicas:
                  type: integer
EOF
k wait --for=condition=Established crd/websites.example.com

reconcile() {
  for name in $(k get websites -o jsonpath='{.items[*].metadata.name}'); do
    replicas=$(k get website "$name" -o jsonpath='{.spec.replicas}')
    uid=$(k get website "$name" -o jsonpath='{.metadata.uid}')
    k apply -f - <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: $name
  ownerReferences:
    - apiVersion: example.com/v1
      kind: Website
      name: $name
      uid: $uid
      controller: true
spec:
  replicas: $replicas
  selector:
    matchLabels:
      site: $name
  template:
    metadata:
      labels:
        site: $name
    spec:
      terminationGracePeriodSeconds: 1
      containers:
        - name: web
          image: nginx:1.27-alpine
EOF
    k rollout status "deploy/$name" --timeout=180s >/dev/null
    ready=$(k get deploy "$name" -o jsonpath='{.status.readyReplicas}')
    k patch website "$name" --subresource=status --type=merge -p "{\"status\":{\"readyReplicas\":${ready:-0}}}"
  done
}

k apply -f - <<'EOF'
apiVersion: example.com/v1
kind: Website
metadata:
  name: blog
spec:
  replicas: 2
  tier: public
EOF

echo "--- before the controller runs"
k get websites
k get deploy
echo "--- reconcile"
reconcile
k get websites
echo "--- someone deletes the Deployment"
k delete deploy blog
reconcile
k get deploy blog
echo "--- the schema refuses bad input"
k patch website blog --type=merge -p '{"spec":{"replicas":99}}'
k patch website blog --type=merge -p '{"spec":{"tier":"internal"}}'

echo "--- a finalizer holds deletion"
k patch website blog --type=merge -p '{"metadata":{"finalizers":["example.com/cleanup"]}}'
k delete website blog --wait=false
sleep 3
k get website blog -o jsonpath='{.metadata.deletionTimestamp}'; echo
k get deploy blog
k patch website blog --type=merge -p '{"metadata":{"finalizers":null}}'
sleep 10
k get website,deploy
```

Expected: before reconciliation the `Website` exists and nothing else happens. After it, two replicas are ready. A deleted Deployment comes back on the next run. Both bad patches are refused. With the finalizer the object stays, marked for deletion; once it is removed, the `Website` and its Deployment both disappear.

### Break it

- Scale the Deployment by hand, then reconcile and see who wins.
- Remove `ownerReferences` and delete the `Website`.
- Run `reconcile` in a `while` loop with `sleep 5` and watch it repair drift.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Resource created, nothing happens | Controller not running or lacks permission | Controller logs, RBAC |
| Stuck in `Terminating` | Finalizer with no working controller | `metadata.finalizers` |
| Child keeps being reverted | The controller owns it | Change the parent instead |
| Constant updates | Controller writes on every run or fights a defaulter | `generation`, controller logs |
| Upgrade breaks objects | Schema changed incompatibly | Stored versions, conversion |

Removing a finalizer by hand skips the cleanup. Know what will be left behind first. Deleting a CRD deletes **every** object of that type.

## Production notes

- Give the controller only the permissions it needs.
- Report conditions and events so users can see why something is stuck.
- Alert on reconcile errors and queue depth.
- Test upgrades of the operator and its CRDs before production.

## Interview questions

### Basic

1. What is a CRD?
2. What is an operator?

### Intermediate

3. Level triggered or edge triggered?
4. What are owner references and finalizers for?

### Senior and staff

5. Design an operator that manages database backups.
6. How do you evolve a CRD without breaking users?

### Scenario

7. A namespace is stuck in `Terminating`. What do you do?

## Answer outlines

### 1. CRD

A definition that adds a new object type, with a schema, to the API.

### 2. Operator

A controller with a custom resource that automates running an application.

### 3. Triggering

Controllers act on current state, so lost or repeated events are harmless.

### 4. References

Owner references clean up children; finalizers delay deletion for external cleanup.

### 5. Backups

A backup schedule resource; the controller creates jobs, records last success in status, handles overlaps and failures, applies retention, and alerts when backups are old. Include restore testing.

### 6. Evolution

Add optional fields, serve old and new versions with conversion, migrate stored objects, then stop serving the old one.

### 7. Stuck namespace

Read the namespace conditions to see which resources or API services remain. Restore the responsible controller. Remove finalizers only after handling what they protect.

## Quick recall

- CRD is data; controller is behaviour.
- Reconcile current state, repeatedly.
- `spec` wanted, `status` seen.
- Finalizers can strand objects.
- Deleting a CRD deletes its objects.

Review these after 1, 3, 7, 21 and 60 days:

1. The reconcile steps?
2. Why must it be idempotent?
3. What does `observedGeneration` tell you?
4. Why is an object stuck `Terminating`?
5. When is Helm enough?

## Wrapping up and further reading

Write the reconcile loop in words before writing code: what should exist, what might already exist and what happens if you are interrupted halfway.

Further reading:

- [Kubernetes: custom resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/)
- [Kubernetes: operator pattern](https://kubernetes.io/docs/concepts/extend-kubernetes/operator/)
- [Kubernetes: finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [The Kubebuilder book](https://book.kubebuilder.io)
