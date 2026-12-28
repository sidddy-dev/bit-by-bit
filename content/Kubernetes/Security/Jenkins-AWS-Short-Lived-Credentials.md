---
title: Moving Jenkins agents on Kubernetes off AWS access keys
date: 2026-12-24
---

Your Jenkins agents run on Kubernetes and reach AWS with an IAM user's access key, kept in a secrets manager. The secrets manager protects the key at rest, but every job that reads it holds a credential that works from anywhere until someone turns it off. After a compromise, rotating means minting another long-lived key and delivering it through the same pipeline you no longer trust.

The short answer is to stop issuing keys. Each agent pod gets a Kubernetes service account, the service account maps to an IAM role, and AWS hands the pod temporary credentials. On EKS you do that with EKS Pod Identity or with IAM roles for service accounts (IRSA).

This is a good place to add your own trigger for the migration.

This post assumes the agents run on EKS. Account IDs, cluster names, buckets and ARNs are placeholders.

## If a key is already exposed

Contain it before you migrate anything. Deactivate rather than delete, so you keep the record.

```bash
aws iam update-access-key --user-name ci-jenkins \
  --access-key-id <ACCESS_KEY_ID> --status Inactive
```

That is not the whole job. Temporary sessions already created with the key can outlive it. Attach an explicit deny to the user to cut off `GetSessionToken` sessions, and for each role the key assumed, use "Revoke active sessions" in IAM, which denies sessions issued before now. Then search CloudTrail for users, keys, roles and trust policy changes you did not make.

## The pieces

```mermaid
flowchart LR
    subgraph CI account
        J[Jenkins controller] -->|creates pod| P[Agent pod with service account]
        A[Pod Identity Agent] 
        P --> A
        A --> E[EKS Auth API]
        R[CI job role]
        E --> R
    end
    subgraph Workload account
        T[Deploy role]
        S[(S3, ECR, EKS)]
    end
    R -->|assume role| T
    T --> S
```

## Pod Identity or IRSA

| Your situation | Use |
|---|---|
| Linux EC2 nodes on EKS | Pod Identity |
| Fargate or Windows agents | IRSA |
| Self-managed Kubernetes, EKS Anywhere, Outposts | IRSA or another OIDC setup. Pod Identity is not available |
| Many clusters sharing the same roles | Pod Identity, since the trust policy does not name each cluster's OIDC issuer |

The first three rows follow the [Pod Identity restrictions](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html). You can run both in one cluster.

## Trust with Pod Identity

Install the agent add-on (EKS Auto Mode already includes it).

```bash
aws eks create-addon --cluster-name ci-cluster --addon-name eks-pod-identity-agent
```

The role trusts the EKS service. The conditions use the session tags EKS adds, so this role works only for one service account in one cluster.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Service": "pods.eks.amazonaws.com" },
    "Action": ["sts:AssumeRole", "sts:TagSession"],
    "Condition": {
      "StringEquals": {
        "aws:RequestTag/eks-cluster-arn": "arn:aws:eks:ap-south-1:111122223333:cluster/ci-cluster",
        "aws:RequestTag/kubernetes-namespace": "ci-build",
        "aws:RequestTag/kubernetes-service-account": "build-orders"
      }
    }
  }]
}
```

Then bind the service account to the role.

```bash
kubectl create namespace ci-build
kubectl create serviceaccount build-orders -n ci-build

aws eks create-pod-identity-association --cluster-name ci-cluster \
  --namespace ci-build --service-account build-orders \
  --role-arn arn:aws:iam::111122223333:role/ci/build-orders
```

Whoever can create associations and pass roles can decide which pod gets which role. Limit `eks:CreatePodIdentityAssociation` and `iam:PassRole` to your infrastructure pipeline.

## Trust with IRSA

IRSA uses your cluster's OIDC issuer. Register it once per cluster as an IAM identity provider.

```bash
eksctl utils associate-iam-oidc-provider --cluster ci-cluster --approve
```

The trust policy must pin both the audience and the subject.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::111122223333:oidc-provider/oidc.eks.ap-south-1.amazonaws.com/id/EXAMPLE"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "oidc.eks.ap-south-1.amazonaws.com/id/EXAMPLE:aud": "sts.amazonaws.com",
        "oidc.eks.ap-south-1.amazonaws.com/id/EXAMPLE:sub": "system:serviceaccount:ci-build:build-orders"
      }
    }
  }]
}
```

