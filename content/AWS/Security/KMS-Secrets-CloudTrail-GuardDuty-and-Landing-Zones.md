---
title: "AWS cloud security: KMS, secrets, audit logs and landing zones"
date: 2026-12-29
tags: aws, security, kms, cloudtrail, interview
---

An access key has leaked. Can you tell what it was used for, stop it and be sure sensitive data stayed protected? If any answer is "I don't know", which control was missing?

The short answer: give out **short-lived, narrow** access, **encrypt** data with keys you control through KMS, keep secrets in a secrets service, record every API call with **CloudTrail**, detect threats with **GuardDuty** and use separate accounts with organisation-wide guardrails.

## Why it matters

Security questions appear in design and scenario rounds. Interviewers expect layers: prevent, detect and respond.

This builds on [IAM decisions](../01_aws-iam-allow-or-deny.md), [temporary credentials](../IAM/Jenkins-AWS-Short-Lived-Credentials.md) and [storage](../Storage/S3-EBS-EFS-and-Lifecycle.md).

## The pieces involved

| Service | Job |
|---|---|
| IAM and STS | Who may do what, with temporary credentials |
| KMS | Manage encryption keys and control their use |
| Secrets Manager | Store and rotate secrets |
| CloudTrail | Record API activity |
| GuardDuty | Detect suspicious behaviour |
| Config and Security Hub | Check settings and gather findings |
| Organizations and SCPs | Limits across accounts |

## KMS and envelope encryption

KMS keys do not leave the service. To encrypt large data:

```mermaid
flowchart LR
    K["KMS key"] -->|GenerateDataKey| D["Data key: plain and encrypted"]
    D -->|plain key encrypts| C["Ciphertext"]
    D -->|encrypted key stored beside| C
```

Keep the encrypted data key with the data and discard the plain one. To decrypt, ask KMS to unwrap the key, which it does only if the **key policy** and IAM allow it.

- An **encryption context** is extra non-secret data that must match on decryption and appears in logs.
- Disabling a key blocks new decryptions; scheduling deletion can make data **permanently** unreadable.
- Cross-account use needs permission in both the key policy and the caller's IAM policy.

## Secrets

Secrets Manager stores values encrypted, controls who reads them and can rotate them. Parameter Store is a simpler option for configuration and secure strings. Applications should fetch at run time using a role, not from code or images.

## Logging and detection

- Use an **organisation trail** delivered to a separate log archive account that workload teams cannot change.
- Management events show control actions. **Data events**, such as reading S3 objects, must be enabled and cost extra.
- GuardDuty analyses activity for signs such as credentials used from unusual places.
- Route important findings to someone who will act.

## Landing zones

A landing zone is a prepared multi-account setup: separate accounts for security, logs, shared services and workloads, single sign-on, baseline guardrails and automated account creation. **AWS Control Tower** builds one. An account is a strong boundary for blast radius.

## Responding to a leaked key

1. Deactivate the key, or revoke the role's sessions.
2. Search CloudTrail for what it did, in **all regions**.
3. Remove anything it created, such as users, keys or instances.
4. Rotate secrets it could read.
5. Find how it leaked and stop that path.

## Hands-on lab

Goal: encrypt data with a data key and see what stops decryption.

You need Python 3 and access to install packages. KMS is simulated in memory by [moto](https://docs.getmoto.org); no AWS account is used.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 -m venv venv
./venv/bin/pip install -q moto boto3 cryptography
cat > kms_lab.py <<'EOF'
import os
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")

import boto3
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from moto import mock_aws

with mock_aws():
    kms = boto3.client("kms")
    key_id = kms.create_key()["KeyMetadata"]["KeyId"]
    context = {"customer": "42"}

    data_key = kms.generate_data_key(KeyId=key_id, KeySpec="AES_256", EncryptionContext=context)
    nonce = os.urandom(12)
    ciphertext = AESGCM(data_key["Plaintext"]).encrypt(nonce, b"card ending 4242", None)
    wrapped = data_key["CiphertextBlob"]
    del data_key

    def read(ctx):
        try:
            key = kms.decrypt(CiphertextBlob=wrapped, EncryptionContext=ctx)["Plaintext"]
        except ClientError as error:
            return "refused: " + error.response["Error"]["Code"]
        return AESGCM(key).decrypt(nonce, ciphertext, None).decode()

    print("plaintext visible in ciphertext:", b"4242" in ciphertext)
    print("right context:", read(context))
    print("wrong context:", read({"customer": "43"}))
    kms.disable_key(KeyId=key_id)
    print("key disabled: ", read(context))
    kms.enable_key(KeyId=key_id)
    print("key enabled:  ", read(context))
EOF
./venv/bin/python kms_lab.py
```

Expected: the data is unreadable without the key. The right context decrypts it, another context is refused, and a disabled key stops decryption until it is enabled again.

### Break it

- Change one byte of the ciphertext and read the error.
- Store the plain data key next to the data and explain what that undoes.
- Draw which identity would need which permission if the key were in another account.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `AccessDenied` on decrypt | Key policy, context or SCP | All three |
| Cannot read an encrypted object | No permission on the key | Object's key and its policy |
| No record of object reads | Data events off | Trail settings |
| Secret rotation breaks the app | Value cached too long | Refresh on failure |
| Too many KMS calls | A call per item | Data key caching, bucket keys |

## Production notes

- No root access keys; require multi-factor authentication.
- Prefer single sign-on and roles over IAM users.
- Block public access by default.
- Protect logs from deletion.
- Rehearse the leaked credential runbook.

## Interview questions

### Basic

1. What does KMS do?
2. What is CloudTrail?

### Intermediate

3. Explain envelope encryption.
4. Secrets Manager or environment variables?

### Senior and staff

5. Design a secure multi-account setup.
6. How do you detect data exfiltration?

### Scenario

7. A key was found in a public repository. What now?

## Answer outlines

### 1. KMS

Holds keys and performs cryptographic operations under access control.

### 2. CloudTrail

A record of API calls: who, what, when and from where.

### 3. Envelope

A data key encrypts the data and a KMS key encrypts the data key.

### 4. Secrets

A secrets service gives access control, audit and rotation; variables leak through logs and dumps.

### 5. Accounts

Organisation, units, guardrails, central identity, log archive and security accounts, network design and automated baselines.

### 6. Exfiltration

Data events, unusual volume or destinations, restrictive endpoints and egress, GuardDuty and alerting on policy changes.

### 7. Leaked

Disable it first, investigate, clean up, rotate and prevent. Removing it from Git history is not enough.

## Quick recall

- Temporary and narrow.
- Data key encrypts, KMS wraps.
- Logs in a separate account.
- Accounts limit blast radius.
- Revoke first.

Review these after 1, 3, 7, 21 and 60 days:

1. Where is the encrypted data key kept?
2. What does an encryption context do?
3. Which events are not logged by default?
4. Steps for a leaked key?
5. What is a landing zone?

## Wrapping up and further reading

For any important data ask who can read it, how you would know they did and how you would stop them.

Further reading:

- [AWS: KMS cryptography essentials](https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html)
- [AWS: what is CloudTrail](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html)
- [AWS: what is GuardDuty](https://docs.aws.amazon.com/guardduty/latest/ug/what-is-guardduty.html)
- [AWS: organizing your environment with multiple accounts](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/organizing-your-aws-environment.html)
