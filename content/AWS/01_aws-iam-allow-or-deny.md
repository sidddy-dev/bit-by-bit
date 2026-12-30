---
title: "AWS IAM: why was that request denied?"
date: 2026-12-29
---

# AWS IAM: why was that request denied?

Your pipeline fails with `AccessDenied`, and the policy attached to its role looks right. Which of the several places that can say no actually said it?

The short answer: every request starts as denied, an explicit `Deny` anywhere that applies ends the matter, and otherwise something has to allow it. Once you know which policies are in play, you can check them one at a time.

## The pieces involved

Every request asks who (principal) wants to do what (action) to which thing (resource), under what conditions.

```mermaid
flowchart LR
    CI["CI job"] -- "signed identity token" --> STS["STS"]
    TP["Trust policy<br/>who may assume"] --> STS
    STS -- "temporary credentials" --> CI
    CI -- "request" --> IAM["Policy evaluation"]
    PP["Permissions policy"] --> IAM
    G["SCPs and boundaries"] --> IAM
    RP["Resource policy, such as a bucket policy"] --> IAM
    IAM --> S3["S3"]
```

## How AWS decides

Think of an office badge system. No door opens unless a rule lets you in, and a ban beats any permission.

```mermaid
flowchart TD
    A["Request"] --> B{"Explicit Deny applies?"}
    B -- Yes --> N["Denied"]
    B -- No --> C{"Guardrails leave room for it?"}
    C -- No --> N
    C -- Yes --> D{"Something allows it?"}
    D -- No --> N
    D -- Yes --> Y["Allowed"]
```

This is simplified, but it is enough for most debugging. Guardrails such as service control policies (SCPs, organisation-wide limits) and permissions boundaries (a cap on one user or role) restrict what can be allowed. They never grant access by themselves.

## Write a policy for one job

A CI job needs to read build artifacts. This works, but a compromised job could read, overwrite or delete anything in any bucket the guardrails permit:

```json
{
  "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": "s3:*", "Resource": "*" }]
}
```

