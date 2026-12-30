---
title: "Application security: access control, injection, SSRF and dependencies"
date: 2026-12-29
tags: security, appsec, owasp, interview
---

A "fetch a preview of this link" feature works well, until someone gives it the cloud metadata address and receives the server's credentials. The code did what it was asked. What did it forget to ask?

The short answer: treat all input as **untrusted**, keep data separate from commands, **check authorisation on every object**, restrict what the server may connect to and keep dependencies current.

## Why it matters

Application flaws are what attackers meet first. Interviewers expect you to explain common ones and fix them in design and code.

This builds on [identity and access](../Identity/Sessions-Tokens-OIDC-and-Access-Control.md), [threat modeling](../Threat-Modeling/Threat-Modeling-with-STRIDE.md) and [supply chain security](../Supply-Chain/SBOM-Signing-SLSA-and-Provenance.md).

## The pieces involved

The **OWASP Top 10** is a widely used list of web risk categories, revised every few years. Check the current edition. Recurring themes:

| Risk | Example | Defence |
|---|---|---|
| Broken access control | Reading another user's record | Check ownership on the server |
| Injection | Input changes a query or command | Parameters, safe APIs |
| Cross-site scripting | Input runs as script in a browser | Output encoding, content security policy |
| SSRF | Server fetches an attacker chosen address | Allow lists, block internal ranges |
| Misconfiguration | Debug pages, default passwords | Hardened defaults |
| Vulnerable components | Known flaw in a library | Inventory and patching |
| Authentication failures | Unlimited password guessing | Rate limits, second factor |

```mermaid
flowchart LR
    A["Attacker input"] --> V{"Validate"}
    V --> S["Safe API: parameters, allow list"]
    S --> R["Resource"]
```

## Notes on three

**Injection:** never build a query or shell command by joining strings. Validation helps but parameters are the fix.

**SSRF:** allow only expected destinations. Check the address **after** name resolution, handle redirects and prevent the name resolving differently at connect time. Require IMDSv2 on AWS and block egress.

**Dependencies:** know what you ship, update routinely and prioritise by exploitability.

## Hands-on lab

Goal: exploit and fix SQL injection, and test a URL filter.

You need Python 3. Only run attacks against code you own.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > appsec.py <<'EOF'
import ipaddress, sqlite3
from urllib.parse import urlsplit

db = sqlite3.connect(":memory:")
db.executescript("create table users(name text, secret text); insert into users values ('asha','s1'), ('ben','s2');")

attack = "x' OR '1'='1"
unsafe = db.execute(f"select secret from users where name = '{attack}'").fetchall()
safe = db.execute("select secret from users where name = ?", (attack,)).fetchall()
print("string built query returns:", unsafe)
print("parameterised query returns:", safe)

def naive(url):
    return "169.254.169.254" not in url and "localhost" not in url

def careful(url, resolve):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return False
    return ipaddress.ip_address(resolve(parts.hostname)).is_global

names = {"example.com": "93.184.216.34", "evil.example": "169.254.169.254", "2130706433": "127.0.0.1",
         "localhost": "127.0.0.1", "169.254.169.254": "169.254.169.254"}
for url in ("https://example.com/a", "http://169.254.169.254/", "https://evil.example/", "https://2130706433/"):
    print(f"{url:28} naive allows: {naive(url)!s:5}  careful allows: {careful(url, names.get)}")
EOF
python3 appsec.py
```

Expected: the built string returns both secrets and the parameterised query returns none. The naive filter lets through a name that resolves to the metadata address, and a number that means localhost. The careful one allows only the public site.

The resolver is faked here. A real client must connect to the very address it checked.

### Break it

- Add a redirect from the public site to an internal address. What must the client do?
- Add an IPv6 loopback address to the tests.
- Write an object level check for a `get_order(user, id)` function.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Scanner noise | No triage | Reachability and exposure |
| WAF blocks a fix test | Rule | Test behind it too |
| Same flaw returns | No shared safe library | Provide one and lint |
| Patch breaks the build | Stale dependencies | Update little and often |

## Production notes

- Review and test authorisation explicitly.
- Run scanners in the pipeline.
- Do not show stack traces to users.
- Have a way to report vulnerabilities.

## Interview questions

### Basic

1. What is SQL injection?
2. What is XSS?

### Intermediate

3. What is SSRF and why is it worse in the cloud?
4. How do you prevent broken access control?

### Senior and staff

5. How would you build security into delivery for many teams?
6. How do you prioritise 5,000 vulnerability findings?

### Scenario

7. A critical flaw is announced in a library you use. What now?

## Answer outlines

### 1. Injection

Input interpreted as part of a query.

### 2. XSS

Attacker script running in another user's browser.

### 3. SSRF

The server is made to request internal targets; cloud metadata can give credentials.

### 4. Access

Central checks, deny by default, tests for other users' objects.

### 5. Delivery

Safe defaults and libraries, pipeline scanning, threat modeling for risky changes and champions.

### 6. Findings

Internet exposure, known exploitation, reachability, data sensitivity and available fixes.

### 7. Critical

Find affected services, mitigate, patch, check logs for exploitation and report.

## Quick recall

- Never trust input.
- Parameters, not strings.
- Check every object.
- Verify the resolved address.
- Patch by risk.

Review these after 1, 3, 7, 21 and 60 days:

1. Why do parameters stop injection?
2. Why is a deny list weak for SSRF?
3. What stops XSS?
4. Where is authorisation enforced?
5. What raises a finding's priority?

## Wrapping up and further reading

For each input, ask where it ends up. The dangerous places are queries, commands, pages, file paths and URLs.

Further reading:

- [OWASP Top Ten](https://owasp.org/www-project-top-ten/)
- [OWASP: SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
- [OWASP: SQL injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)
- [CISA: known exploited vulnerabilities](https://www.cisa.gov/known-exploited-vulnerabilities-catalog)
