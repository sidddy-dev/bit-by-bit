---
title: What is ESO
date: 2026-12-25
---

Your app running in Kubernetes needs a database password. The password lives in AWS Secrets Manager, Vault or a similar tool, but your pod expects a Kubernetes `Secret`. How does it get from one to the other without someone copying it by hand or committing it to Git?

External Secrets Operator (ESO) does that job. It runs in your cluster, reads values from an external secret store and writes them into Kubernetes Secrets. You commit a description of which secret you want, never the value itself.

## The pieces

```mermaid
flowchart LR
    Provider[("External store<br/>AWS, Vault, GCP, Azure")]

    subgraph Cluster["Kubernetes cluster"]
        Store["SecretStore"]
        ES["ExternalSecret"]
        Operator["ESO controller"]
        Secret["Secret"]
        Pod["App pod"]
    end

    ES -->|watched by| Operator
    Store -->|connection and auth| Operator
    Operator -->|reads| Provider
    Operator -->|creates and updates| Secret
    Secret -->|env vars or files| Pod
```

- `SecretStore` says where the secrets are and how to authenticate. It works within one namespace.
- `ClusterSecretStore` is the same idea, shared across namespaces.
- `ExternalSecret` says which values to fetch and what the resulting `Secret` should be called.

Your app does not know ESO exists. It reads an ordinary `Secret`.

## How it works, step by step

### 1. Install the operator

```bash
helm repo add external-secrets https://charts.external-secrets.io
helm repo update
helm install external-secrets external-secrets/external-secrets \
  -n external-secrets --create-namespace
```

### 2. Describe the store

This example connects to AWS Secrets Manager using a service account. On EKS, that account needs an IAM role allowed to read the secret.

```yaml
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata:
  name: aws-store
  namespace: my-app
spec:
  provider:
    aws:
      service: SecretsManager
      region: ap-south-1
      auth:
        jwt:
          serviceAccountRef:
            name: my-app-secrets-reader
```

### 3. Ask for a secret

This assumes a secret named `prod/orders/db` that holds JSON with a `password` field.

```yaml
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: orders-db
  namespace: my-app
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: aws-store
    kind: SecretStore
  target:
    name: orders-db-secret
  data:
    - secretKey: DB_PASSWORD
      remoteRef:
        key: prod/orders/db
        property: password
```

### 4. Use it in your app

This goes inside your container spec.

```yaml
env:
  - name: DB_PASSWORD
    valueFrom:
      secretKeyRef:
        name: orders-db-secret
        key: DB_PASSWORD
```

## What happens when a secret changes

```mermaid
sequenceDiagram
    participant You
    participant Store as External store
    participant ESO
    participant K8s as Kubernetes Secret
    participant Pod

    You->>Store: Rotate the password
    Note over ESO: Next refresh is due
    ESO->>Store: Read the value
    Store-->>ESO: New password
    ESO->>K8s: Update the Secret
    Note over Pod: Env vars keep the old value
    You->>Pod: Restart the deployment
    Pod->>K8s: Read the new value
```

Mounted secret files are updated in a running pod after a short delay (except `subPath` mounts), but your app has to read the file again. Environment variables only change when the container restarts.

## Try it locally

You don't need a cloud account for this. ESO has a `fake` provider that returns values written in the store definition. It is for testing only, and you may see a warning that it is not actively maintained.

You need a local cluster (kind or minikube), `kubectl` and Helm. Install ESO as shown in step 1, then wait for it:

```bash
kubectl wait --for=condition=Available deployment --all \
  -n external-secrets --timeout=180s
```

Save this as `demo.yaml`:

```yaml
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata:
  name: fake-store
spec:
  provider:
    fake:
      data:
        - key: /demo/db-password
          value: not-a-real-password
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: demo
spec:
  refreshInterval: 1m
  secretStoreRef:
    name: fake-store
    kind: SecretStore
  target:
    name: demo-secret
  data:
    - secretKey: DB_PASSWORD
      remoteRef:
        key: /demo/db-password
```

Apply it and check the result:

```bash
kubectl apply -f demo.yaml
kubectl wait --for=condition=Ready externalsecret/demo --timeout=60s
kubectl get secret demo-secret -o jsonpath='{.data.DB_PASSWORD}' | base64 -d
```

The last command should print `not-a-real-password`.

Now change the value in `demo.yaml`, apply it again and force a sync instead of waiting:

```bash
kubectl annotate externalsecret demo force-sync="$(date +%s)" --overwrite
```

Run the `get secret` command again and you should see the new value.

## Troubleshooting

Start with `kubectl describe externalsecret <name>` and read the events.

| Error or symptom | Likely cause | What to check |
|---|---|---|
| `no matches for kind "ExternalSecret"` | CRDs missing, or your ESO version does not serve `v1` | `kubectl api-resources \| grep external-secrets` |
| `SecretSyncedError` | ESO could not read or write the secret | Events, then the controller logs |
| Store is not ready | Authentication or configuration problem | `kubectl describe secretstore <name>` |
| Access denied from the provider | Role or policy lacks read permission | IAM role, policy and service account annotation |
| Secret not found | Wrong key, property or region | Compare with the provider console |
| App still uses the old value | Pod has not reloaded it | `kubectl rollout restart deployment <name>` |

## One thing to keep in mind

ESO keeps secret values out of Git, but the result is still a Kubernetes `Secret`. These are base64 encoded, which is not encryption. Limit who can read them with RBAC and consider encryption at rest for your cluster.

If your team still creates secrets by hand, try moving one non-critical secret to ESO first and see how rotation behaves with your app.

