---
title: "Argo CD is green, so why is the old code still running?"
date: 2027-01-02
tags: devops, argocd, gitops, kubernetes, troubleshooting, interview
---

You need to ship an urgent fix through Argo CD. The production deployment fails. Someone runs a manual sync and the app turns green, but the only running pod is several days old and does not contain your change. What do you check, and why can a green sync still leave old code running?

The short answer: green means the cluster matches the manifests Argo CD compared it with. It does not mean your commit is in the running container. Follow the chain from commit to revision, from revision to manifest, from manifest to pod, and from pod to image, and find the first link that still shows the old version.

## Why it matters

A delivery tool that looks successful while production runs old code is dangerous, most of all when the change is an urgent fix. Interviewers use this question to see whether you trust a colour or check what is running.

This builds on [GitOps with Argo CD and Flux](GitOps-with-Argo-CD-and-Flux.md), [container images and layers](../Containers/Container-Images-and-Layers.md) and [deployment strategies and rollback](../CI-CD/Deployment-Strategies-and-Rollback.md).

## The pieces involved

```mermaid
flowchart LR
    C["Your commit"] --> CI["CI builds an image"]
    CI --> R[("Image registry")]
    CI --> G[("Git: manifests")]
    G --> RS["Repo server: fetch and render"]
    RS --> AC["Application controller: compare and sync"]
    AC --> D["Deployment"]
    D --> P["Pod"]
    R --> P
```

Your change travels along two paths. The code becomes an image in a registry. The manifest in Git says which image to run. Argo CD only follows the second path.

The repo server is the Argo CD component that fetches Git and turns Helm, Kustomize or plain files into manifests. The application controller compares those manifests with the live cluster. A revision is one Git commit, and a digest is a fingerprint of one exact image.

## How it works

### Two lights, two questions

| Status | Question it answers | What it does not tell you |
|---|---|---|
| Sync: `Synced` | Do the live objects match the rendered manifests? | Whether those manifests include your change |
| Health: `Healthy` | Do the objects pass their health checks? | Which code is inside the containers |

Check both. A green sync mark next to a yellow or red health mark is not a successful deployment.

For a Deployment, Argo CD reports `Healthy` only when the controller has seen the latest change, all replicas are updated, no old replicas remain and the updated ones are available. A paused Deployment shows `Suspended`.

So if both lights are green and the pod is days old, a normal Deployment rollout did not get stuck. More likely its pod template never changed. The pod template is the part of a Deployment that describes its pods, and only a change there starts a rollout.

### Why a green app can run old code

```mermaid
flowchart TD
    A["Green, but old code"] --> B{"Is the revision the one with your fix?"}
    B -- No --> C["Git fetch failing, stale status, wrong branch or path"]
    B -- Yes --> D{"Does the rendered manifest name the new image?"}
    D -- No --> E["Build or manifest update missing, or an override wins"]
    D -- Yes --> F{"Does the pod run that image digest?"}
    F -- No --> G["Rollout stuck, paused or manual, or a reused tag"]
    F -- Yes --> H["The image was built from the wrong source"]
```

The causes worth knowing:

- Argo CD cannot reach Git. It resolves a branch name to a commit with `git ls-remote`, so a lost connection can leave it on an older commit. The application controller also ignores repo server errors for a grace period, 180 seconds by default, so the status can lag behind reality.
- The tag was reused. If CI pushes new code as `app:prod` again, the manifest text does not change. Argo CD sees no difference and no rollout starts.
- Something overrides Git. Argo CD parameter overrides and `.argocd-source.yaml` files can set the image regardless of what your manifest says.
- The image field is ignored. With an `ignoreDifferences` rule on it, the app can show `Synced` while Git and the cluster disagree. With `RespectIgnoreDifferences=true`, a sync does not apply that field either.
- Pods are not replaced automatically. A StatefulSet with the `OnDelete` strategy is reported healthy while old pods keep running until you delete them.
- You are looking in the wrong place: another app, cluster or namespace.

### Check the destination and the revision

