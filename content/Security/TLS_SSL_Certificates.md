---
title: TLS/SSL Certificates
date: 2026-11-10
---

# TLS/SSL Certificates: Simple Notes with Diagrams

A hands-on guide to how website certificates work, built step by step with `openssl` and `curl`.

---

## Contents

1. [The big idea](#1-the-big-idea)
2. [What is inside a certificate](#2-what-is-inside-a-certificate)
3. [Step 1: Look at a real certificate](#3-step-1-look-at-a-real-certificate)
4. [Step 2: Build my own CA](#4-step-2-build-my-own-ca)
5. [Step 3: Issue a certificate for localhost](#5-step-3-issue-a-certificate-for-localhost)
6. [How signing and verifying work](#6-how-signing-and-verifying-work)
7. [Step 4: Verify the certificate](#7-step-4-verify-the-certificate)
8. [Step 5: Run an HTTPS server on localhost](#8-step-5-run-an-https-server-on-localhost)
9. [The chain of trust](#9-the-chain-of-trust)
10. [Two uses of keys and the full connection](#10-two-uses-of-keys-and-the-full-connection)
11. [Practice: break things on purpose](#11-practice-break-things-on-purpose)
12. [Common mix-ups](#12-common-mix-ups)
13. [Cheat sheet](#13-cheat-sheet)
14. [Glossary](#14-glossary)
15. [One-minute summary](#15-one-minute-summary)

---

## 1. The big idea

A certificate is a **passport for a website**.

| Passport | Website certificate |
|---|---|
| Your name | The website's name (e.g. `example.com`) |
| Issued by a government | Issued by a **Certificate Authority (CA)** |
| Expiry date | Expiry date |
| Photo | The website's **public key** |

When a browser connects to a site, it says "show me your passport" and checks three things:

1. Is it **real**? (signed by someone I trust)
2. Is it **not expired**?
3. Does it **belong to this site**? (name matches)

### The two keys

Every certificate is built on a **key pair**, two numbers that are mathematically linked.

| Key | Who has it | What it does |
|---|---|---|
| **Private key** | Only the owner, never shared | Signs things |
| **Public key** | Everyone | Checks signatures made by the private key |

Think of a **wax seal**. Only you own the stamp (private key), but anyone can check that a seal is genuine (public key).

A certificate says: *"This public key belongs to example.com. Signed by a CA."*

### Who owns which key?

There are three players and two key pairs.

```
+---------------------------+          +---------------------------+
|        THE CA             |          |      THE WEBSITE          |
|  (a trusted signer)       |          |  (localhost / example)    |
|                           |          |                           |
|  CA private key (secret)  |          |  Server private key       |
|     ca.key                |          |     server.key (secret)   |
|  CA public key  (shared)  |          |  Server public key        |
|     inside ca.crt         |          |     inside server.crt     |
+---------------------------+          +---------------------------+

+---------------------------+
|     THE BROWSER / CURL    |
|                           |
|  Has no keys of its own   |
|  Keeps a TRUST STORE:     |
|  a list of root CAs       |
|  (their public keys)      |
+---------------------------+
```

| Key | Who holds it | Shared? |
|---|---|---|
| CA private key (`ca.key`) | The CA only | Never |
| CA public key (inside `ca.crt`) | Everyone | Yes |
| Server private key (`server.key`) | The website only | Never |
| Server public key (inside `server.crt`) | Everyone | Yes |

### Trust store

A built-in list of **root CAs my computer trusts**. A certificate is accepted only if its chain ends at a root in this list.

- Root in the list: `Verification: OK`
- Root not in the list: `unable to get local issuer certificate` (error 20)

> **Key lesson:** trust does not come from the certificate itself. It comes from someone **choosing to install the root** in a trust store.

---

## 2. What is inside a certificate

```
+----------------------------------------------------+
|                    server.crt                      |
|                                                    |
|  PART 1: THE DATA                                  |
|    Subject:     CN=localhost                       |
|    SAN:         localhost, 127.0.0.1               |
|    Issuer:      My Lab CA                          |
|    Valid:       Dec 3, 2026 to Mar 3, 2027         |
|    Public key:  (the SERVER's public key)          |
|                                                    |
|  PART 2: HOW IT WAS SIGNED                         |
|    Algorithm:   sha256WithRSAEncryption            |
|                                                    |
|  PART 3: THE SIGNATURE                             |
|    3a:f1:9c:...  (made by the CA's PRIVATE key)    |
+----------------------------------------------------+
```

The **signature is inside the certificate**. It is not a separate file.

---

## 3. Step 1: Look at a real certificate

### Command

```bash
openssl s_client -connect example.com:443 -servername example.com </dev/null
```

| Piece | Meaning |
|---|---|
| `openssl s_client` | Acts like a browser making a secure connection |
| `-connect example.com:443` | Connect to `example.com` on port 443 (the HTTPS port) |
| `-servername example.com` | Says which site I want (needed when one server hosts many sites) |
| `</dev/null` | Gives empty input so the command ends by itself |

### Three things to look for in the output

- `Certificate chain` lists the certificates the server sent
- `-----BEGIN CERTIFICATE-----` is the certificate itself, as text
- `Verification: OK` (or `Verify return code: 0 (ok)`) means my computer trusts it

### Read just the main fields

```bash
openssl s_client -connect example.com:443 -servername example.com </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates
```

| Field | Question it answers |
|---|---|
| **subject** | Who is this certificate for? |
| **issuer** | Who signed it? |
| **notBefore / notAfter** | When is it valid? |
| **SAN** (Subject Alternative Name) | Which exact hostnames can use it? |

### Example: a real chain

```
Verification: OK
Verify return code: 0 (ok)
```

| # | Subject | Issuer | Role |
|---|---|---|---|
| 0 | `example.com` | Cloudflare TLS Issuing ECC CA 3 | Leaf |
| 1 | Cloudflare TLS Issuing ECC CA 3 | SSL.com TLS Transit ECC CA R2 | Intermediate |
| 2 | SSL.com TLS Transit ECC CA R2 | SSL.com TLS ECC Root CA 2022 | Intermediate |
| 3 | SSL.com TLS ECC Root CA 2022 | AAA Certificate Services (Comodo) | Cross-signed root |

```
example.com
   signed by -> Cloudflare TLS Issuing ECC CA 3
        signed by -> SSL.com TLS Transit ECC CA R2
             signed by -> SSL.com TLS ECC Root CA 2022
                  signed by -> AAA Certificate Services  (already in my trust store)
```

**Why a "cross-signed" root?** SSL.com's own 2022 root is newer, so some older devices don't trust it yet. An older, widely trusted root (AAA Certificate Services, from Comodo) signed it too, so those devices can still verify the chain.

Other details:

- Valid about 90 days (Nov 24, 2026 to Feb 22, 2027).
- Key type is **EC (elliptic curve)**, only 256 bit, but about as strong as 3072-bit RSA.
- `X25519MLKEM768` is a **post-quantum hybrid key exchange**, built to resist future quantum computers.

### Why verification can fail

`Verification: OK` happens when the chain ends at a root in the trust store. If not, OpenSSL says error 20 (`unable to get local issuer certificate`). Common causes:

| Cause | Example |
|---|---|
| The CA is private or unknown to this tool | A company CA, or the lab CA I build below |
| The certificate is self-signed | Subject and issuer are the same |
| The server forgot to send an intermediate | Chain has a gap |

Every signature in the chain can be perfectly valid and it still fails if the **root is not trusted**.

It is like a passport from a country the border officer doesn't recognise. It may be genuine, but the officer has no reason to trust that government.

---

## 4. Step 2: Build my own CA

I now play the role of a CA that signs certificates.

### 4.1 Create a practice folder

```bash
mkdir -p ~/cert-lab && cd ~/cert-lab
pwd
```

### 4.2 Create the CA's private key

```bash
openssl genrsa -out ca.key 4096
```

- `4096` is the key size in bits (bigger is slower but stronger). A CA key lives a long time, so it gets a big one.
- Creates `ca.key`, about 3 KB.

> **Protect `ca.key`.** Anyone who has it can create certificates that look like they came from my CA. In real life CA keys are encrypted or kept in secure hardware, and never committed to git.

### 4.3 Create the CA's root certificate (self-signed)

A root has nobody above it to sign it, so it **signs itself**.

```bash
openssl req -x509 -new -key ca.key -sha256 -days 365 -subj "/CN=My Lab CA" -out ca.crt
```

| Piece | Meaning |
|---|---|
| `openssl req` | Tool for certificate requests |
| `-x509` | Output a finished certificate, not just a request |
| `-new` | Create a new one |
| `-key ca.key` | Sign it with this private key (the "seal stamp") |
| `-sha256` | Hash algorithm used in the signature |
| `-days 365` | Valid for one year |
| `-subj "/CN=My Lab CA"` | The name (`CN` = Common Name) |
| `-out ca.crt` | Save the certificate as `ca.crt` |

### 4.4 Read it

```bash
openssl x509 -in ca.crt -noout -subject -issuer -dates
```

```
subject=CN=My Lab CA
issuer=CN=My Lab CA
notBefore=Dec  2 10:10:26 2026 GMT
notAfter=Dec  2 10:10:27 2027 GMT
```

```bash
openssl x509 -in ca.crt -noout -ext basicConstraints
```

```
X509v3 Basic Constraints: critical
    CA:TRUE
```

- **Subject = issuer** means self-signed, which is what a root is.
- `CA:TRUE` means this certificate is allowed to sign other certificates.

### Why is a root signed by itself?

Because it is the **top of the chain**, so there is no higher authority.

A self-signed signature proves nothing on its own. Anyone can make one in seconds. A root is trusted only because **someone put it in a trust store on purpose**:

| Root | Who installed it |
|---|---|
| SSL.com, DigiCert, Let's Encrypt | Microsoft, Apple, Google, Mozilla (after audits) |
| My Lab CA | Me, if I choose to |

---

## 5. Step 3: Issue a certificate for localhost

Three stages, same as the real world:

| Stage | Real world | In my lab |
|---|---|---|
| 1. Make a key pair | Site owner makes a private key | `server.key` |
| 2. Send a request | Owner sends a **CSR** (Certificate Signing Request) | `server.csr` |
| 3. CA signs it | CA signs with **its** private key | `server.crt` |

The CA **never sees the server's private key**. It only sees the CSR, which holds the public key.

```
     WEBSITE OWNER                                   CA
     -------------                                   --
 1. Make a key pair
    server.key (secret)
    server public key
          |
          v
 2. Make a CSR  ------------------------------->  3. CA receives the CSR
    (public key + name "localhost")                   (it never sees server.key)
    server.csr                                           |
                                                         v
                                                  4. CA checks the request and
                                                     SIGNS the data using
                                                     ca.key (CA PRIVATE key)
                                                         |
 6. Website installs server.crt  <-----------------  5. CA returns server.crt
    and keeps server.key secret                          (data + signature)
```

### 5.1 Server's private key

```bash
openssl genrsa -out server.key 2048
```

This key belongs to the **website**, not the CA.

### 5.2 Create the CSR

```bash
openssl req -new -key server.key -subj "/CN=localhost" -out server.csr
```

No `-x509` here, so it makes a **request**, not a finished certificate.

### 5.3 Extensions file (SAN)

Browsers ignore `CN` and check the **SAN**, so it must be set.

```bash
printf "subjectAltName=DNS:localhost,IP:127.0.0.1\nbasicConstraints=CA:FALSE\n" > san.ext
cat san.ext
```

```
subjectAltName=DNS:localhost,IP:127.0.0.1
basicConstraints=CA:FALSE
```

- `subjectAltName` lists the names the certificate is valid for.
- `CA:FALSE` means it cannot sign other certificates (it is a leaf).

### 5.4 Have the CA sign it

```bash
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 90 -sha256 -extfile san.ext
```

| Piece | Meaning |
|---|---|
| `-req -in server.csr` | Read this request |
| `-CA ca.crt` | The issuer's certificate (who is signing) |
| `-CAkey ca.key` | The issuer's private key (the seal stamp) |
| `-CAcreateserial` | Give it a unique serial number (creates `ca.srl`) |
| `-out server.crt` | Save the signed certificate |
| `-days 90` | Valid for 90 days |
| `-extfile san.ext` | Add the extensions from the file |

### 5.5 Read what I made

```bash
openssl x509 -in server.crt -noout -subject -issuer -dates -ext subjectAltName
```

```
subject=CN=localhost
issuer=CN=My Lab CA
notBefore=Dec  3 06:58:07 2026 GMT
notAfter=Mar  3 06:58:07 2027 GMT
X509v3 Subject Alternative Name:
    DNS:localhost, IP Address:127.0.0.1
```

| | `ca.crt` | `server.crt` |
|---|---|---|
| Subject | My Lab CA | localhost |
| Issuer | My Lab CA | **My Lab CA** |
| Self-signed? | Yes | **No** |

I built a mini chain: `localhost` signed by `My Lab CA`, just like `example.com` signed by `Cloudflare TLS Issuing ECC CA 3`.

---

## 6. How signing and verifying work

This is the part that confuses most people, so take it slowly.

> The CA signs with its **private key**. Anyone checks with the CA's **public key**.

### How the CA signs (uses the private key)

```
   Certificate DATA
   (subject, SAN, dates, server public key, ...)
          |
          v
    +-----------+
    |  SHA-256  |   <- turns the data into a short fingerprint
    +-----------+
          |
          v
   HASH:  9f2c...a1   (fingerprint of the data)
          |
          v
    +----------------------------+
    |  Lock the hash with the    |
    |  CA PRIVATE key (ca.key)   |   <- only the CA can do this
    +----------------------------+
          |
          v
   SIGNATURE  3a:f1:9c:...
          |
          v
   Attached to the certificate  ->  server.crt
```

(Simplified: real signing uses padding and other details, but this is the idea.)

### How the browser verifies (uses the CA public key)

Verification answers one question: **did the CA really sign this exact data?**

```
        server.crt arrives at the browser
                      |
         +------------+-------------+
         |                          |
         v                          v
    DATA part                 SIGNATURE part
         |                          |
         v                          v
   +-----------+          +------------------------+
   |  SHA-256  |          | Unlock with the CA     |
   +-----------+          | PUBLIC key (from       |
         |                | ca.crt / trust store)  |
         v                +------------------------+
   HASH A                           |
   (made by browser)                v
         |                   HASH B
         |                   (the hash the CA made)
         |                          |
         +-----------+--------------+
                     |
                     v
              Are A and B equal?
               /             \
             YES              NO
              |                |
              v                v
     CA really signed     Data was changed, OR
     this exact data.     the CA never signed it.
     Nothing was edited.  VERIFICATION FAILS.
```

Only the CA's public key can unlock a signature made by the CA's private key. That is how the browser knows the signature is genuine.

### What the CA public key gives me

| Guarantee | Meaning |
|---|---|
| **Authenticity** | The CA really signed this |
| **Integrity** | Nobody has edited the certificate since |

### Tampering example

Someone edits `server.crt` and changes `localhost` to `bank.com`.

```
   Edited DATA (bank.com)  ->  SHA-256  ->  HASH A  = 77be...  (NEW)

   Original SIGNATURE      ->  CA public key  ->  HASH B = 9f2c...  (OLD)

   HASH A  is not equal to  HASH B   ->   REJECTED
```

The attacker cannot make a new valid signature, because they do not have `ca.key`.

### See the signature yourself

```bash
openssl x509 -in server.crt -noout -text | tail -n 20
```

At the bottom you will see `Signature Algorithm: sha256WithRSAEncryption` and `Signature Value:` followed by hex bytes. Those bytes are the signature the browser checks.

---

## 7. Step 4: Verify the certificate

A client asks two questions:

1. **Is the signature valid?** Was it really signed by the issuer's private key?
2. **Do I trust the issuer?** Is the issuer's certificate in my trust store?

### Verify with my CA (passes)

```bash
openssl verify -CAfile ca.crt server.crt
```

```
server.crt: OK
```

`-CAfile ca.crt` means "trust this one root, and only this one."

### Verify without my CA (fails)

```bash
openssl verify server.crt
```

```
CN=localhost
error 20 at 0 depth lookup: unable to get local issuer certificate
error server.crt: verification failed
```

| Command | Trust store used | Result |
|---|---|---|
| `openssl verify -CAfile ca.crt server.crt` | Only my CA | OK |
| `openssl verify server.crt` | OpenSSL's default list | Error 20 |

> Same certificate, two answers. Trust depends on **who is checking and what they have been told to trust**.

### Optional: read every field

```bash
openssl x509 -in server.crt -noout -text
```

Look for: `Issuer`, `Validity`, `Subject`, `Public-Key: (2048 bit)`, `Subject Alternative Name`, `Basic Constraints: CA:FALSE`, `Signature Algorithm: sha256WithRSAEncryption`.

---

## 8. Step 5: Run an HTTPS server on localhost

Two terminals, two roles.

| Role | Terminal | Job |
|---|---|---|
| **Server** | Terminal 1 | Shows `server.crt`, proves it owns `server.key` |
| **Client** | Terminal 2 | Connects and decides whether to trust it |

### Terminal 1: start the server

```bash
cd ~/cert-lab
openssl s_server -accept 8443 -cert server.crt -key server.key -www
```

| Piece | Meaning |
|---|---|
| `openssl s_server` | A small test HTTPS server built into OpenSSL |
| `-accept 8443` | Listen on port 8443 (443 needs admin rights) |
| `-cert server.crt` | The certificate it shows clients |
| `-key server.key` | The private key that proves ownership |
| `-www` | Reply to web requests with a simple status page |

It prints `ACCEPT` and waits. Leave it running. If the port is busy, use `9443` everywhere.

### Terminal 2: connect WITHOUT trusting my CA (fails)

```bash
curl https://localhost:8443/
```

```
curl: (60) SSL certificate problem: unable to get local issuer certificate
```

The connection is encrypted and the certificate is properly signed, but curl doesn't know my CA.

### Terminal 2: connect WHILE trusting my CA (works)

```bash
cd ~/cert-lab
curl --cacert ca.crt https://localhost:8443/
```

`--cacert ca.crt` tells curl: "for this request, trust this root." curl uses the CA's public key inside `ca.crt` to verify the signature on `server.crt`.

### See the handshake

```bash
curl -v --cacert ca.crt https://localhost:8443/ 2>&1 | head -n 30
```

Look for:

- `SSL connection using TLSv1.3 / ...` (protocol and cipher agreed)
- `subject: CN=localhost`
- `issuer: CN=My Lab CA`
- `SSL certificate verify ok.` (the moment the client accepted my chain)

### Summary

| Command | Result | Why |
|---|---|---|
| `curl https://localhost:8443/` | Fails (error 60) | My CA is not in curl's trust store |
| `curl --cacert ca.crt https://localhost:8443/` | Works | I told curl to trust my CA |

**A valid chain is trusted only by clients that have been told to trust the root.**

Stop the server with **Ctrl+C** in Terminal 1 when done.

---

## 9. The chain of trust

A browser does not trust the website directly. It follows the chain up to something it already trusts.

```
   server.crt  (leaf)
       signed by Intermediate CA
            |
            |   Browser checks this signature using
            |   the Intermediate CA's PUBLIC key
            v
   Intermediate CA certificate
       signed by Root CA
            |
            |   Browser checks this signature using
            |   the Root CA's PUBLIC key
            v
   Root CA certificate  (self-signed)
            |
            v
   Is this root in my TRUST STORE?
        /              \
      YES               NO
       |                 |
  Verification OK   "unable to get local issuer
                     certificate"  (error 20)
```

**Two separate checks happen:**

| Check | Question | Done by |
|---|---|---|
| **Signature check** | Is each certificate truly signed by the next one up? | Math with public keys |
| **Trust check** | Is the root at the top one I already trust? | Looking in the trust store |

Error 20 means the **trust check** failed. The signatures can all be perfectly valid.

---

## 10. Two uses of keys and the full connection

Do not mix up the two uses of keys.

```
   USE 1: SIGNING THE CERTIFICATE       USE 2: PROVING OWNERSHIP
   ------------------------------       ------------------------
   Done by:   the CA                    Done by:   the website
   Uses:      CA PRIVATE key            Uses:      SERVER PRIVATE key
   Checked    CA PUBLIC key             Checked    SERVER PUBLIC key
   with:                                with:      (inside server.crt)
   Proves:    "the CA vouches for       Proves:    "I really own this
               this certificate"                    certificate"
   When:      Once, when issued         When:      Every new connection
```

Anyone can copy a public certificate. Only the real owner has `server.key`, so only the real owner can pass the ownership proof.

### The full connection, start to finish (TLS handshake)

```
   BROWSER                                              WEBSITE
   -------                                              -------
 1. "Hello, I want localhost"  ----------------------->
                                                   2. Sends server.crt
                              <-----------------------    (+ any intermediates)

 3. CHECK THE CERTIFICATE
    a. Signature valid? (CA public key)
    b. Chain ends at a trusted root? (trust store)
    c. Not expired? (dates)
    d. Name in the SAN? (localhost)
    Any "no"  ->  connection stopped with an error

 4. "Prove you own it"        ----------------------->
                                                   5. Signs the handshake with
                              <-----------------------    server.key (SERVER PRIVATE)

 6. Check that proof with the server public key
    (from server.crt)

 7. Both sides agree on a shared secret session key
              <========= encrypted traffic =========>
```

---

## 11. Practice: break things on purpose

Predict the result first, then run it. Keep the server from Step 5 running in Terminal 1.

### Break 1: wrong hostname

```bash
curl --cacert ca.crt --resolve test.local:8443:127.0.0.1 https://test.local:8443/
```

Fails. The CA, signature and dates are fine, but `test.local` is **not in the SAN**.

### Break 2: wrong CA

```bash
openssl genrsa -out evil.key 2048
openssl req -x509 -new -key evil.key -sha256 -days 365 -subj "/CN=Evil CA" -out evil.crt
openssl verify -CAfile evil.crt server.crt
```

Fails. `evil.crt` is a valid certificate, but it did **not sign** `server.crt`, so its public key cannot verify the signature.

### Break 3: expired and not yet valid

```bash
openssl x509 -in server.crt -noout -dates
openssl verify -CAfile ca.crt -attime 1900000000 server.crt   # a date in 2030: expired
openssl verify -CAfile ca.crt -attime 1700000000 server.crt   # a date in 2023: not yet valid
```

`-attime` makes OpenSSL pretend it is a different date, so there is no need to wait.

### Break 4: skip verification

```bash
curl -k https://localhost:8443/
```

Works, but `-k` **turns off the check**. The connection is still encrypted, but it is not safe: curl would accept a fake server, so an attacker in the middle could read or change the traffic.

---

## 12. Common mix-ups

| Mix-up | Correct version |
|---|---|
| "The CA's public key signs the certificate." | The CA's **private** key signs. The **public** key checks. |
| "The website's private key signs its own certificate." | The **CA** signs it. The server key is used later to prove ownership. |
| "The CA sees my private key." | The CA only sees the **CSR**, which holds the public key. |
| "A self-signed root proves itself." | It proves nothing. It is trusted only because someone **installed it**. |
| "Error 20 means the signature is bad." | It means the **root is not trusted**. The signatures may be fine. |
| "The website's certificate is in my trust store." | Only **root CAs** are in the trust store. |
| "`-k` still verifies, just more quietly." | `-k` **skips verification**. It is encrypted but not safe. |

---

## 13. Cheat sheet

| Goal | Command |
|---|---|
| See a site's chain and verify result | `openssl s_client -connect HOST:443 -servername HOST </dev/null` |
| Show subject, issuer, dates of a site | `... 2>/dev/null \| openssl x509 -noout -subject -issuer -dates` |
| Make a private key | `openssl genrsa -out NAME.key 2048` |
| Make a self-signed root CA | `openssl req -x509 -new -key ca.key -sha256 -days 365 -subj "/CN=My Lab CA" -out ca.crt` |
| Make a CSR | `openssl req -new -key server.key -subj "/CN=localhost" -out server.csr` |
| Sign a CSR with my CA | `openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 90 -sha256 -extfile san.ext` |
| Read a certificate | `openssl x509 -in FILE.crt -noout -subject -issuer -dates -ext subjectAltName` |
| Read everything | `openssl x509 -in FILE.crt -noout -text` |
| Verify against my CA | `openssl verify -CAfile ca.crt server.crt` |
| Start test HTTPS server | `openssl s_server -accept 8443 -cert server.crt -key server.key -www` |
| Connect trusting my CA | `curl --cacert ca.crt https://localhost:8443/` |

### Files in my lab

| File | What it is | Secret? |
|---|---|---|
| `ca.key` | CA private key | **Yes** |
| `ca.crt` | CA certificate (public) | No |
| `ca.srl` | Serial number counter | No |
| `server.key` | Server private key | **Yes** |
| `server.csr` | Signing request | No |
| `san.ext` | Extensions (SAN) file | No |
| `server.crt` | Server certificate (public) | No |

---

## 14. Glossary

| Term | Simple meaning |
|---|---|
| **Certificate** | A signed document saying "this public key belongs to this name" |
| **CA (Certificate Authority)** | A trusted party that signs certificates |
| **Root CA** | Top of the chain; signs itself; trusted because it is in a trust store |
| **Intermediate CA** | A CA signed by a root (or another intermediate) that signs leaf certificates |
| **Leaf certificate** | The website's own certificate at the bottom of the chain |
| **Self-signed** | Subject and issuer are the same |
| **Cross-signed** | A CA certificate signed by a second, older CA so older devices can trust it |
| **Trust store** | The list of root CAs a computer or program trusts |
| **CSR** | Certificate Signing Request: "please sign my public key for this name" |
| **SAN** | Subject Alternative Name: the list of hostnames or IPs the certificate is valid for |
| **CN** | Common Name: the old name field; browsers now check SAN |
| **Private key** | Secret key that signs; never shared |
| **Public key** | Shareable key that checks signatures |
| **Hash** | A short fingerprint of data; change the data and the hash changes |
| **Signature** | A hash locked with a private key, stored inside the certificate |
| **RSA / EC** | Two kinds of keys. EC gives the same strength with smaller keys |
| **TLS handshake** | The opening exchange where client and server agree on encryption and the client checks the certificate |
| **Error 20 / error 60** | "Unable to get local issuer certificate": the root is not in the trust store (OpenSSL / curl) |

---

## 15. One-minute summary

1. A certificate is a website's **public key + name**, signed by a CA.
2. The CA signs with its **private key**. Anyone checks with the CA's **public key**.
3. The check proves two things: the **CA really signed it**, and **nothing was edited**.
4. The browser follows the chain up to a **root** it already trusts (the **trust store**).
5. If the root is unknown, you get **error 20**, even if every signature is valid.
6. Separately, the website proves it owns the certificate using **its own private key**.
7. `--cacert ca.crt` and `-CAfile ca.crt` just add my CA's public key to the roots to trust. `-k` skips the check entirely and is not safe.

---

## What next

- Mutual TLS (mTLS): the client also shows a certificate
- Revocation: CRL and OCSP
- Certificate Transparency logs (search a domain on crt.sh)
- Real certificates with Let's Encrypt, certbot or Caddy (ACME protocol)
- Install my CA into the OS trust store so browsers accept it