---
title: How kubectl logs in to EKS without a password
date: 2026-12-23
---

When you run `kubectl get pods` against an EKS cluster, nothing asks you for a username or password. EKS still knows exactly who you are. This post walks through how that works, and you can follow along from your own terminal.

In brief, every request carries a short-lived token that proves your AWS identity. kubectl can't create that token, so it asks the AWS CLI to do it.

## The pieces involved

```mermaid
flowchart LR
    subgraph laptop["Your machine"]
        K[kubectl]
        CFG[("~/.kube/config")]
        CLI[AWS CLI]
        CRED[("AWS credentials")]
    end

    subgraph aws["AWS"]
        API["EKS API server"]
        STS["AWS STS"]
        AUTHZ["Access entries,<br/>aws-auth, RBAC"]
    end

    K -->|1. read config| CFG
    K -->|2. run get-token| CLI
    CLI -->|3. sign with| CRED
    CLI -->|4. return token| K
    K -->|5. request with token| API
    API -->|6. who is this?| STS
    STS -->|7. IAM identity| API
    API -->|8. allowed?| AUTHZ
    API -->|9. pod list| K
```

STS is the AWS Security Token Service. It handles temporary credentials and identity checks, and here it acts as the ID verifier for EKS.

## It starts in your kubeconfig

This command sets up your kubeconfig:

```bash
aws eks update-kubeconfig --region us-east-1 --name my-cluster
```

Open `~/.kube/config` and you'll find a user entry like this:

```yaml
users:
- name: arn:aws:eks:us-east-1:111122223333:cluster/my-cluster
  user:
    exec:
      apiVersion: client.authentication.k8s.io/v1beta1
      command: aws
      args: ["eks", "get-token", "--cluster-name", "my-cluster", "--region", "us-east-1"]
```

The `exec` block tells kubectl to run this command and use whatever token it prints.

## What's inside the token

You can generate one yourself:

```bash
TOKEN=$(aws eks get-token --region us-east-1 --cluster-name my-cluster \
  --query status.token --output text)
```

It looks like random text starting with `k8s-aws-v1.`, but the rest is only a URL encoded in base64. Decode it:

```bash
python3 -c 'import base64,sys; t=sys.argv[1].split(".",1)[1]; print(base64.urlsafe_b64decode(t+"="*(-len(t)%4)).decode())' "$TOKEN"
```

You'll get something like this. I've masked the sensitive values and put each parameter on its own line.

```text
https://sts.us-east-1.amazonaws.com/
  ?Action=GetCallerIdentity
  &Version=2011-06-15
  &X-Amz-Algorithm=AWS4-HMAC-SHA256
  &X-Amz-Credential=ASIAXXXXXXXXXXXXXXXX%2F20261223%2Fus-east-1%2Fsts%2Faws4_request
  &X-Amz-Date=20261223T082707Z
  &X-Amz-Expires=60
  &X-Amz-SignedHeaders=host%3Bx-k8s-aws-id
  &X-Amz-Security-Token=<REDACTED>
  &X-Amz-Signature=<REDACTED>
```

So the token is a pre-signed URL for the STS `GetCallerIdentity` call, which is AWS's way of asking "who am I?". Your access key ID is in there, along with a signature made with your secret key. The secret key itself is not.

The URL says it expires in 60 seconds, but EKS accepts the token for about 15 minutes. Until then, anyone holding it can act as you, so don't paste a real one into a ticket, chat or blog post.

## How EKS checks it

EKS doesn't have your secret key, so it can't verify the signature on its own. Instead, it calls the URL inside your token and lets STS do the checking.

```mermaid
sequenceDiagram
    autonumber
    participant K as kubectl
    participant C as AWS CLI
    participant E as EKS API server
    participant S as AWS STS

    K->>C: aws eks get-token
    C->>C: Sign GetCallerIdentity URL
    C-->>K: Token
    K->>E: GET pods with bearer token
    E->>E: Decode token into URL
    E->>S: Call URL with x-k8s-aws-id header
    S->>S: Recalculate and compare signature
    S-->>E: IAM ARN
    E->>E: Check permissions
    E-->>K: Pod list
```

