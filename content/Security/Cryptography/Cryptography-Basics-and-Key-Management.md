---
title: "Cryptography basics and key management"
date: 2026-12-29
tags: security, cryptography, interview
---

A database of users leaks. In one company the attacker reads most passwords within hours; in another almost none. Both "hashed the passwords". What differed?

The short answer: **hashing** is a one-way fingerprint, **encryption** can be reversed with a key, a **MAC** or **signature** proves who produced data and that it is unchanged. Passwords need a **slow, salted** hash, and every key needs a plan for storage and rotation.

## Why it matters

These ideas sit under TLS, tokens, signing and storage encryption. Interviewers check that you pick the right tool and do not invent your own.

For certificates and how these fit together on the web, read [TLS](../../Networking/TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md).

## The pieces involved

| Tool | Key | Gives | Examples |
|---|---|---|---|
| Hash | None | Integrity if the hash is trusted | SHA-256, SHA-3 |
| Password hash | Salt | Slow guessing | Argon2id, scrypt, bcrypt |
| MAC | Shared secret | Integrity and origin among holders | HMAC-SHA-256 |
| Symmetric encryption | Shared secret | Confidentiality | AES-GCM, ChaCha20-Poly1305 |
| Asymmetric encryption, key exchange | Key pair | Agreeing secrets without sharing one first | RSA, ECDH |
| Signature | Private key signs, public verifies | Origin anyone can check | Ed25519, ECDSA |

```mermaid
flowchart LR
    P["Plain data"] -->|key| E["Encrypt: AES-GCM"] --> C["Ciphertext and tag"]
    C -->|same key| D["Decrypt and verify"] --> P2["Plain data"]
```

## Public and private keys

A key **pair** is two linked values. You publish the **public** key and keep the **private** one.

- **Encryption:** anyone can encrypt with your public key; only your private key decrypts.
- **Signature:** only your private key can sign; anyone can verify with your public key.
- **Key exchange:** with Diffie-Hellman, two parties each combine their own private key with the other's public one and arrive at the same secret, which an eavesdropper cannot.

Public key operations are slow and handle small inputs, so real systems are **hybrid**: they use them to agree or protect a symmetric key, and that key encrypts the data.

One problem remains: how do you know a public key really belongs to who you think? Certificates signed by a trusted authority, or comparing fingerprints, answer it.

## Using them correctly

- Use **authenticated** encryption (GCM, ChaCha20-Poly1305), so tampering is detected.
- Never reuse a **nonce** with the same key.
- Encoding such as base64 is **not** encryption.
- Use the system's secure random generator.
- Compare secrets in **constant time**.
- Use a maintained library, and do not design algorithms.

### Passwords

A general hash is built to be fast, which helps attackers. A password hash is deliberately slow and memory hungry, and a unique **salt** stops precomputed tables and hides identical passwords.

## Key management

- Generate and keep keys in a KMS or hardware module where possible.
- **Envelope encryption:** data keys encrypt data, a master key encrypts data keys.
- Rotate on a schedule and on suspicion of exposure.
- Separate keys by purpose and environment.
- Know how to revoke, and what becomes unreadable if a key is destroyed.

Store data with the key version, so that old data can still be read during rotation.

Large quantum computers would break common public key methods; standards for **post-quantum** algorithms now exist and migration has begun.

## Hands-on lab

Goal: compare fast and slow hashing, detect tampering and verify a signature.

You need Python 3 and OpenSSL.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > crypto.py <<'EOF'
import hashlib, hmac, os, time

print("sha256 of 'cat':", hashlib.sha256(b"cat").hexdigest()[:16])
print("sha256 of 'cas':", hashlib.sha256(b"cas").hexdigest()[:16])

password = b"correct horse"
for label, fn in (("fast hash", lambda: hashlib.sha256(password).digest()),
                  ("slow hash", lambda: hashlib.pbkdf2_hmac("sha256", password, os.urandom(16), 600_000))):
    start = time.perf_counter()
    for _ in range(3):
        fn()
    print(f"{label}: {(time.perf_counter() - start) / 3 * 1000:9.3f} ms per guess")

a = hashlib.pbkdf2_hmac("sha256", password, os.urandom(16), 600_000)
b = hashlib.pbkdf2_hmac("sha256", password, os.urandom(16), 600_000)
print("same password, two salts, equal:", a == b)

key = os.urandom(32)
sign = lambda message: hmac.new(key, message, hashlib.sha256).digest()
tag = sign(b"pay 10")
print("genuine:", hmac.compare_digest(tag, sign(b"pay 10")))
print("tampered:", hmac.compare_digest(tag, sign(b"pay 1000")))
EOF
python3 crypto.py

openssl ecparam -genkey -name prime256v1 -noout -out private.pem
openssl ec -in private.pem -pubout -out public.pem 2>/dev/null
echo "release 1.0" > file.txt
openssl dgst -sha256 -sign private.pem -out file.sig file.txt
openssl dgst -sha256 -verify public.pem -signature file.sig file.txt
echo "extra" >> file.txt
openssl dgst -sha256 -verify public.pem -signature file.sig file.txt 2>/dev/null
```

Expected: one changed letter gives a completely different hash. The slow hash costs far more per guess. Two salts give two different results. The genuine MAC matches and the tampered one does not. The signature verifies, then fails after the file changes.

PBKDF2 is used because it is built in; prefer Argon2id or scrypt where available.

### Break it

- Lower the iteration count and estimate how many guesses a second that allows.
- Change one byte of `file.sig`.
- Explain why the MAC cannot prove to a third party who wrote the message.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Decryption fails | Wrong key, nonce or changed data | Key version, integrity |
| Signature invalid | Different bytes, such as line endings | Exactly what was signed |
| Login slow | Hash cost too high for the load | Tune cost, rate limit |
| Cannot read old data | Key removed during rotation | Key versions |

## Production notes

- Prefer platform services for keys.
- Never log keys or plain secrets.
- Keep an inventory of where each algorithm and key is used.
- Rehearse rotation.

## Interview questions

### Basic

1. Hashing or encryption?
2. What is a salt?

### Intermediate

3. MAC or signature?
4. Why not SHA-256 for passwords?

### Senior and staff

5. Design encryption for customer data with rotation.
6. How would you respond to a leaked signing key?

### Scenario

7. A developer stores passwords with reversible encryption "so support can read them". What do you say?

## Answer outlines

### 1. Difference

One way against reversible with a key.

### 2. Salt

Random per password value stored with the hash.

### 3. Difference

Shared secret against a key pair with public verification.

### 4. Speed

It allows billions of guesses on suitable hardware.

### 5. Design

Envelope encryption, KMS, key per tenant or purpose, versioned keys, rotation and audit.

### 6. Leaked

Revoke, issue a new key, find what was signed with it, redeploy verifiers and investigate.

### 7. Reversible

Nobody needs a user's password. Hash it and use a reset flow.

## Quick recall

- Hash, encrypt, sign are different.
- Slow salted hashes.
- Authenticated encryption.
- Never reuse a nonce.
- Plan rotation.

Review these after 1, 3, 7, 21 and 60 days:

1. What does a signature prove?
2. Why salt?
3. What does GCM add?
4. What is envelope encryption?
5. How do you rotate without breaking old data?

## Wrapping up and further reading

Choose the primitive from the property you need, then use a well maintained library for it.

Further reading:

- [OWASP: password storage cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [OWASP: key management cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)
- [NIST: post-quantum cryptography](https://csrc.nist.gov/projects/post-quantum-cryptography)
