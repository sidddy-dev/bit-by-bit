---
title: How to get a secret from another AWS account into a Kubernetes pod
date: 2026-12-24
---

Your app runs on an EKS cluster in one AWS account. The API token it needs sits in AWS Secrets Manager in a different account. You don't want the token in Git, and you don't want to give your app AWS permissions of its own. How do you connect the two?

The short answer: let the External Secrets Operator (ESO) fetch it. ESO assumes a chain of two IAM roles, reads the secret, and writes it into a normal Kubernetes `Secret`. Your app reads that and never talks to AWS.

The example app here is an OpenTelemetry (OTel) Collector, which needs a token to send telemetry to a backend. The same pattern works for database passwords or third-party API keys.

## The pieces

```mermaid
flowchart LR
  subgraph W["Workload account (EKS cluster)"]
    SA["ESO service account"] --> R1["Workload IAM role"]
    ESO["ESO controller"] --> K8S["Kubernetes Secret"]
    K8S --> COL["OTel Collector"]
  end
  subgraph C["Central account"]
    R2["Central IAM role"] --> ASM["Secrets Manager"]
  end
  R1 -- "sts:AssumeRole" --> R2
  R2 -. "temporary credentials" .-> ESO
  COL --> NEW["New backend"]
  COL --> OLD["Legacy backend"]
```

## Why not something simpler?

- Encrypted secrets in Git (Sealed Secrets, SOPS) need re-encrypting and committing again when the source value changes.
- AWS permissions on every app pod spreads cross-account access across many places.
- Permissions on the node's instance profile can be picked up by other pods on that node.

With ESO, Git holds only the name of the secret, and one controller holds the access.

## The flow, step by step

```mermaid
sequenceDiagram
  participant E as ESO
  participant S as AWS STS
  participant M as Secrets Manager
  participant K as Kubernetes
  E->>S: AssumeRoleWithWebIdentity (service account token)
  S-->>E: Workload role credentials
  E->>S: AssumeRole (central role)
  S-->>E: Central role credentials
  E->>M: GetSecretValue
  M-->>E: Secret value
  E->>K: Create or update Secret
```

Replace everything in `<angle brackets>` with your own values.

### 1. Store the secret in the central account

Put your values in a local file called `secret.json`, keep it out of Git, and delete it afterwards.

```json
{ "api_key": "<token>", "telemetry_endpoint": "<host>:4317" }
```

```bash
aws secretsmanager create-secret \
  --name /<org>/<app>/prod/otel \
  --secret-string file://secret.json \
  --region us-east-1
```

### 2. Create the workload account role

This role trusts your cluster's OIDC provider, and only the ESO service account. This is where the service account restriction lives.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Federated": "arn:aws:iam::<workload-account-id>:oidc-provider/<oidc-provider>" },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "<oidc-provider>:sub": "system:serviceaccount:external-secrets:external-secrets-sa",
        "<oidc-provider>:aud": "sts.amazonaws.com"
      }
    }
  }]
}
```

Its only permission is to assume the central role:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": "sts:AssumeRole",
    "Resource": "arn:aws:iam::<central-account-id>:role/<central-role>"
  }]
}
```

### 3. Create the central account role

It trusts the workload role. It cannot check the Kubernetes service account, because that information doesn't carry through the second hop.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "AWS": "arn:aws:iam::<workload-account-id>:role/<workload-role>" },
    "Action": "sts:AssumeRole"
  }]
}
```

It can read one secret:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"],
    "Resource": "arn:aws:secretsmanager:us-east-1:<central-account-id>:secret:/<org>/<app>/prod/otel-*"
  }]
}
```

If the secret uses a customer-managed KMS key, this role also needs `kms:Decrypt` on that key.

### 4. Install ESO with the role attached

```bash
helm repo add external-secrets https://charts.external-secrets.io
helm upgrade --install external-secrets external-secrets/external-secrets \
  -n external-secrets --create-namespace \
  --set serviceAccount.name=external-secrets-sa \
  --set-string 'serviceAccount.annotations.eks\.amazonaws\.com/role-arn=arn:aws:iam::<workload-account-id>:role/<workload-role>'
```

### 5. Tell ESO where to look and what to fetch

Save as `external-secret.yaml`. The `conditions` block stops other namespaces from using this store.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: observability-system
---
apiVersion: external-secrets.io/v1
kind: ClusterSecretStore
metadata:
  name: asm-store-prod
spec:
  conditions:
    - namespaces: [observability-system]
  provider:
    aws:
      service: SecretsManager
      region: us-east-1
      role: arn:aws:iam::<central-account-id>:role/<central-role>
      auth:
        jwt:
          serviceAccountRef:
            name: external-secrets-sa
            namespace: external-secrets
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: otel-collector-auth-sync
  namespace: observability-system
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: asm-store-prod
    kind: ClusterSecretStore
  target:
    name: otel-collector-auth
    creationPolicy: Owner
  data:
    - secretKey: OTEL_BEARER_TOKEN
      remoteRef:
        key: /<org>/<app>/prod/otel
        property: api_key
    - secretKey: OTEL_ENDPOINT
      remoteRef:
        key: /<org>/<app>/prod/otel
        property: telemetry_endpoint
```

### 6. Run the Collector and send data to two places

Sending to both the old and new backend (dual-shipping) lets you compare them before switching the old one off.

Save as `collector.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: otel-collector-config
  namespace: observability-system
