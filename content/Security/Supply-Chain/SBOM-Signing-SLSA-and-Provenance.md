---
title: "Software supply chain security: SBOM, signing and provenance"
date: 2026-12-29
tags: security, supply-chain, ci-cd, sbom, interview
---

Your code is reviewed and your servers are patched. Then a popular library you depend on ships a malicious update, or someone replaces a build output in your registry. How would you know?

The short answer: control what goes **in** (pinned, checked dependencies), protect **how** it is built (isolated, least privilege), record **what** it contains (an SBOM) and **how** it was made (provenance), **sign** it and **verify** before running it.

## Why it matters

Attacks on dependencies and build systems are a major risk, and interviewers in platform and security roles expect you to know the defences and their limits.

This builds on [artifacts](../../DevOps/CI-CD/Artifacts-Versioning-and-Promotion.md).

## The pieces involved

```mermaid
flowchart LR
    S["Source"] --> B["Build"]
    D["Dependencies"] --> B
    B --> A["Artifact"]
    B --> M["SBOM and provenance"]
    A --> Sg["Signature"]
    Sg --> V{"Verify at deploy"}
    M --> V
    V -->|pass| P["Production"]
```

| Term | Meaning |
|---|---|
| SBOM | List of components in an artifact, in SPDX or CycloneDX format |
| Signature | Proof that a holder of a key or identity vouched for exact bytes |
| Provenance | Signed statement of source, builder and inputs |
| SLSA | A framework of levels for build integrity |

## Where attacks happen

| Point | Examples | Defence |
|---|---|---|
| Source | Stolen account, sneaked commit | Strong authentication, review, protected branches |
| Dependencies | Malicious or lookalike package | Lock files with hashes, private proxy, delay new versions |
| Build | Compromised runner or action | Ephemeral runners, pinned actions, no broad tokens |
| Registry | Replaced artifact | Immutability, signatures |
| Deploy | Unverified image | Admission checks |

## What each control proves

- An **SBOM** tells you what is inside, so you can find affected systems quickly. It does not say the parts are safe.
- A **signature** proves who signed these bytes, not that the software is good.
- **Provenance** shows where and how it was built, useful only if the builder is trustworthy and you check it.

**Sigstore** tools such as cosign can sign with a short-lived certificate tied to a workload identity, recorded in a public log, so there is no long-lived key to steal.

Verification must **check the expected identity**. Accepting any valid signature accepts an attacker's.

## Responding to a bad dependency

Find every affected artifact from stored SBOMs, find where they run, patch or remove, rotate any secrets the build or runtime could have exposed and block the version.

## Hands-on lab

Goal: sign an artifact, detect tampering and reject the wrong signer.

You need `ssh-keygen` version 8.0 or newer, which most systems include.

```bash
LAB=$(mktemp -d)
cd "$LAB"
echo "release build 1.4.0" > app.tar
ssh-keygen -q -t ed25519 -N "" -C release -f release_key
ssh-keygen -q -t ed25519 -N "" -C attacker -f attacker_key
echo "ci@example.com $(cat release_key.pub)" > allowed_signers

sign() { rm -f app.tar.sig; ssh-keygen -q -Y sign -f "$1" -n artifact app.tar 2>/dev/null; }
verify() {
  if ssh-keygen -Y verify -f allowed_signers -I ci@example.com -n artifact -s app.tar.sig < app.tar >/dev/null 2>&1; then
    echo "$1: accepted"
  else
    echo "$1: REJECTED"
  fi
}

sign release_key
verify "signed by the release key"
echo "malicious line" >> app.tar
verify "artifact changed after signing"
sign attacker_key
verify "re-signed by an attacker"
```

Expected: only the first check is accepted. A changed file fails, and a valid signature from a key that is not allowed also fails.

### Break it

- Add the attacker's public key to `allowed_signers` and see why control of that list matters.
- Verify with a different `-n` namespace.
- Ask what would happen if the build itself had been compromised before signing.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Action |
|---|---|---|
| SBOM misses components | Generated from source only | Generate from the built artifact too |
| Too many findings | No prioritisation | Fix what is reachable and exploited first |
| Verification blocks a release | Unsigned or wrong identity | Fix the pipeline, do not disable checks |
| Unknown where an image runs | No inventory | Record digests at deploy |

## Production notes

- Separate build, sign and deploy permissions.
- Start admission checks in warn mode.
- Keep SBOMs with each release.
- Have a way to block a package quickly.
- Limit outbound network access during builds.

## Interview questions

### Basic

1. What is an SBOM?
2. What does a signature prove?

### Intermediate

3. How do you protect against a malicious dependency?
4. What is provenance?

### Senior and staff

5. Design an end to end verified path from commit to production.
6. How would you introduce it across many teams?

### Scenario

7. A widely used library has a critical flaw. Walk through your first day.

## Answer outlines

### 1. SBOM

An inventory of components and versions.

### 2. Signature

Integrity and signer identity, not quality.

### 3. Dependency

Pin and hash, proxy, review changes, wait before adopting, restrict build network and monitor.

### 4. Provenance

Verifiable facts about how an artifact was produced.

### 5. Path

Protected source, isolated builder, signed provenance and SBOM, immutable registry, admission verifying identity, and audit.

### 6. Adoption

Do it in shared pipelines so teams get it free, observe, then enforce with exceptions that expire.

### 7. First day

Search SBOMs, identify exposed services, mitigate, patch in order of risk, check for exploitation and communicate status.

## Quick recall

- Pin inputs.
- Protect the builder.
- SBOM says what, provenance says how.
- Check the signer's identity.
- Verify before running.

Review these after 1, 3, 7, 21 and 60 days:

1. SBOM formats?
2. What can a signature not tell you?
3. Why keyless signing?
4. Where is verification enforced?
5. First step when a library is compromised?

## Wrapping up and further reading

Ask of every step between a keyboard and production: who could change something here, and what would notice?

Further reading:

- [SLSA](https://slsa.dev)
- [Sigstore documentation](https://docs.sigstore.dev)
- [CycloneDX](https://cyclonedx.org)
- [CNCF: software supply chain best practices](https://tag-security.cncf.io/community/working-groups/supply-chain-security/supply-chain-security-paper/)