```bash
kubectl annotate serviceaccount build-orders -n ci-build \
  eks.amazonaws.com/role-arn=arn:aws:iam::111122223333:role/ci/build-orders
```

Without the `sub` condition, any service account in the cluster can assume the role. A wildcard such as `system:serviceaccount:ci-*:*` is nearly as broad.

## Using it from a pipeline

```groovy
pipeline {
  agent {
    kubernetes {
      namespace 'ci-build'
      defaultContainer 'aws'
      yaml '''
        apiVersion: v1
        kind: Pod
        spec:
          serviceAccountName: build-orders
          containers:
            - name: aws
              image: public.ecr.aws/aws-cli/aws-cli:latest
              command: ["sleep"]
              args: ["infinity"]
      '''
    }
  }
  stages {
    stage('who am I') {
      steps { sh 'aws sts get-caller-identity' }
    }
  }
}
```

Pin the image by digest in real use. The ARN in the output should be an assumed role, not `user/ci-jenkins`.

Old credentials are the usual trap. Keys in environment variables, which is what `withCredentials` sets, take priority over the pod's role, so the job keeps passing while still using the key. A credentials file in the image can do the same. Older SDKs may not know about Pod Identity at all, so check the versions inside your build images.

```groovy
// Wrong: the key wins, and the migration looks finished when it is not
withCredentials([[$class: 'AmazonWebServicesCredentialsBinding', credentialsId: 'aws-ci']]) {
  sh 'aws s3 cp app.tar.gz s3://example-artifacts/orders/'
}

// Right: no credential handling in the job
sh 'aws s3 cp app.tar.gz s3://example-artifacts/orders/'
```

## Least privilege per job

One role for all of Jenkins just recreates the shared user. Make a role per job type and environment: build, publish, deploy to staging, deploy to production.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:PutObject", "s3:GetObject"],
    "Resource": "arn:aws:s3:::example-artifacts/orders/*"
  }]
}
```

To write this from evidence, look at what the old user actually did in CloudTrail, or use IAM Access Analyzer policy generation, then trim.

Per-job roles only help if a job cannot pick another job's service account. A Jenkinsfile can supply its own pod YAML, so anyone who can change a pipeline may be able to name any service account in the namespace it runs in. So:

- Put different trust levels in different namespaces, and do not let low-trust jobs schedule into the production deploy namespace.
- Restrict which Jenkins folders can use which Kubernetes cloud or namespace, and test the restriction by trying to break it.
- Consider a separate controller for production deploys.
- Never run untrusted pull request builds where a privileged service account is reachable.
- Stop pods from reaching the node's role: require IMDSv2 with a hop limit of 1, and avoid `hostNetwork`.

All containers in an agent pod should be considered to share the role, so do not add a sidecar you would not trust with it.

## Cross-account access

Keep CI in its own account. The CI role may only assume named roles in workload accounts.

With Pod Identity, you can set a [target role on the association](https://aws.amazon.com/blogs/containers/amazon-eks-pod-identity-streamlines-cross-account-access/), and the pod receives credentials for that role directly.

```bash
aws eks create-pod-identity-association --cluster-name ci-cluster \
  --namespace ci-prod --service-account deploy-orders \
  --role-arn arn:aws:iam::111122223333:role/ci/deploy-orders-source \
  --target-role-arn arn:aws:iam::444455556666:role/deploy-orders
```

The source role needs `sts:AssumeRole` and `sts:TagSession` on the target. The target role trusts the source role, with the external ID that EKS returns when you create the association.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "AWS": "arn:aws:iam::111122223333:role/ci/deploy-orders-source" },
    "Action": ["sts:AssumeRole", "sts:TagSession"],
    "Condition": {
      "StringEquals": {
        "sts:ExternalId": "ap-south-1/111122223333/ci-cluster/ci-prod/deploy-orders"
      }
    }
  }]
}
```

With IRSA you have two choices. Assume the target role from the first role, which limits that second session to one hour. Or register the cluster's OIDC provider in the workload account and let the pod assume a role there directly.

