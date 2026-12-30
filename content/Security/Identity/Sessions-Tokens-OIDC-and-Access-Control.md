---
title: "Sessions, tokens, OIDC and access control"
date: 2026-12-29
tags: security, authentication, authorization, jwt, interview
---

A user logs out, but their token still works for another hour. An API accepts a token meant for a different service. Both systems "use JWT". What did they miss?

The short answer: **authentication** establishes who you are, **authorisation** what you may do. A **session** keeps state on the server; a **signed token** carries claims that the receiver must **verify fully**. OAuth delegates access, and **OpenID Connect** adds login on top of it.

## Why it matters

Identity mistakes are among the most serious. Interviewers ask about token validation, logout and how services trust each other.

## The pieces involved

```mermaid
sequenceDiagram
    participant U as User
    participant A as Application
    participant I as Identity provider
    participant S as API
    U->>A: sign in
    A->>I: authorisation request with PKCE
    I->>U: authenticate
    I-->>A: code
    A->>I: code and verifier
    I-->>A: ID token and access token
    A->>S: access token
    S->>S: verify signature, issuer, audience, expiry
```

| | Server session | Signed token (JWT) |
|---|---|---|
| State | On the server | In the token |
| Revoke | Delete the session | Hard before expiry |
| Scale | Shared session store | Verify locally |

| Token | For | Read by |
|---|---|---|
| ID token | Who signed in | The application |
| Access token | Calling an API | The API |
| Refresh token | Getting new tokens | The identity provider only |

## OAuth 2.0 flows

OAuth lets an application act on a user's behalf without seeing the password. The parts are the **user**, the **client** application, the **authorisation server** and the **API**. **Scopes** limit what the token may do.

| Flow | Use for |
|---|---|
| Authorisation code with PKCE | A user signing in: web, mobile and single page apps |
| Client credentials | Service to service, with no user |
| Device authorisation | TVs and command line tools without an easy browser |
| Refresh token | Getting a new access token without signing in again |

PKCE stops a stolen code from being exchanged, because only the client that started the flow knows the verifier. Check `state` against forged requests, and match redirect addresses exactly. Do not use the older implicit or password flows.

## Verifying a JWT

A JWT is `header.payload.signature`. The payload is only encoded, so **anyone can read it**.

1. Verify the signature with a key from the trusted issuer.
2. Accept only the **algorithms you expect**; never trust the token's choice.
3. Check `iss`, `aud`, `exp` and `nbf`.
4. Then apply authorisation.

Use a maintained library. Keep access tokens short lived; rotate refresh tokens and detect reuse. In browsers, prefer `HttpOnly`, `Secure`, `SameSite` cookies over script readable storage, and protect against cross-site request forgery.

## Single sign-on and factors

SSO lets one login serve many applications, through OIDC or SAML. Add a second factor; passkeys and security keys resist phishing.

## Authorisation models

| Model | Decision based on |
|---|---|
| RBAC | The user's roles |
| ABAC | Attributes of user, resource and context |
| ReBAC | Relationships, such as "owner of this folder" |

Check permission on **every object**, not only on the route. Missing object checks are a very common flaw.

## Hands-on lab

Goal: build a minimal token verifier and attack it.

You need Python 3. Real code should use a maintained JWT library.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > jwt_lab.py <<'EOF'
import base64, hashlib, hmac, json, time

KEY = b"server-secret-used-only-in-this-lab"
enc = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
dec = lambda text: base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))

def make(claims, alg="HS256"):
    head = enc(json.dumps({"alg": alg}).encode())
    body = enc(json.dumps(claims).encode())
    sig = enc(hmac.new(KEY, f"{head}.{body}".encode(), hashlib.sha256).digest()) if alg == "HS256" else ""
    return f"{head}.{body}.{sig}"

def verify(token, audience):
    head, body, sig = token.split(".")
    if json.loads(dec(head)).get("alg") != "HS256":
        return "rejected: algorithm"
    expected = enc(hmac.new(KEY, f"{head}.{body}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return "rejected: signature"
    claims = json.loads(dec(body))
    if claims["aud"] != audience:
        return "rejected: audience"
    if claims["exp"] <= time.time():
        return "rejected: expired"
    return f"accepted: {claims['sub']} ({claims['role']})"

now = int(time.time())
good = make({"sub": "asha", "role": "user", "aud": "orders", "exp": now + 60})
print("anyone can read it:", dec(good.split(".")[1]).decode())
print("valid        ->", verify(good, "orders"))

head, body, sig = good.split(".")
forged = enc(dec(body).replace(b'"user"', b'"admin"'))
print("edited role  ->", verify(f"{head}.{forged}.{sig}", "orders"))
print("alg none     ->", verify(make({"sub": "asha", "role": "admin", "aud": "orders", "exp": now + 60}, "none"), "orders"))
print("wrong service->", verify(good, "billing"))
print("expired      ->", verify(make({"sub": "asha", "role": "user", "aud": "orders", "exp": now - 1}), "orders"))
EOF
python3 jwt_lab.py
```

Expected: the payload is readable without any key. Only the valid token is accepted; the edited, unsigned, wrong audience and expired ones are each rejected for a stated reason.

### Break it

- Remove the audience check and describe the attack it allows.
- Add a deny list of token IDs for logout and note what state you brought back.
- Add an object check: may `asha` read order 7?

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| 401 | Expired, wrong issuer or audience, clock skew | Decode claims, never paste real tokens into websites |
| 403 | Authenticated, not permitted | Roles and policy |
| Logout ineffective | Token still valid | Lifetime, revocation |
| Signature fails after rotation | Old cached keys | Key ID and refresh |

## Production notes

- Fetch signing keys from the issuer and support rotation.
- Never log tokens.
- Deny by default.
- Audit permission changes and remove unused access.

## Interview questions

### Basic

1. Authentication or authorisation?
2. Is a JWT encrypted?

### Intermediate

3. Sessions or tokens?
4. OAuth or OpenID Connect?

### Senior and staff

5. How do you revoke access quickly with stateless tokens?
6. Design authorisation for a document sharing product.

### Scenario

7. A user can read another user's invoice by changing the ID. What happened?

## Answer outlines

### 1. Difference

Identity against permission.

### 2. JWT

Usually only signed; contents are visible.

### 3. Choice

Revocation and simplicity against local verification.

### 4. Difference

Delegated access against authentication with an ID token.

### 5. Revoke

Short lifetimes, refresh token revocation, and a deny list or introspection for high risk actions.

### 6. Sharing

Relationship based permissions, inheritance through folders, checks at the data layer, caching with care and audit.

### 7. Invoice

A missing object level check. Verify ownership on every access and test for it.

## Quick recall

- Verify signature, issuer, audience, expiry.
- Payloads are readable.
- Short lived access tokens.
- Check the object.
- Deny by default.

Review these after 1, 3, 7, 21 and 60 days:

1. The three parts of a JWT?
2. What is `aud` for?
3. ID against access token?
4. Why is revocation hard?
5. RBAC against ReBAC?

## Wrapping up and further reading

For each request ask who is calling, how you know and whether they may touch this particular thing.

Further reading:

- [RFC 9700: OAuth 2.0 security best current practice](https://www.rfc-editor.org/rfc/rfc9700)
- [RFC 8725: JSON Web Token best current practices](https://www.rfc-editor.org/rfc/rfc8725)
- [OpenID Connect: how it works](https://openid.net/developers/how-connect-works/)
- [OWASP: session management cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [OWASP: authorization cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
