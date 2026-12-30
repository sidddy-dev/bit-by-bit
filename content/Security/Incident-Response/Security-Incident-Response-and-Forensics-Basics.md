---
title: "Security incident response and forensics basics"
date: 2026-12-29
tags: security, incident-response, forensics, interview
---

A server starts connecting to an unknown address at night. The quickest fix is to delete it and start a new one. What do you lose if you do that first?

The short answer: **contain** the threat while **preserving evidence**, find how the attacker got in and what they reached, **remove** every foothold, recover from known good sources and tell the right people early.

## Why it matters

Operational and security roles ask how you react to a compromise. The order of actions matters, and it differs from an ordinary outage.

This builds on [incident response](../../SRE/Incident-Response.md) and [cloud security](../../AWS/Security/KMS-Secrets-CloudTrail-GuardDuty-and-Landing-Zones.md).

## The pieces involved

```mermaid
flowchart LR
    P["Prepare"] --> D["Detect and analyse"]
    D --> C["Contain"]
    C --> E["Eradicate"]
    E --> R["Recover"]
    R --> L["Learn"]
    L --> P
```

### Contain without destroying

| Action | Keeps evidence |
|---|---|
| Isolate by network rules | Yes, memory and disk remain |
| Snapshot disks, capture memory | Yes |
| Revoke credentials and sessions | Yes |
| Power off | Loses memory |
| Delete and rebuild | Loses almost everything |

Collect the most **volatile** first: memory, connections and processes, then disks and logs. Record who collected what and when, and hash the copies.

## Differences from an outage

- Keep the circle small; use a channel the attacker cannot read.
- Do not tip off the attacker before you can contain all footholds.
- Involve security, legal and communications. Notification duties may have **deadlines**.
- Assume more than one entry and persistence method.

## Questions to answer

How did they get in? What did they access or change? Are they still there? Which credentials were exposed? Since when?

Look for new users, keys, scheduled tasks, unusual processes, outbound connections and logging being turned off.

## Hands-on lab

Goal: find a successful break in inside a log and preserve the evidence.

You need Python 3. The log is invented.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 - <<'EOF'
with open("auth.log", "w") as out:
    out.write("02:00:01 accepted user=deploy ip=10.0.0.5 method=key\n")
    for i in range(12):
        out.write(f"02:10:{i:02d} failed user=admin ip=203.0.113.9 method=password\n")
    out.write("02:10:30 accepted user=admin ip=203.0.113.9 method=password\n")
    out.write("02:11:02 command user=admin cmd=useradd backup-svc\n")
    out.write("02:11:40 command user=admin cmd=systemctl stop auditd\n")
    out.write("02:15:00 failed user=root ip=198.51.100.4 method=password\n")
EOF
shasum -a 256 auth.log | tee auth.log.sha256 | cut -c1-16
cp auth.log analysis.log

cat > triage.py <<'EOF'
from collections import Counter

failures, suspects = Counter(), {}
for line in open("analysis.log"):
    time, event, *fields = line.split(None, 2)
    info = dict(p.split("=", 1) for p in fields[0].split() if "=" in p)
    if event == "failed":
        failures[info["ip"]] += 1
    elif event == "accepted" and failures[info["ip"]] >= 5:
        suspects[info["user"]] = (time, info["ip"], failures[info["ip"]])
    elif event == "command" and info["user"] in suspects:
        print(f"after break in: {time} {line.split('cmd=')[1].strip()}")
for user, (time, ip, n) in suspects.items():
    print(f"SUSPECT: {user} from {ip} at {time} after {n} failures")
EOF
python3 triage.py
shasum -a 256 -c auth.log.sha256
```

Expected: the script reports the `admin` login after 12 failures, and the two commands that followed: a new account and audit logging being stopped. The original log still matches its hash.

### Break it

- Spread the failures over many addresses, one each. What detects that?
- Change one character in `auth.log` and check the hash.
- Write the first five containment actions in order for this case.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| No logs for the period | Short retention or local only | Ship logs off hosts |
| Attacker returns | Missed foothold | Scope again, rebuild from clean sources |
| Cannot tell what was read | Data access logging off | Enable beforehand |
| Confusion over decisions | No plan | Roles and playbooks in advance |

## Production notes

- Keep playbooks for leaked keys, compromised hosts and data exposure.
- Make isolation a one step action.
- Protect logs in a separate account.
- Practise with tabletop exercises.

## Interview questions

### Basic

1. What are the phases of incident response?
2. Why preserve evidence?

### Intermediate

3. How do you contain a compromised host?
4. What is order of volatility?

### Senior and staff

5. Cloud credentials were used from an unknown place. Lead the response.
6. How would you improve detection afterwards?

### Scenario

7. A container is running a crypto miner. What do you do?

## Answer outlines

### 1. Phases

Prepare, detect and analyse, contain, eradicate, recover, learn.

### 2. Evidence

To understand scope, fix the right thing and meet legal needs.

### 3. Host

Isolate, snapshot, revoke its credentials, investigate and rebuild.

### 4. Volatility

Collect what disappears first.

### 5. Credentials

Revoke, search audit logs across regions, remove created resources and identities, rotate reachable secrets, assess data and notify.

### 6. Detection

Write detections for the steps seen, close logging gaps and test them.

### 7. Miner

Isolate, capture the image and runtime data, find how it was started, check for access to secrets and the node, rebuild and close the entry.

## Quick recall

- Contain, keep evidence.
- Volatile first.
- Scope before cleaning.
- Rebuild from clean.
- Tell legal early.

Review these after 1, 3, 7, 21 and 60 days:

1. The six phases?
2. Why not power off at once?
3. What shows persistence?
4. Why hash evidence?
5. How does this differ from an outage?

## Wrapping up and further reading

Decide the steps before you need them: who decides, how to isolate and where the logs are.

Further reading:

- [NIST SP 800-61: incident response recommendations](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
- [AWS: security incident response guide](https://docs.aws.amazon.com/whitepapers/latest/aws-security-incident-response-guide/welcome.html)
- [RFC 3227: evidence collection and archiving](https://www.rfc-editor.org/rfc/rfc3227)