data:
  config.yaml: |
    receivers:
      otlp:
        protocols:
          grpc:
            endpoint: 0.0.0.0:4317
          http:
            endpoint: 0.0.0.0:4318
    processors:
      memory_limiter:
        check_interval: 1s
        limit_percentage: 80
        spike_limit_percentage: 20
      batch: {}
    exporters:
      debug: {}
      otlp/new:
        endpoint: ${env:OTEL_ENDPOINT}
        headers:
          Authorization: Bearer ${env:OTEL_BEARER_TOKEN}
      otlp/legacy:
        endpoint: <legacy-gateway-host>:4317
        # Add TLS settings to match your legacy gateway
    service:
      pipelines:
        traces:
          receivers: [otlp]
          processors: [memory_limiter, batch]
          exporters: [debug, otlp/new, otlp/legacy]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: otel-collector
  namespace: observability-system
spec:
  replicas: 1
  selector:
    matchLabels: { app: otel-collector }
  template:
    metadata:
      labels: { app: otel-collector }
    spec:
      automountServiceAccountToken: false
      containers:
        - name: collector
          image: otel/opentelemetry-collector-contrib:<version>
          args: ["--config=/etc/otel/config.yaml"]
          envFrom:
            - secretRef:
                name: otel-collector-auth
          resources:
            limits: { memory: 512Mi }
          volumeMounts:
            - name: config
              mountPath: /etc/otel
      volumes:
        - name: config
          configMap:
            name: otel-collector-config
```

This handles traces only. Add `metrics` and `logs` pipelines the same way. In production you would likely add `k8sattributes` (needs RBAC and a service account token) and a `transform` processor to redact sensitive data.

## Try it end to end

```bash
kubectl apply -f external-secret.yaml
kubectl wait --for=condition=Ready externalsecret/otel-collector-auth-sync \
  -n observability-system --timeout=60s
kubectl apply -f collector.yaml
kubectl rollout status deploy/otel-collector -n observability-system
kubectl port-forward -n observability-system deploy/otel-collector 4318:4318
```

In a second terminal, send one test span:

```bash
NOW=$(date +%s)
curl -i http://localhost:4318/v1/traces \
  -H 'Content-Type: application/json' \
  -d '{"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"smoke-test"}}]},"scopeSpans":[{"spans":[{"traceId":"5b8efff798038103d269b633813fc60c","spanId":"eee19b7ec3c1b174","name":"hello","kind":1,"startTimeUnixNano":"'"$NOW"'000000000","endTimeUnixNano":"'"$NOW"'500000000"}]}]}]}'
```

You should get HTTP 200, see one span reported by the debug exporter in `kubectl logs`, and find the `smoke-test` service in both backends. A 200 alone only means the Collector accepted the span, so check the logs for export errors.

## What happens when the token rotates

ESO picks up the new value within `refreshInterval` and updates the Kubernetes `Secret`. The running Collector does not see it, because environment variables are read only when the container starts.

```mermaid
flowchart TD
  A["Token rotated in Secrets Manager"] --> B["ESO updates the Kubernetes Secret"]
  B --> C{"How does the app read it?"}
  C -- "Environment variable" --> D["Restart the pod"]
  C -- "Mounted file" --> E{"Does the app reload files?"}
  E -- "Yes" --> F["No restart needed"]
  E -- "No" --> D
```

To restart by hand:

```bash
kubectl rollout restart deploy/otel-collector -n observability-system
```

A tool such as Stakater Reloader can do this automatically. Keep the old token valid long enough to cover the refresh and restart.

## What this protects, and what it doesn't

- A compromised Collector exposes its token and endpoint. To stop it reaching the node's AWS role too, block pod access to the instance metadata service.
- ESO becomes a sensitive component. Limit who can change it and who can create `ExternalSecret` resources.
- Anyone who can read `Secret` objects in the namespace can read the token, so check your RBAC.
- If Secrets Manager is unavailable, the existing Kubernetes `Secret` stays in place. Alert on failed syncs so this doesn't go unnoticed.

## Troubleshooting

| Error or symptom | Likely cause | What to check |
|---|---|---|
| `AccessDenied` on `AssumeRoleWithWebIdentity` | Workload role trust policy mismatch | OIDC provider, `sub`, `aud`, service account annotation |
| `AccessDenied` on `AssumeRole` | One side of the second hop is missing | Workload role permission and central role trust policy |
| `AccessDenied` on `GetSecretValue` | Central role permission or KMS | Secret ARN, `kms:Decrypt` |
| `no matches for kind "ExternalSecret"` | CRDs missing or API version mismatch | `kubectl api-resources \| grep external-secrets` |
| `SecretSyncedError` | Wrong path, property or permissions | `kubectl describe externalsecret` |
| Pod stuck in `CreateContainerConfigError` | The `Secret` doesn't exist yet | ESO sync status |
| 401 or `Unauthenticated` from the backend | Old or wrong token | Secret value, then restart the pod |

## Wrapping up

The idea to take away is that the app and the permission to fetch its secret don't need to live together. You declare what you need in Git, one controller fetches it, and the app reads an ordinary Kubernetes `Secret`. Once that works for one token, adding the next is mostly another `ExternalSecret` and one more line in the central role's policy.

<!-- Author: a short note on why your team chose ESO, or what broke the first time, would fit well here. -->