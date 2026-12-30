---
title: "ConfigMaps, Secrets and encryption at rest"
date: 2026-12-29
tags: kubernetes, secrets, configmap, security, interview
---

You change a ConfigMap and nothing happens to the running application. Or someone says "our passwords are in Kubernetes Secrets, so they are encrypted". Both surprises come from not knowing how configuration actually reaches a container.

The short answer: a ConfigMap holds ordinary settings and a Secret holds sensitive ones, and both reach a pod as environment variables or files. A Secret is only base64 encoded in the API. Whether it is encrypted on disk depends on how the cluster was set up.

## Why it matters

Configuration and secrets are in almost every production change and many incidents. Interviewers ask how updates propagate, who can read a secret and how to rotate one.

This builds on [workloads and probes](../Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md).

## The pieces involved

```mermaid
flowchart LR
    U["kubectl apply"] --> API["API server"]
    API -->|encrypts Secrets if configured| E[("etcd")]
    API --> K["kubelet"]
    K -->|environment variables, set at start| P["Container"]
    K -->|files, refreshed later| P
```

| | ConfigMap | Secret |
|---|---|---|
| For | Settings | Passwords, tokens, keys |
| In the API | Plain text | Base64, which anyone can decode |
| Size limit | 1 MiB | 1 MiB |
| Files on the node | On disk | In memory (tmpfs) |

## How it reaches the container

### Environment variables

Read once when the container starts. A later change does **not** reach the process until the container is restarted.

### Mounted files

The kubelet updates the files after a change, usually within a minute or two. The application must still notice and reload them. A file mounted with `subPath` is **never** updated.

### Making a change roll out

Editing a ConfigMap does not restart a Deployment. Common ways:

- Put a hash of the configuration in a pod template annotation, which Helm users often do.
- Create a new ConfigMap with a new name for each version, which Kustomize does for you. Rollback then works too.
- Run a controller that watches and restarts.

Setting `immutable: true` prevents accidental edits and reduces load on the API server.

## Who can read a Secret

- Anyone allowed to `get` or `list` Secrets. `list` returns the values.
- Anyone allowed to **create pods** in the namespace, because a pod can mount any Secret there.
- Anyone with root on a node running a pod that uses it.
- Anyone with access to etcd or its backups, if encryption at rest is off.

So a namespace is the real boundary. Do not keep secrets of different trust levels together.

### Encryption at rest

The API server can encrypt chosen resources before writing them to etcd, set with an `EncryptionConfiguration`:

- **Local key** (`aescbc`, `secretbox`): the key sits on the control plane host. It protects a stolen database, not a stolen host.
- **KMS provider:** each object is encrypted with a data key, and the data key is protected by a key in a cloud key service. This is envelope encryption.

Turning it on does not rewrite existing objects; you must update them. Managed services differ, so check what yours does by default.

## Rotating a secret

1. Make the other system accept both the old and new credential.
2. Publish the new one.
3. Restart or reload consumers, and confirm they use it.
4. Disable the old one.

Better still, use short-lived credentials from workload identity, so there is nothing long-lived to rotate.

### Secrets in Git

Never commit a plain Secret manifest. Either commit a reference (External Secrets Operator), or commit an encrypted form (Sealed Secrets, SOPS). The Secrets Store CSI Driver can mount values straight from an external store.

### External secret stores

**External Secrets Operator** keeps the real value in a store such as AWS Secrets Manager or Vault:

- A `SecretStore` says where the store is and how to authenticate, ideally with workload identity rather than another password.
- An `ExternalSecret` says which values to fetch and what to call the resulting `Secret`.
- The operator creates that `Secret` and refreshes it on a schedule. Applications read it as usual.

The value still ends up in etcd, so encryption at rest and RBAC still matter. The CSI driver can avoid creating a `Secret` at all, but the application then reads files.

## Hands-on lab

Goal: see update behaviour, a surprising way to read a secret and encryption on disk.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server --secrets-encryption >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

k create configmap app --from-literal=greeting=hello-v1 --from-literal=note=PLAINTEXT-MARKER-111
k create secret generic db --from-literal=password=SECRET-MARKER-222

k apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: reader
spec:
  terminationGracePeriodSeconds: 1
  containers:
    - name: app
      image: busybox:1.36
      command: ["sleep", "3600"]
      env:
        - name: GREETING
          valueFrom:
            configMapKeyRef:
              name: app
              key: greeting
      volumeMounts:
        - name: config
          mountPath: /config
        - name: config
          mountPath: /single/greeting
          subPath: greeting
  volumes:
    - name: config
      configMap:
        name: app
EOF
k wait --for=condition=Ready pod/reader --timeout=180s

echo "--- change the ConfigMap"
k patch configmap app -p '{"data":{"greeting":"hello-v2"}}'
for i in $(seq 1 60); do
  [ "$(k exec reader -- cat /config/greeting)" = hello-v2 ] && break
  sleep 3
