---
title: SSH Host Key Verification
date: 2026-12-08
---

# SSH Host Key Verification, Explained Simply

## 1. The big picture

You want to download (clone) code from a server far away. Two questions must be answered first:

1. **Is this really the server I meant to talk to?** (host key)
2. **Is this person allowed in?** (your user key or password)

```mermaid
flowchart LR
    A[Your computer] -->|1. Prove you are the real server| B[Server]
    B -->|2. Now prove who you are| A
    A -->|3. Both checks pass| C[Code is cloned]
```

**Real-life example:** before handing your bank card to someone at the door claiming to be from your bank, you check *their* ID. Only then do you show yours.

## 2. What is SSH?

**SSH (Secure Shell)** creates a locked, private tunnel between two computers. Others on the network can see that you are connected, but cannot read what you send. Git often uses SSH to move code.

## 3. Keys and fingerprints

A **key pair** has two parts:

| Part | Think of it as | Who sees it |
|---|---|---|
| Private key | Your secret signature | Only the owner |
| Public key | A sample used to check that signature | Anyone |

There are two different key pairs involved:

| Key pair | Belongs to | Proves |
|---|---|---|
| Host key | The server | "I am the real server" |
| User key | You | "I am an allowed user" |

A **fingerprint** is a short summary of a public key, easier to compare than the whole key:

```
SHA256:g9JqAOGXW49iQcdrLYzq1JN1XoKbwMxthLCrpvQaTMI
```

## 4. The `known_hosts` file

This file, at `~/.ssh/known_hosts`, is your computer's **address book of server identities**. Each line records a server and its public key:

```
example.com ssh-rsa AAAAB3NzaC1yc2E...
```

Server names are sometimes stored scrambled (hashed), so a line may not be readable.

## 5. First connection

SSH has never seen the server, so it asks you:

```
The authenticity of host 'example.com' can't be established.
RSA key fingerprint is SHA256:....
Are you sure you want to continue connecting (yes/no)?
```

Compare the fingerprint with one published by the provider or your admin. If you type `yes`, the key is saved. Trusting what you see the first time is called **TOFU (Trust On First Use)**.

## 6. Later connections

```mermaid
flowchart TD
    A[Connect to server] --> B{Server already in known_hosts?}
    B -->|No| C[Ask you to check the fingerprint]
    C -->|You accept| D[Save key]
    C -->|You refuse| X[Stop]
    B -->|Yes| E{Same key as saved?}
    E -->|Yes| F[Continue to your login]
    E -->|No| G[WARNING and stop]
    D --> F
```

(With strict checking turned on, an unknown server is refused without asking.)

## 7. The warning

```
WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!
...
Offending RSA key in /Users/siddharth.singh/.ssh/known_hosts:4
Host key verification failed.
```

| Message | Meaning |
|---|---|
| Identification has changed | The key differs from the saved one |
| Offending key ... `:4` | The old key is on line 4 |
| Verification failed | SSH refused to continue |
| Could not read from remote repository | Git could not connect, so nothing was cloned |

**Real-life example:** your friend's number is saved, but a stranger's voice answers. Maybe your friend changed numbers, or maybe someone is pretending. You check another way.

## 8. Why would a key change?

**Harmless:** the server was rebuilt or moved, or the provider replaced its keys.

**Dangerous:** a **man-in-the-middle (MITM)** attack.

```
Normal:   You  <---------------->  Real server

Attack:   You  <---->  Attacker  <---->  Real server
                       (can read or change data
                        if you trust its key)
```

The warning alone cannot tell you which case it is.

## 9. How to fix it safely

**Step 1: Verify.** Get the correct fingerprint from a separate trusted source (official documentation, support, or your admin). If it does not match, **stop**.

**Step 2: Remove the old key.**

```bash
ssh-keygen -R svn-15816.prod.hosting.acquia.com
```

**Step 3: Clone again.**

```bash
git clone eesidsingh@svn-15816.prod.hosting.acquia.com:eesidsingh.git
```

**Step 4:** Type `yes` only if the fingerprint shown matches the verified one.

**Do not** use `StrictHostKeyChecking no` to silence the warning. It weakens your protection.

## 10. Do not mix up these errors

| Error | Problem | What to check |
|---|---|---|
| `Host key verification failed` | The server's identity is not trusted | Fingerprint and `known_hosts` |
| `Permission denied (publickey)` | The server rejected your key | Your public key is added to your account |

## 11. Quick revision

- SSH = encrypted connection
- Host key = server's identity
- User key = your identity
- Fingerprint = short form of a key
- `known_hosts` = saved server identities
- Changed key = **verify first, then remove the old one**

## 12. Check yourself

1. Which file stores server keys?
2. What does a fingerprint help you do?
3. Should you delete the old key before or after verifying?

**Answers:** 1. `~/.ssh/known_hosts` 2. Compare keys easily 3. After