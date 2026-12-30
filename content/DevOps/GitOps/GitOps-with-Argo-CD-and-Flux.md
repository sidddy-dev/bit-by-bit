---
title: "GitOps with Argo CD and Flux"
date: 2026-12-29
tags: gitops, kubernetes, ci-cd, argocd, interview
---

Production does not match what is in the repository. Someone ran `kubectl edit` during an incident, weeks ago, and the next deploy silently undid the fix. How do you make the repository and the cluster agree?

The short answer: **GitOps** keeps the desired state in Git, and an agent in the cluster **pulls** it and continually **reconciles**. Changes go through pull requests, drift is detected or reverted and rollback is a revert.

## Why it matters

GitOps is a common way to run Kubernetes delivery. Interviewers ask about pull against push, secrets, drift and promotion.

This builds on [control loops](../../Kubernetes/Fundamentals/Kubernetes-Architecture-and-Control-Loops.md) and [artifacts and promotion](../CI-CD/Artifacts-Versioning-and-Promotion.md).

## The pieces involved

```mermaid
flowchart LR
    Dev["Pull request"] --> G[("Config repository")]
    CI["CI: build and push image"] --> R[("Registry")]
    CI -->|updates image reference| G
    A["Agent in cluster"] -->|pulls| G
    A -->|applies| K["Cluster"]
    R --> K
```

### Principles

1. The system is described **declaratively**.
2. The description is **versioned** and immutable in history.
3. Agents **pull** it automatically.
4. Agents **continuously reconcile**.

## Pull against push

| | Push from CI | Pull by agent |
|---|---|---|
| Credentials | CI holds cluster access | Cluster holds read access to Git |
| Drift | Seen only at next deploy | Seen continuously |
| Network | CI must reach the cluster | Only outbound |
| Feedback | Immediate in the pipeline | Needs status reporting |

## Argo CD and Flux

Both reconcile Git with clusters and support Helm and Kustomize. **Argo CD** centres on `Application` objects and has a web interface. **Flux** is a set of controllers with a command line focus. Both can prune removed objects and correct drift, controlled by settings.

## Practical choices

- **Separate** application code from deployment configuration.
- One **directory per environment** is usually simpler than a branch per environment.
- Promote by changing the image digest in the next environment.
- Order dependencies, such as definitions before the objects that use them.
- Turn on pruning with care.

### Secrets

Never put plain secrets in Git. Store encrypted forms (SOPS, Sealed Secrets) or references read by [External Secrets Operator](../../Kubernetes/Security/ConfigMaps-Secrets-and-Encryption-at-Rest.md).

### Emergencies

Decide in advance: commit the fix through a fast path, or suspend syncing, fix and then commit. A manual change with self-healing on will be undone.

## Hands-on lab

Goal: build a tiny GitOps agent and watch it correct drift.

You need Docker, Git and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

LAB=$(mktemp -d)
git -C "$LAB" init -q
commit() { git -C "$LAB" add -A && git -C "$LAB" -c user.name=lab -c user.email=lab@example.com -c commit.gpgsign=false commit -qm "$1"; }

manifest() {
  cat > "$LAB/app.yaml" <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: web
data:
  version: "$1"
EOF
}

sync() {
  git -C "$LAB" show HEAD:app.yaml | k apply -f -
}
show() { echo "cluster says: $(k get configmap web -o jsonpath='{.data.version}')"; }

manifest v1; commit "release v1"
echo "--- first sync"; sync; show
echo "--- release through Git"
manifest v2; commit "release v2"; sync; show
echo "--- someone edits the cluster"
k patch configmap web -p '{"data":{"version":"hotfix"}}'
show
git -C "$LAB" show HEAD:app.yaml | k diff -f - | grep '^[-+]  version'
echo "--- the agent reconciles"; sync; show
echo "--- rollback is a revert"
git -C "$LAB" -c user.name=lab -c user.email=lab@example.com -c commit.gpgsign=false revert --no-edit HEAD >/dev/null
sync; show
git -C "$LAB" log --oneline
```

Expected: the cluster follows each commit. The manual edit appears in the diff and is overwritten at the next sync. Reverting the last commit returns the cluster to `v1`, with the history showing all three changes.

### Break it

- Put `sync` in a loop with `sleep 5` and edit the cluster while it runs.
- Delete `app.yaml`, commit and sync. The object stays: find out what pruning would have to do.
- Add a field to the object by hand and see whether `apply` removes it.

### Clean up

```bash
docker rm -f -v k8s-lab
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `OutOfSync` for ever | Something else mutates the field | Ignore rules, other controllers |
| Change not applied | Wrong path or branch, render error | Agent events and logs |
| Manual fix keeps vanishing | Self-healing | Commit it or suspend |
| Objects left behind | Pruning off | Prune settings |
| Sync fails on new types | Ordering | Apply definitions first |

## Production notes

- Protect the repository: it controls production.
- Require review and signed or verified commits where needed.
- Give the agent only the rights it needs.
- Alert on sync failures and long drift.
- Plan recovery if the Git host is unavailable.

## Interview questions

### Basic

1. What is GitOps?
2. What is drift?

### Intermediate

3. Pull or push?
4. How do you manage secrets?

### Senior and staff

5. Structure repositories for 100 services and 10 clusters.
6. How do you roll a change across many clusters safely?

### Scenario

7. During an incident a fix is reverted automatically. What should have happened?

## Answer outlines

### 1. GitOps

Desired state in version control, applied and reconciled by agents.

### 2. Drift

Cluster differs from the declared state.

### 3. Model

Pull reduces external credentials and watches continuously; push is simpler and gives direct feedback.

### 4. Secrets

Encrypted in Git or referenced from an external store.

### 5. Structure

Separate config repository, shared bases with overlays, ownership rules, generated applications per cluster.

### 6. Many clusters

Waves of environments or clusters, promotion by commit, health gates between waves.

### 7. Incident

A known procedure to suspend reconciliation or a fast reviewed commit.

## Quick recall

- Git holds intent.
- Agent pulls and reconciles.
- Revert to roll back.
- No plain secrets.
- Prune deliberately.

Review these after 1, 3, 7, 21 and 60 days:

1. The four principles?
2. Who holds credentials in pull mode?
3. What does pruning do?
4. How do you promote?
5. What happens to a manual edit?

## Wrapping up and further reading

GitOps works when everyone, including during incidents, treats the repository as the way to change production.

Further reading:

- [OpenGitOps principles](https://opengitops.dev)
- [Argo CD: automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux: core concepts](https://fluxcd.io/flux/concepts/)