Find out what Argo CD deploys, where, and from which commit:

```bash
argocd app get <app> --hard-refresh
argocd app get <app> -o json | jq '{destination: .spec.destination, source: .spec.source, sources: .spec.sources, sync: .status.sync.status, health: .status.health.status, compared: .status.sync.revision, applied: .status.operationState.syncResult.revision, conditions: .status.conditions}'
git ls-remote <repo-url> <branch>
```

The last command gives the newest commit on the branch. Compare it with `compared` and `applied`. An application with several sources uses `revisions` in place of `revision`.

A hard refresh regenerates the manifests without using the cache. It does not deploy by itself unless automatic sync is on.

### Check what the manifest asks for

```bash
argocd app manifests <app> --source git | grep 'image:'
argocd app manifests <app> --source live | grep 'image:'
argocd app get <app> -o json | jq '.spec.ignoreDifferences, .spec.syncPolicy'
```

If the image from Git is the same one as before your fix, syncing again cannot help. Fix the build or the step that updates the manifest. Ignore rules can also be set for the whole Argo CD installation, in the `argocd-cm` ConfigMap.

### Check what is really running

```bash
kubectl config current-context
kubectl -n <namespace> get deploy <name> -o jsonpath='{.spec.paused}{"\n"}{.spec.template.spec.containers[*].image}{"\n"}'
kubectl -n <namespace> get pods -o custom-columns=NAME:.metadata.name,CREATED:.metadata.creationTimestamp,RESTARTS:.status.containerStatuses[0].restartCount,IMAGE_ID:.status.containerStatuses[0].imageID
docker buildx imagetools inspect <image>:<tag>
```

The `IMAGE_ID` column shows the digest the container started from. Compare it with the digest your build produced. The last command shows what the tag points to now in the registry, which may have moved since the pod started. The exact form of the image ID depends on the container runtime.

### Check the rollout

```bash
kubectl -n <namespace> rollout status deploy/<name> --timeout=60s
kubectl -n <namespace> get rs
kubectl -n <namespace> get events --sort-by=.lastTimestamp
```

With one replica and the default rolling update settings, Kubernetes starts one extra pod and keeps the old one until the new one is ready. If the new pod cannot pull its image, fit on a node or pass its readiness check, the old pod keeps serving. The service stays up, and that is easy to mistake for success.

### Check the repo server

```bash
argocd repo list
kubectl -n argocd get pods
kubectl -n argocd logs deploy/argocd-repo-server --since=1h | grep -iE 'error|timeout'
kubectl -n argocd describe pod <repo-server-pod> | grep -A5 'Last State'
```

A repo server can fail for lack of memory or disk space, and tools such as Helm are cut off after a time limit, 90 seconds by default. A network or credential problem with the Git host looks different from these, so read the error before adding resources.

### Fix what you found

| Finding | Fix |
|---|---|
| Revision is old | Restore Git access, hard refresh, sync again |
| Manifest names the old image | Fix the build or the manifest update step |
| Tag was reused | Publish under a new tag or digest and change the manifest |
| Override or ignore rule | Remove it, or make the change where it takes effect |
| Rollout stuck or paused | Fix the failing new pod, or resume the rollout |
| `OnDelete` StatefulSet | Delete the pods one at a time, checking health between each |
| Repo server short of resources | Set requests and limits from measurements, lower parallelism or add replicas |

If Argo CD itself is managed from Git, make resource changes there too. Otherwise the next sync can undo a manual change.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| "It is green, so it is deployed" | Check the revision and the running digest | Green compares manifests, not your intent |
| Syncing again and again | Find the first link that is old | The same manifest gives the same result |
| Reusing one tag for every build | A unique tag or a digest | Unchanged text starts no rollout |
| Restarting to force new code | Change the image reference | A node can reuse the image it already has |
| Adding repo server resources first | Read the error first | A network or credential fault is not a capacity fault |
| Deploying by hand and walking away | Record the change in Git | Argo CD can revert it later |

## Hands-on lab