Pod Identity session tags are transitive, so a target account can write conditions on `aws:PrincipalTag/kubernetes-namespace`.

## SCPs and permission boundaries

Neither one grants anything. An SCP caps what principals in a member account can do. A permissions boundary caps what one role can do. For a normal identity-based permission, the request needs an allow from the role's policy and must also fit inside the boundary, the SCPs and any session policy. An explicit deny anywhere wins.

```mermaid
flowchart TD
    Q[Request from a CI role session] --> D{Explicit deny anywhere?}
    D -->|Yes| X[Denied]
    D -->|No| S{Allowed by SCPs of this account?}
    S -->|No| X
    S -->|Yes| R{Resource policy names this session ARN?}
    R -->|Yes| OK[Allowed, same account]
    R -->|No| B{Within boundary and session policy?}
    B -->|No| X
    B -->|Yes| I{Allowed by identity or role resource policy?}
    I -->|Yes| OK
    I -->|No| X
```

The chart is simplified, and it covers requests within one account. Across accounts, both sides must allow. Resource control policies, if you use them, add another limit on the resource side.

The branch that surprises people: in the same account, a resource policy that [grants to a role session ARN](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html) is not limited by an implicit deny in the boundary. A grant to the role ARN is.

Other things to know:

- [SCPs do not apply](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html) to the management account or to service-linked roles. Keep CI out of the management account.
- A cross-account call is checked against the source account's SCPs for `sts:AssumeRole`, and against the target account's SCPs for what the target role then does.
- A region-deny SCP, or one that blocks `sts:TagSession`, can break this setup in ways that look like a trust policy problem.

Use a boundary so that whoever creates CI roles cannot create more powerful ones.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["iam:CreateRole", "iam:PutRolePolicy", "iam:AttachRolePolicy"],
    "Resource": "arn:aws:iam::111122223333:role/ci/*",
    "Condition": {
      "StringEquals": {
        "iam:PermissionsBoundary": "arn:aws:iam::111122223333:policy/ci-boundary"
      }
    }
  }]
}
```

The role creator also needs to be denied from editing or removing the boundary policy, and from changing trust policies freely.

## Find the remaining static keys

Start with the IAM credential report in every account, including root.

```bash
aws iam generate-credential-report
aws iam get-credential-report --query Content --output text | base64 --decode > 111122223333.csv
```

The first command starts generation, so repeat the second if the report is not ready. The script below turns one or more reports into a list to work through.

The report tells you a key exists and when it was last used, not every place that uses it. For that, query CloudTrail by key ID, which shows source addresses and user agents. `lookup-events` covers the last 90 days of management events in one region, so use your trail or CloudTrail Lake for more.

```bash
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=AccessKeyId,AttributeValue=<ACCESS_KEY_ID> \
  --max-results 50
```

Also search Jenkins credentials, Kubernetes secrets, your secrets manager, repositories and their history, container images and machine images.

## Retire them

```mermaid
flowchart TD
    K[Active key] --> C{Compromised?}
    C -->|Yes| N[Deactivate now, then repair what breaks]
    C -->|No| U{Used recently?}
    U -->|Yes| M[Find the caller and move it to a role]
    M --> I[Deactivate]
    U -->|No| I
    I --> W{Anything fail during the wait?}
    W -->|Yes| F[Reactivate briefly, fix the caller]
    F --> M
    W -->|No| Z[Delete key, then the user if unused]
```

Wait at least as long as your least frequent job. A quarterly task will not show up in a one week test.

Some callers cannot use a pod role. Servers outside AWS can use IAM Roles Anywhere, external CI services can usually federate with OIDC, and vendors should assume a role with an external ID. Write down any exception with an owner and an end date.

Then stop new keys from appearing, with an SCP on the member accounts.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Deny",
    "Action": ["iam:CreateAccessKey", "iam:CreateUser"],
    "Resource": "*",
    "Condition": {
      "ArnNotLike": { "aws:PrincipalArn": "arn:aws:iam::*:role/break-glass-admin" }
    }
  }]
}
```

Protect that exception role carefully, since it is now the way around the rule.

## Run the inventory yourself

This needs only Python. Without arguments it uses made-up sample data, so you can try it with no AWS account. Save it as `key_inventory.py`.