STS reads the access key ID, finds the matching secret on the AWS side and recalculates the signature. If it matches and hasn't expired, STS replies with your IAM identity.

The cluster name is covered by the signature too. EKS sends it in the `x-k8s-aws-id` header, so a token made for one cluster fails on another.

## Knowing who you are isn't enough

At this point EKS knows your identity. It still has to decide what you're allowed to do.

```mermaid
flowchart LR
    T[Token] --> A{"Valid identity?"}
    A -->|No| U["401 Unauthorized"]
    A -->|Yes| M{"Has access to<br/>this cluster?"}
    M -->|No| U
    M -->|Yes| P{"Allowed to<br/>list pods?"}
    P -->|No| F["403 Forbidden"]
    P -->|Yes| OK["Pod list"]
```

EKS maps IAM identities to permissions through access entries. Older clusters use the `aws-auth` ConfigMap, which is now deprecated.

Say you want a `developer` role to have read-only access to the `default` namespace. With the cluster's authentication mode set to `API` or `API_AND_CONFIG_MAP`, run:

```bash
aws eks create-access-entry \
  --cluster-name my-cluster \
  --principal-arn arn:aws:iam::111122223333:role/developer

aws eks associate-access-policy \
  --cluster-name my-cluster \
  --principal-arn arn:aws:iam::111122223333:role/developer \
  --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSViewPolicy \
  --access-scope type=namespace,namespaces=default
```

The first command lets the role into the cluster. The second decides what it can do there.

## Try it by hand

The best way to understand this is to do kubectl's job yourself.

First, check which AWS identity you're using:

```bash
aws sts get-caller-identity
```

Next, generate a fresh token and decode it into a URL:

```bash
TOKEN=$(aws eks get-token --region us-east-1 --cluster-name my-cluster \
  --query status.token --output text)

URL=$(python3 -c 'import base64,sys; t=sys.argv[1].split(".",1)[1]; print(base64.urlsafe_b64decode(t+"="*(-len(t)%4)).decode())' "$TOKEN")
```

Now play the part of EKS and call STS. Do this within 60 seconds of the previous step.

```bash
curl -H "x-k8s-aws-id: my-cluster" "$URL"
```

The response contains your IAM ARN. Change the header to `other-cluster` and run it again, and STS rejects the signature.

Finally, call the Kubernetes API without kubectl:

```bash
ENDPOINT=$(aws eks describe-cluster --region us-east-1 --name my-cluster \
  --query cluster.endpoint --output text)

aws eks describe-cluster --region us-east-1 --name my-cluster \
  --query cluster.certificateAuthority.data --output text | base64 --decode > ca.crt

curl --cacert ca.crt -H "Authorization: Bearer $TOKEN" \
  "$ENDPOINT/api/v1/namespaces/default/pods"
```

You should get the pod list back as JSON, provided your machine can reach the cluster endpoint.

## When it doesn't work

| Error | Likely cause | What to check |
|---|---|---|
| `executable aws not found` | AWS CLI is missing or not in `PATH` | `aws --version` |
| `ExpiredToken` or expired SSO session | Your AWS credentials have expired | `aws sso login`, or refresh your credentials |
| `Unauthorized` | Wrong identity, or no access entry | `aws sts get-caller-identity` and `aws eks list-access-entries --cluster-name my-cluster` |
| `Forbidden` | You're recognised but lack permission | Access policy or RoleBinding |
| Connection timeout | The network can't reach the endpoint | VPN, security groups, endpoint access settings |

`kubectl auth whoami` shows who the cluster thinks you are, and `kubectl auth can-i list pods` tells you whether you have permission.

Once you see the token as a signed "who am I?" request, most EKS login problems get easier to narrow down. Check your identity first, then your permissions.