Goal: see a successful apply and a restart both leave old code running, then fix it.

You need Docker, about 2 GB of memory and internet access. This lab does not install Argo CD. `kubectl apply` stands in for a sync, and your local Docker stands in for the registry. It runs a one-node k3s cluster in a privileged container, so it does not touch your other clusters. Use bash, and keep the same shell for every step.

### Set up

```bash
docker run -d --name stale-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i stale-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

LAB=$(mktemp -d)
build() {
  printf 'FROM busybox:1.36\nRUN echo "%s" > /version\nCMD ["sleep", "3600"]\n' "$2" > "$LAB/Dockerfile"
  docker build -q --provenance=false -t "demo:$1" "$LAB" >/dev/null
}
load() { docker save "demo:$1" | docker exec -i stale-lab ctr images import - >/dev/null; }
show() { k rollout status deploy/web --timeout=90s >/dev/null && sleep 5 && echo "running: $(k exec deploy/web -- cat /version)"; }
deploy_app() { k apply -f - < "$LAB/app.yaml"; }

cat > "$LAB/app.yaml" <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 1
  progressDeadlineSeconds: 60
  selector:
    matchLabels: {app: web}
  template:
    metadata:
      labels: {app: web}
    spec:
      terminationGracePeriodSeconds: 1
      containers:
      - name: web
        image: demo:prod
EOF
```

### Steps

1. Release the first version.

```bash
build prod "v1 old code"
load prod
deploy_app
show
```

2. Build the fix under the same tag and deploy again. The node is not given the new image, just like a node that already cached the tag.

```bash
build prod "v2 with the fix"
deploy_app
show
```

3. Restart the Deployment.

```bash
k rollout restart deploy/web
show
k get pods
```

Expected: step 2 reports `unchanged` and shows `v1 old code`. Step 3 creates a new pod that still shows `v1 old code`.

### Fix

Give the new build its own tag and change the manifest:

```bash
docker tag demo:prod demo:fix-2
load fix-2
sed 's/demo:prod/demo:fix-2/' "$LAB/app.yaml" > "$LAB/new.yaml" && mv "$LAB/new.yaml" "$LAB/app.yaml"
deploy_app
show
```

Expected: a rollout starts and the pod shows `v2 with the fix`.

### Break it

Point at an image that does not exist:

```bash
k set image deploy/web web=demo:missing
k rollout status deploy/web --timeout=90s
k get pods
k exec deploy/web -- cat /version
```

Expected: the rollout fails, a new pod cannot pull its image, and the old pod still answers. Argo CD would not call this healthy.

Then go back to the good image, pause the Deployment and change the image again:

```bash
k set image deploy/web web=demo:fix-2
show
k rollout pause deploy/web
k set image deploy/web web=demo:prod
k get pods
k rollout resume deploy/web
show
```

Expected: no new pod appears while the Deployment is paused. After you resume, the pod shows `v1 old code`, because the node's copy of `demo:prod` was never replaced.

### Clean up

```bash
docker rm -f -v stale-lab
docker rmi demo:prod demo:fix-2
rm -rf "$LAB"
```

## A practice scenario

This story is built for practice, and its ending is made up.

An urgent fix fails to deploy because Argo CD has lost its connection to the Git host. Someone gives the repo server more resources, the errors seem to stop, and a manual sync turns the app green. The one production pod is still days old.

The clue is the pair of facts: both lights are green and the pod has not been replaced. That points away from a stuck rollout and towards a pod template that never changed. The revision is now correct, but the manifest names the same tag as last week, because the build pushed the fix under the existing tag.

The fix is to publish the build under a new tag, update the manifest in Git, sync and compare the running digest. The lesson is that two faults can hide behind each other. Repairing the connection was necessary but did not ship the code. It also does not prove that the repo server was too small: an error that stops after a change is a hint, not a cause.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Sync status `Unknown` or a comparison error | Git fetch or manifest rendering failed | App conditions, repo server logs |
| `Synced`, old revision | Fetch failing or wrong branch | Target revision, `git ls-remote` |
| `Synced`, right revision, old image in manifest | Manifest not updated or overridden | Rendered manifests, overrides |
| `Progressing` or `Degraded`, old pod serving | New pod not ready | Events, ReplicaSets, pod description |
| `Suspended` | Paused rollout | `.spec.paused` |
| New pod, old code | Reused tag or wrong source | Running digest, build logs |
| Fix disappears after a manual change | Self-healing restored Git | Commit the change |

