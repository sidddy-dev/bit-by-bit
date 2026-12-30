---
title: "Threat modeling with STRIDE"
date: 2026-12-29
tags: security, threat-modeling, design, interview
---

A new feature lets customers upload files and get a link to share. It passed code review and testing. Then someone guesses other people's links. When should that have been noticed?

The short answer: at design time. **Threat modeling** asks what you are building, **what can go wrong**, what you will do about it and whether you did it. **STRIDE** is a checklist of six kinds of threat to apply to each part and each **trust boundary**.

## Why it matters

Senior candidates are expected to raise security in design discussions without being asked, and to prioritise rather than list everything.

This builds on [network security](../Network/Zero-Trust-Segmentation-WAF-and-mTLS.md) and [identity](../Identity/Sessions-Tokens-OIDC-and-Access-Control.md).

## The pieces involved

```mermaid
flowchart LR
    U["User"] -->|boundary: internet| G["Upload API"]
    G -->|boundary: private network| S[("File store")]
    G --> Q["Scanner"]
    Q --> S
```

A **trust boundary** is where data or control passes between parties with different trust. Threats cluster there.

| STRIDE | Violates | Example | Typical defence |
|---|---|---|---|
| Spoofing | Authentication | Pretending to be another user | Strong identity |
| Tampering | Integrity | Changing a file in transit | TLS, signatures |
| Repudiation | Accountability | "I never deleted it" | Audit logs |
| Information disclosure | Confidentiality | Guessable links | Access control, encryption |
| Denial of service | Availability | Huge uploads | Limits, quotas |
| Elevation of privilege | Authorisation | Uploaded file executed on server | Least privilege, isolation |

## How to run it

1. Draw the data flows, stores and boundaries. Keep it small.
2. Walk each element and flow with STRIDE.
3. Rate by **likelihood and impact**.
4. Decide: mitigate, remove, transfer or accept, with an owner.
5. Turn mitigations into tickets and tests.
6. Revisit when the design changes.

An **attack tree** works from the attacker's goal downwards, with alternative ways to reach it.

Assume controls can fail: ask what limits the damage next.

## Hands-on lab

Goal: generate questions from a data flow and rank the answers.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > model.py <<'EOF'
QUESTIONS = {
    "Spoofing": "Can someone pretend to be the sender?",
    "Tampering": "Can the data be changed on the way?",
    "Information disclosure": "Can someone else read it?",
    "Denial of service": "Can it be overwhelmed?",
}
zone = {"user": "internet", "api": "private", "store": "private", "scanner": "sandbox"}
flows = [("user", "api"), ("api", "store"), ("api", "scanner"), ("scanner", "store")]

for source, target in flows:
    if zone[source] != zone[target]:
        print(f"\n{source} -> {target} crosses {zone[source]} to {zone[target]}")
        for name, question in QUESTIONS.items():
            print(f"  {name}: {question}")

risks = [  # likelihood 1-5, impact 1-5
    ("guessable share links", 4, 4),
    ("scanner compromised by a crafted file", 2, 5),
    ("very large uploads fill the disk", 4, 2),
    ("insider reads the store", 1, 4),
]
print()
for name, likelihood, impact in sorted(risks, key=lambda r: r[1] * r[2], reverse=True):
    print(f"{likelihood * impact:3}  {name}")
EOF
python3 model.py
```

Expected: three flows cross a boundary and get four questions each; the internal one does not. Guessable links rank highest.

Numbers are a way to compare, not a measurement. A low score with a catastrophic impact may still need action.

### Break it

- Add the missing two STRIDE letters to the questions.
- Add a share link download flow from the internet and find new threats.
- Draw an attack tree for "read another customer's file".

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Endless sessions | Scope too wide | One feature, one hour |
| Long list, no action | No ranking or owner | Prioritise and ticket |
| Stale model | Done once | Update with design changes |
| Misses obvious risk | Only builders present | Include others and past incidents |

## Production notes

- Make it part of design review for risky changes.
- Keep reusable patterns for common cases.
- Test the mitigations.
- Record accepted risks with a review date.

## Interview questions

### Basic

1. What is threat modeling?
2. What does STRIDE stand for?

### Intermediate

3. What is a trust boundary?
4. How do you prioritise threats?

### Senior and staff

5. Threat model a CI pipeline.
6. How do you get teams to do this routinely?

### Scenario

7. Model a password reset feature.

## Answer outlines

### 1. Definition

Structured thinking about what can go wrong and what to do.

### 2. STRIDE

Spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege.

### 3. Boundary

Where trust changes.

### 4. Priority

Likelihood and impact, with cost of mitigation.

### 5. CI

Untrusted code, secrets in jobs, dependency and action tampering, cache poisoning, artifact replacement and deploy credentials.

### 6. Routine

Short templates, triggered by change type, champions in teams and visible value.

### 7. Reset

Account enumeration, guessable or long lived tokens, token leak in logs or referrers, rate abuse, email takeover and missing session revocation after reset.

## Quick recall

- Draw it first.
- Look at boundaries.
- STRIDE each flow.
- Rank and assign.
- Revisit.

Review these after 1, 3, 7, 21 and 60 days:

1. The four questions of threat modeling?
2. Which letter covers audit logs?
3. What is an attack tree?
4. Options for a risk?
5. When should the model be updated?

## Wrapping up and further reading

A short, honest model before building is worth more than a long one after an incident.

Further reading:

- [Threat Modeling Manifesto](https://www.threatmodelingmanifesto.org)
- [OWASP: threat modeling](https://owasp.org/www-community/Threat_Modeling)
- [Microsoft: STRIDE threats](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)
