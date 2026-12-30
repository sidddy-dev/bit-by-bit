---
title: "Secrets management and short-lived credentials"
date: 2026-12-29
tags: security, secrets, vault, interview
---

A database password was set three years ago. It is in an environment file, a wiki page and several people's shell history. You want to change it, and nobody knows what would break. How did it get this way, and how do you get out?

The short answer: keep secrets in **one managed store**, give each workload its **own identity** to fetch them, prefer credentials that **expire by themselves**, and make rotation routine and audited.

## Why it matters

Leaked credentials are a common way into systems. Interviewers ask how applications get secrets, how you rotate and what you do after a leak.

This builds on [Kubernetes secrets and external stores](../../Kubernetes/Security/ConfigMaps-Secrets-and-Encryption-at-Rest.md) and [replacing static cloud keys](../../AWS/IAM/Jenkins-AWS-Short-Lived-Credentials.md).

## The pieces involved

```mermaid
flowchart LR
    W["Workload"] -->|proves identity| S["Secrets service"]
    S -->|short lived secret| W
    S --> A["Audit log"]
    S -->|creates and revokes| D[("Database")]
```

| Approach | Lifetime | If leaked |
|---|---|---|
| Hard coded | For ever | Change code everywhere |
| Stored in a secrets manager | Until rotated | Rotate once, consumers reload |
| Dynamic credential | Minutes or hours | Expires by itself |
| No secret: workload identity | Per request token | Little to steal |

### The first secret problem

To fetch secrets, a workload must prove who it is. Use what the platform already knows, such as a cloud role or a Kubernetes service account token, not another stored password.

## Stores

Cloud secret managers cover storage, access control and rotation. **HashiCorp Vault** adds dynamic secrets, leases and many authentication methods, at the cost of running it: it must be unsealed, highly available and backed up.

## Rotation

Use two valid credentials during the change: create the new one, publish it, move consumers, verify, revoke the old. Applications must reload without a full outage.

## Preventing leaks

Scan commits and images for secrets, block them before push, keep them out of logs and command lines and give each consumer a different credential so a leak can be traced.

A secret committed to Git is **compromised**: rotate it. Removing the commit does not undo copies.

## Hands-on lab

Goal: see versions, a limited policy, expiry and revocation in Vault.

You need Docker. The server runs in development mode, which is unsafe for real use: it keeps everything in memory with a known root token.

```bash
docker run -d --name lab-vault -e VAULT_DEV_ROOT_TOKEN_ID=lab-root hashicorp/vault:1.20 >/dev/null
v() { docker exec -e VAULT_ADDR=http://127.0.0.1:8200 -e VAULT_TOKEN="${TOKEN:-lab-root}" lab-vault vault "$@"; }
until v status >/dev/null 2>&1; do sleep 1; done

v kv put secret/shop/db password=first >/dev/null
v kv put secret/shop/db password=second >/dev/null
echo "current: $(v kv get -field=password secret/shop/db)"
echo "version 1: $(v kv get -version=1 -field=password secret/shop/db)"

docker exec -i -e VAULT_ADDR=http://127.0.0.1:8200 -e VAULT_TOKEN=lab-root lab-vault vault policy write shop-read - <<'EOF'
path "secret/data/shop/*" {
  capabilities = ["read"]
}
EOF
app=$(v token create -policy=shop-read -ttl=20s -field=token)

echo "--- as the application"
echo "read: $(TOKEN=$app v kv get -field=password secret/shop/db)"
TOKEN=$app v kv put secret/shop/db password=hacked 2>&1 | grep -o 'permission denied' | head -1
TOKEN=$app v kv get secret/payroll 2>&1 | grep -o 'permission denied' | head -1

echo "--- after the lifetime ends"
sleep 22
TOKEN=$app v kv get secret/shop/db 2>&1 | grep -o 'permission denied' | head -1

second=$(v token create -policy=shop-read -ttl=1h -field=token)
v token revoke "$second" >/dev/null
echo "--- after revocation"
TOKEN=$second v kv get secret/shop/db 2>&1 | grep -o 'permission denied' | head -1
```

Expected: both versions can be read by the administrator. The application may read but not write, cannot read elsewhere and is refused once its token expires. A revoked token is refused immediately.

### Break it

- Enable an audit device and find your requests.
- Widen the policy to `secret/*` and consider what that exposes.
- Restart the container and see what development mode loses.

### Clean up

```bash
docker rm -f -v lab-vault
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Permission denied | Policy path, such as the `data/` segment | Token policies |
| App uses old secret | No reload | Refresh logic |
| All reads fail | Store sealed or unreachable | Status |
| Connections drop at rotation | Old revoked too early | Overlap period |

## Production notes

- Make the store highly available and rehearse recovery.
- Alert on unusual access.
- Have a leak runbook.
- Review who can read what.

## Interview questions

### Basic

1. Why not put secrets in code?
2. What is rotation?

### Intermediate

3. What are dynamic secrets?
4. How does an application authenticate to the store?

### Senior and staff

5. Design secrets management for 500 services.
6. What happens if the secret store is down?

### Scenario

7. A token appears in a public repository. What do you do?

## Answer outlines

### 1. Code

It spreads with every copy and is hard to change.

### 2. Rotation

Replacing a credential on a schedule or after exposure.

### 3. Dynamic

Created on demand with a lifetime and revoked automatically.

### 4. Identity

Platform provided identity such as a role or service account.

### 5. At scale

One service, workload identity, per service policies, automated onboarding, dynamic credentials where possible, scanning and audit.

### 6. Outage

Cache with limits, keep running processes working, replicate the store and decide what may start without it.

### 7. Public

Revoke first, check use, rotate related secrets, remove it and fix the process.

## Quick recall

- One store.
- Workload identity.
- Short lifetimes.
- Overlap when rotating.
- Committed means compromised.

Review these after 1, 3, 7, 21 and 60 days:

1. What is the first secret problem?
2. Why dynamic credentials?
3. Steps of safe rotation?
4. What does unsealing mean?
5. What do you do first after a leak?

## Wrapping up and further reading

The best secret is one that does not exist; the next best expires before anyone can use it.

Further reading:

- [Vault: what is Vault](https://developer.hashicorp.com/vault/docs/about-vault/what-is-vault)
- [Vault: database secrets engine](https://developer.hashicorp.com/vault/docs/secrets/databases)
- [OWASP: secrets management cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