This gives it what it needs:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::example-artifacts",
      "Condition": { "StringLike": { "s3:prefix": "api-service/*" } }
    },
    {
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::example-artifacts/api-service/*"
    }
  ]
}
```

Note the two ARNs. `ListBucket` acts on the bucket and `GetObject` acts on objects inside it. Mixing them up is a classic cause of `AccessDenied`.

What this means in practice, with a same-account bucket, no bucket policy, default SSE-S3 encryption and no guardrail in the way:

- `aws s3 cp s3://example-artifacts/api-service/build.zip .` succeeds.
- `aws s3 ls s3://example-artifacts/api-service/` succeeds.
- `aws s3 ls s3://example-artifacts/` fails, because the empty prefix doesn't match `api-service/*`.

If the bucket moves to another account, the role's policy is no longer enough. The bucket policy over there must allow the role too.

## Use a role instead of a stored key

A role is an identity with no permanent password or key. You assume it, and STS hands you temporary credentials that expire. It is a visitor pass instead of a copy of the office key.

A role has two separate policies. The trust policy says who may assume it. The permissions policy says what it can do once assumed.

Storing an IAM user's `AWS_ACCESS_KEY_ID` and secret in GitHub is the thing to avoid: they keep working after a leak until someone rotates or deletes them. With OIDC, GitHub proves the job's identity with a signed token.

```mermaid
sequenceDiagram
    participant J as GitHub Actions job
    participant G as GitHub OIDC
    participant S as AWS STS
    participant B as S3
    J->>G: request identity token
    G-->>J: signed token with aud and sub
    J->>S: AssumeRoleWithWebIdentity
    S->>S: check trust policy
    S-->>J: temporary credentials
    J->>B: GetObject
    B-->>J: object, or AccessDenied
```

OIDC alone isn't enough. A trust condition like this lets every repository and branch in the organisation in:

```json
"StringLike": { "token.actions.githubusercontent.com:sub": "repo:example-org/*" }
```

Name one repository and one branch:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "repo:example-org/api-service:ref:refs/heads/main"
      }
    }
  }]
}
```

The workflow needs permission to request the token:

```yaml
permissions:
  id-token: write
  contents: read

steps:
  - uses: aws-actions/configure-aws-credentials@v4
    with:
      role-to-assume: arn:aws:iam::111122223333:role/<ci-role>
      aws-region: <region>
  - run: aws s3 cp s3://example-artifacts/api-service/build.zip .
```

Check the subject format for your repository. On github.com, repositories created after July 15, 2026 include owner and repository IDs, such as `repo:octo-org@123456/octo-repo@456789:ref:refs/heads/main`. Renames and transfers after that date move to the new format too. Older repositories keep the one above unless they opt in. See [GitHub's announcement](https://github.blog/changelog/2026-04-23-immutable-subject-claims-for-github-actions-oidc-tokens/).

Three failures worth recognising:

- A run from `feature/login` fails when assuming the role, before it ever reaches S3.
- Adding `environment: production` to the job changes `sub` to end in `environment:production` instead of the branch, so it fails even on `main`. Update the trust policy, and restrict which branches can deploy to that environment.
- If the role is assumed and `GetObject` is then denied, the trust policy has done its job. Look at the permissions policy, the bucket policy and the guardrails.

## Test your policy

The IAM policy simulator creates no resources, changes nothing and costs nothing. You need AWS CLI v2, a sandbox or non-production account you are allowed to use, and `iam:SimulateCustomPolicy`.

Save the narrow policy above as `ci-policy.json` and try one case:

```bash
aws iam simulate-custom-policy \
  --policy-input-list file://ci-policy.json \
  --action-names s3:GetObject \
  --resource-arns arn:aws:s3:::example-artifacts/api-service/build.zip \
  --query 'EvaluationResults[0].EvalDecision' --output text
```

It should print `allowed`. Write down what you expect for the other cases, then save this as `check-policy.sh`:

```bash
#!/usr/bin/env bash
set -u
bucket=arn:aws:s3:::example-artifacts
failed=0

check() { # name expected action resource [extra args]
  local name=$1 expected=$2 action=$3 resource=$4 got
  shift 4
  got=$(aws iam simulate-custom-policy \
    --policy-input-list file://ci-policy.json \
    --action-names "$action" --resource-arns "$resource" \
    --query 'EvaluationResults[0].EvalDecision' --output text "$@") || got=error
  case "$got" in implicitDeny|explicitDeny) got=denied ;; esac
  if [ "$got" = "$expected" ]; then
    echo "PASS $name"
  else
    echo "FAIL $name (expected $expected, got $got)"
    failed=1
  fi
}

prefix() {
  printf '[{"ContextKeyName":"s3:prefix","ContextKeyValues":["%s"],"ContextKeyType":"string"}]' "$1"
}

check "download own"   allowed s3:GetObject  "$bucket/api-service/build.zip"
check "download other" denied  s3:GetObject  "$bucket/billing-service/build.zip"
check "upload own"     denied  s3:PutObject  "$bucket/api-service/build.zip"
check "list own"       allowed s3:ListBucket "$bucket" --context-entries "$(prefix api-service/)"
check "list root"      denied  s3:ListBucket "$bucket" --context-entries "$(prefix '')"

exit $failed
```

Run `bash check-policy.sh`. You should see five `PASS` lines.

Now break it. Change the `GetObject` resource to the bucket ARN and run again: "download own" should fail. Restore it, then block a folder without removing the existing `Allow`, by adding this statement:

```json
{
  "Effect": "Deny",
  "Action": "s3:GetObject",
  "Resource": "arn:aws:s3:::example-artifacts/api-service/secrets/*"
}
```

Add a case to the script, above `exit`:

```bash
check "secrets blocked" denied s3:GetObject "$bucket/api-service/secrets/db.txt"
```

This tests the permissions policy only, not the trust policy.

## When a guardrail blocks your own automation

A platform service created and updated IAM roles for applications. Then new apps and preview environments stopped becoming ready, permission changes failed, and deployments timed out waiting. The logs filled with this:

```
api error AccessDenied: User: arn:aws:sts::<account>:assumed-role/<provisioner-role>/…
is not authorized to perform: iam:CreateRole on resource: arn:aws:iam::<account>:role/<app>/<role>
with an explicit deny in a service control policy
```

The error names the kind of policy that denied the call. An organisation-wide SCP explicitly denied role creation and permission changes, including for the legitimate provisioner. No `Allow` inside the account can override that.

Temporary exception windows were used at times, and later the provisioner was given a standing exemption, limited to the cluster's source addresses. For a few hours one evening many stuck requests had succeeded before failing again, and why was never established in the material I have. Some other automation was still reporting blocks after the fix.

A simplified version of the proposed exemption looks like this. It is not necessarily what was applied.

```json
{
  "Effect": "Deny",
  "Action": ["iam:CreateRole", "iam:PutRolePolicy"],
  "Resource": "*",
  "Condition": {
    "ArnLike":      { "aws:PrincipalArn": "arn:aws:iam::*:role/platform/provisioner" },
    "NotIpAddress": { "aws:SourceIp": "203.0.113.10/32" }
  }
}
```

It reads as "deny the provisioner unless it calls from a known address". Both conditions must match for the deny to apply. It is only one piece: the general block on everyone else has to exempt the provisioner, and a real one would cover more IAM write actions than these two.

There is a catch. If a request has no `aws:SourceIp`, as happens when it goes through a VPC endpoint, `NotIpAddress` matches and the provisioner is denied. Find out which network path your automation uses before relying on this.

Before rolling out a deny like this:

- List the automation that needs IAM write access.
- Try the SCP on a test organisational unit.
- Alert on spikes in `AccessDenied`.
- Have a time-limited exception process with a named owner.

## Troubleshooting

Start with who is calling, then pin down the exact action and resource.

```bash
aws sts get-caller-identity
```

An "explicit deny" means finding the statement that blocks you; adding permissions won't help. A missing allow means finding where the permission should have come from.

| Error or symptom | Likely cause | What to check |
|---|---|---|
| Not authorized to perform `sts:AssumeRoleWithWebIdentity` | Trust policy doesn't match | `sub`, `aud`, branch, environment |
| `AccessDenied` on list | Wrong resource ARN or prefix | Bucket ARN, `s3:prefix` |
| `AccessDenied` on get | Wrong object ARN, or a deny elsewhere | Object ARN, bucket policy, guardrails |
| Explicit deny in a service control policy | Organisation guardrail | The SCP and its conditions |
| Works in one account, not another | Bucket or KMS key policy, or different guardrails | Compare each policy layer |

Cross-account reads of objects encrypted with a customer-managed KMS key need permission in more places. The role's account must allow `s3:GetObject` and `kms:Decrypt`. The bucket's account must allow the read in the bucket policy and the decrypt in the key policy. Guardrails on either side can still block it.

Two related problems are worth knowing. When a third-party vendor assumes a role in your account, require an `sts:ExternalId` so another of their customers can't trick them into using yours (the confused deputy problem). If a role's temporary credentials leak, you can deny sessions issued before a given time with an `aws:TokenIssueTime` condition, which leaves new sessions working. Close the leak first, or the new ones leak too.

## Closing

Read the whole error message. Then work out who was calling, what they asked for, and which policy layer had the final word.