```python
"""List IAM access keys from one or more credential report CSV files."""
import csv, io, sys
from datetime import datetime, timezone

SAMPLE = """user,arn,access_key_1_active,access_key_1_last_rotated,access_key_1_last_used_date,access_key_2_active,access_key_2_last_rotated,access_key_2_last_used_date
<root_account>,arn:aws:iam::111122223333:root,true,2021-03-01T00:00:00+00:00,N/A,false,N/A,N/A
ci-jenkins,arn:aws:iam::111122223333:user/ci-jenkins,true,2024-01-10T00:00:00+00:00,2026-12-27T10:00:00+00:00,true,2023-06-01T00:00:00+00:00,2025-02-01T00:00:00+00:00
old-backup,arn:aws:iam::111122223333:user/old-backup,false,2022-05-05T00:00:00+00:00,2023-01-01T00:00:00+00:00,false,N/A,N/A
"""

def days_since(value, now):
    if value in ("N/A", "no_information", ""):
        return None
    return (now - datetime.fromisoformat(value.replace("Z", "+00:00"))).days

def action(user, idle):
    if user == "<root_account>":
        return "remove root key"
    if idle is None or idle > 90:
        return "deactivate and watch"
    return "find caller, migrate"

def keys(handle, now):
    for row in csv.DictReader(handle):
        for n in ("1", "2"):
            if row[f"access_key_{n}_active"] != "true":
                continue
            idle = days_since(row[f"access_key_{n}_last_used_date"], now)
            age = days_since(row[f"access_key_{n}_last_rotated"], now)
            account = row["arn"].split(":")[4]
            yield account, row["user"], n, age, idle, action(row["user"], idle)

def main(paths):
    # A fixed date for the sample keeps its output repeatable.
    now = datetime.now(timezone.utc) if paths else datetime(2026, 12, 28, tzinfo=timezone.utc)
    sources = [open(p, newline="") for p in paths] or [io.StringIO(SAMPLE)]
    print(f"{'account':<14}{'user':<16}{'key':<5}{'age_d':>6}{'idle_d':>8}  action")
    for source in sources:
        with source:
            for account, user, n, age, idle, todo in keys(source, now):
                shown = "never" if idle is None else idle
                print(f"{account:<14}{user:<16}{n:<5}{str(age):>6}{str(shown):>8}  {todo}")

if __name__ == "__main__":
    main(sys.argv[1:])
```

```bash
python3 key_inventory.py                      # sample data
python3 key_inventory.py 111122223333.csv     # your reports
```

Expected result for the sample data, tested on Python 3.13:

```text
account       user            key   age_d  idle_d  action
111122223333  <root_account>  1      2128   never  remove root key
111122223333  ci-jenkins      1      1083       0  find caller, migrate
111122223333  ci-jenkins      2      1306     695  deactivate and watch
```

For an end to end check of the migration itself, run the pipeline above for one low-risk job. Confirm that the caller ARN is the new role, that the artifact upload works, that an upload to another team's prefix is denied, and that CloudTrail shows no further use of the old key by that job.

## Troubleshooting

| Error | Likely cause | What to check |
|---|---|---|
| Caller is still the IAM user | Static credentials take priority | Environment variables, credentials files, `withCredentials` blocks |
| Caller is the node role | No association or annotation, old SDK, or pod created before the change | Restart the pod, check the service account and SDK version |
| `Unable to locate credentials` | Agent not running, or IMDS blocked and nothing else configured | Agent pods on the node, injected environment variables |
| `AccessDenied` on `AssumeRoleWithWebIdentity` | `sub`, `aud` or issuer mismatch | Namespace and service account spelling, OIDC provider ARN |
| `AccessDenied` on the target role | Missing `sts:TagSession`, wrong external ID, or an SCP | Both trust policies and both accounts' SCPs |
| `PackedPolicyTooLarge` | Session tags and policies exceed the size limit | Fewer session policies, or disable session tags and adjust conditions that use them |
| Allowed by the role policy but still denied | Boundary, SCP, session policy or explicit deny | The policy type named in the error message |

## Closing

Move one job first, the boring one, and use it to shake out SDK versions and leftover environment variables. After that the work is repetitive: a service account, a role, a narrow policy, and one fewer key. The migration is finished when the credential report shows none left, or only the exceptions you wrote down.