done
k exec reader -- sh -c 'echo "mounted file: $(cat /config/greeting)"; echo "subPath file: $(cat /single/greeting)"; echo "env variable: $GREETING"'

echo "--- a secret is only encoded"
k get secret db -o jsonpath='{.data.password}' | base64 -d; echo

echo "--- a user who may create pods but not read secrets"
k create serviceaccount deployer
k create role deployer --verb=create,get --resource=pods,pods/log
k create rolebinding deployer --role=deployer --serviceaccount=default:deployer
WHO=system:serviceaccount:default:deployer
k auth can-i get secrets --as=$WHO
k apply --as=$WHO -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: peek
spec:
  restartPolicy: Never
  containers:
    - name: peek
      image: busybox:1.36
      command: ["sh", "-c", "echo got $PASSWORD"]
      env:
        - name: PASSWORD
          valueFrom:
            secretKeyRef:
              name: db
              key: password
EOF
k wait --for=jsonpath='{.status.phase}'=Succeeded pod/peek --timeout=60s
k logs --as=$WHO peek

echo "--- what is in the database files"
for marker in PLAINTEXT-MARKER-111 SECRET-MARKER-222; do
  if docker exec k8s-lab sh -c "cat /var/lib/rancher/k3s/server/db/state.db* | grep -a -q $marker"; then
    echo "$marker: readable on disk"
  else
    echo "$marker: not found in plain text"
  fi
done
docker exec k8s-lab sh -c "cat /var/lib/rancher/k3s/server/db/state.db* | grep -a -o 'k8s:enc:[a-z]*:v1' | head -1"
```

Expected: the mounted file changes to `hello-v2` while the `subPath` file and the environment variable keep `hello-v1`. The `deployer` account is refused Secrets yet prints the password through a pod. The ConfigMap marker is readable in the database; the Secret marker is not.

k3s stores its data in SQLite here rather than etcd, but the API server encrypts before writing in the same way.

### Break it

- Add `immutable: true` to the ConfigMap, then try to patch it.
- Mount the Secret as a file and run `mount | grep secret` in the pod.
- Remove the `--secrets-encryption` flag and repeat the database check.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `CreateContainerConfigError` | Missing ConfigMap, Secret or key | `kubectl describe pod` |
| Pod stuck in `ContainerCreating` | A mounted object is missing | Pod events |
| Change has no effect | Env variable, `subPath` or no reload | How it is mounted |
| Password rejected after copying | Trailing newline encoded into the value | Decode and count characters |
| Secret value keeps reverting | An operator owns it | Owner references and annotations |

## Production notes

- Turn on encryption with a KMS key and protect etcd backups.
- Restrict `get` and `list` on Secrets, and control who can create pods.
- Prefer files over environment variables: variables show up in crash dumps and debug output.
- Do not print configuration that contains secrets at startup.
- Audit access to Secrets.

## Interview questions

### Basic

1. What is the difference between a ConfigMap and a Secret?
2. Is a Secret encrypted?

### Intermediate

3. You updated a ConfigMap and the app did not change. Why?
4. How do you keep secrets out of Git?

### Senior and staff

5. Who can actually read a Secret in a namespace?
6. Explain envelope encryption for etcd.

### Scenario

7. A database password was printed in a public build log. What do you do?

## Answer outlines

### 1. Difference

Both deliver configuration. Secrets are for sensitive values, can be access controlled and encrypted separately and are held in memory on nodes.

### 2. Encrypted

Base64 is encoding. Encryption at rest is a separate setting; traffic to the API is protected by TLS.

### 3. No change

Environment variables need a restart, `subPath` never updates, or the app does not reload files.

### 4. Git

Commit references or encrypted forms.

### 5. Readers

Those with read rights, pod creators, node root and etcd holders.

### 6. Envelope

A data key encrypts the object and a key in the KMS encrypts the data key, so the master key never leaves the service.

### 7. Leak

Rotate first, then remove the log, check access records for use and fix how it got printed. Deleting the log alone is not enough.

## Quick recall

- Env variables never update.
- `subPath` never updates.
- Base64 is not encryption.
- Pod creation means secret access.
- Rotate with overlap.

Review these after 1, 3, 7, 21 and 60 days:

1. Which delivery methods pick up changes?
2. Why is `list` on Secrets dangerous?
3. What does envelope encryption protect?
4. How do you roll pods on a config change?
5. The order of rotation steps?

## Wrapping up and further reading

Treat the namespace as the trust boundary, turn on encryption at rest, and plan rotation before you need it.

Further reading:

- [Kubernetes: ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Kubernetes: Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes: encrypting data at rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/)
- [Kubernetes: good practices for Secrets](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