## At scale

- Deploy by digest or by a tag that is never reused.
- Record the commit in the image, for example with the `org.opencontainers.image.revision` label, and expose it on a version endpoint.
- Let the pipeline finish only when the running version matches the one it built.
- Alert on comparison errors, sync failures and apps that stay unhealthy, not only on sync state.
- Watch Git request metrics such as `argocd_git_request_total`, and repo server memory and disk.
- Agree an emergency path for when Git or Argo CD is down, including who approves it and how the change gets back into Git.

The trade-off: digests make releases exact but harder to read, so keep a readable version next to them. More than one replica improves availability, but it does not stop old code from running.

## Interview questions

### Core

1. What is the difference between sync status and health status?
2. Why is reusing an image tag a problem?

### Intermediate

3. A restart created a new pod that still runs the old code. How is that possible?
4. A rollout fails with one replica. What keeps serving traffic?

### Senior

5. An urgent fix shows a green sync, but the only pod is days old. What do you check, and why can this happen?
6. Argo CD cannot reach Git and you must ship now. What do you do?
7. How would you stop a false success from happening again?

Follow-ups: What if both statuses are green? What if the revision is correct? Would more repo server memory help?

## Answer outlines

### 1. Sync and health

Sync compares live objects with rendered manifests. Health checks whether the objects work.

### 2. Reused tag

The manifest does not change, so no rollout starts, and nodes may hold different images under one name.

### 3. Restart

The tag is not `latest`, so the default pull policy is `IfNotPresent`. A node that already has the tag uses its copy.

### 4. Failed rollout

The old pod, because the new one must be ready before the old one is removed under the default settings.

### 5. Green but old

Check destination, revision, rendered image, running digest and rollout, in that order. Both lights green with an old pod suggests the pod template did not change: same tag, override, ignore rule or old revision. Also consider `OnDelete`.

### 6. No Git

Find the actual error and restore access. If that takes too long, use the agreed emergency path with approval, suspend automatic sync so the change is not reverted, and put it into Git afterwards.

### 7. Prevention

Unique tags or digests, a pipeline check of the running version and alerts on health and comparison errors.

## Quick recall

- Green is about manifests, not your commit.
- Read sync and health separately.
- No template change, no rollout.
- Commit, revision, manifest, pod, digest.
- A restart does not guarantee a new image.

Review after 1, 3, 7, 21 and 60 days:

1. What does `Synced` mean?
2. What does `Healthy` require for a Deployment?
3. Name three ways to be `Synced` with old code.
4. Why can a restart keep the old image?
5. Which command shows the digest a pod is running?

## Wrapping up and further reading

Do not argue with the green mark. Ask what it compared, then follow your change until you find where it stopped.

Further reading:

- [Argo CD: automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD: resource health](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)
- [Argo CD source: Deployment health](https://github.com/argoproj/argo-cd/blob/master/gitops-engine/pkg/health/health_deployment.go)
- [Argo CD source: StatefulSet health](https://github.com/argoproj/argo-cd/blob/master/gitops-engine/pkg/health/health_statefulset.go)
- [Argo CD: sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Argo CD: parameter overrides](https://argo-cd.readthedocs.io/en/stable/user-guide/parameters/)
- [Argo CD: high availability and repo server scaling](https://argo-cd.readthedocs.io/en/stable/operator-manual/high_availability/)
- [Argo CD: application controller options](https://argo-cd.readthedocs.io/en/stable/operator-manual/server-commands/argocd-application-controller/)
- [Kubernetes: images](https://kubernetes.io/docs/concepts/containers/images/)
- [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
