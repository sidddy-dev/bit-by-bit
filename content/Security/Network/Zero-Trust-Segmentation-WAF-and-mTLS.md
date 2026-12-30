---
title: "Network security: zero trust, segmentation, WAF and mTLS"
date: 2026-12-29
tags: security, networking, zero-trust, mtls, interview
---

An attacker compromises one small internal tool. Because it sits "inside the network", it can reach the databases, the deployment system and every other service. Why did one foothold open everything?

The short answer: do not trust a request because of **where it comes from**. **Segment** the network, require every service to **prove its identity** (mutual TLS or tokens), authorise each request and filter what enters and what leaves.

## Why it matters

Network design is a part of most security discussions. Interviewers want layers and a plan for after one layer fails.

This builds on [TLS and mutual TLS](../../Networking/TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md), [VPC networking](../../AWS/Networking/VPC-Networking-Subnets-Routing-and-Security.md) and [network policy](../../Kubernetes/Networking/Services-DNS-kube-proxy-and-Network-Policy.md).

## The pieces involved

```mermaid
flowchart LR
    I(["Internet"]) --> E["Edge: DDoS protection, WAF"]
    E --> G["Gateway: TLS, authentication"]
    G --> A["Service A"]
    A -->|mTLS and authorisation| B["Service B"]
    B --> D[("Data, private")]
```

| Control | Does | Does not |
|---|---|---|
| Firewall, security group | Allow or block by address and port | Understand the request |
| Network policy | Limit pod to pod traffic | Prove identity |
| WAF | Block known bad HTTP patterns | Fix the vulnerability |
| mTLS | Encrypt and identify both ends | Decide what a caller may do |
| Egress filtering | Limit where workloads can connect | Stop abuse of allowed destinations |

## Zero trust

Verify explicitly, give least privilege and assume breach. In practice: strong identity for users, devices and services, policy checked per request and no broad "internal" trust. It is a direction, reached in steps.

## Segmentation

Separate by sensitivity and function. Default deny, then allow named flows. Restrict **outbound** traffic too: it limits data theft and attacker tools.

## WAF

It inspects HTTP and can block injection attempts or abusive rates. Run new rules in **count** mode first. It buys time but is not a substitute for fixing code.

## Mutual TLS

Both sides present certificates from a trusted authority. A service mesh or platform can issue and rotate them. Expiry and rotation are the usual failures.

## Hands-on lab

Goal: require a client certificate and see who is refused.

You need Python 3 and OpenSSL.

```bash
LAB=$(mktemp -d)
cd "$LAB"
ca() { openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=$1" -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout $1.key -out $1.pem 2>/dev/null; }
leaf() { # name, signing CA
  openssl req -newkey rsa:2048 -nodes -subj "/CN=$1" -keyout $1.key -out $1.csr 2>/dev/null
  printf 'subjectAltName=DNS:%s\nbasicConstraints=CA:FALSE\nauthorityKeyIdentifier=keyid\n' "$1" > $1.ext
  openssl x509 -req -in $1.csr -CA $2.pem -CAkey $2.key -CAcreateserial -days 1 -extfile $1.ext -out $1.pem 2>/dev/null
}
ca company-ca; ca other-ca
leaf localhost company-ca; leaf orders company-ca; leaf reports company-ca; leaf intruder other-ca

cat > mtls.py <<'EOF'
import socket, ssl, threading

server_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH, cafile="company-ca.pem")
server_ctx.load_cert_chain("localhost.pem", "localhost.key")
server_ctx.verify_mode = ssl.CERT_REQUIRED

listener = socket.create_server(("127.0.0.1", 0))
port = listener.getsockname()[1]

def serve():
    while True:
        raw, _ = listener.accept()
        try:
            with server_ctx.wrap_socket(raw, server_side=True) as conn:
                name = dict(x[0] for x in conn.getpeercert()["subject"])["commonName"]
                conn.sendall(b"200 hello orders" if name == "orders" else f"403 {name} is not allowed".encode())
        except (ssl.SSLError, OSError):
            raw.close()

threading.Thread(target=serve, daemon=True).start()

def call(client):
    ctx = ssl.create_default_context(cafile="company-ca.pem")
    if client:
        ctx.load_cert_chain(f"{client}.pem", f"{client}.key")
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as raw:
            with ctx.wrap_socket(raw, server_hostname="localhost") as conn:
                reply = conn.recv(100)
                return reply.decode() if reply else "refused during handshake"
    except (ssl.SSLError, OSError):
        return "refused during handshake"

for client in (None, "intruder", "reports", "orders"):
    print(f"{str(client):9} -> {call(client)}")
EOF
python3 mtls.py
```

Expected: no certificate and a certificate from another authority are refused during the handshake. `reports` is authenticated but gets `403`. Only `orders` succeeds. Authentication and authorisation are separate steps.

### Break it

- Trust both authorities on the server and see who gets further.
- Issue a certificate that has already expired.
- Connect with `server_hostname="other"` and read why the client refuses.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Handshake failure | Missing chain, wrong CA, expiry | Certificate details |
| "CA cert does not include key usage" | Strict checking in newer libraries | Reissue the CA with that extension |
| Name mismatch | Subject alternative name | What the client asked for |
| WAF blocks real users | Rule too broad | Sampled requests |
| Timeouts after a policy | Flow not allowed, DNS forgotten | Flow logs |

## Production notes

- Automate certificate rotation and alarm on expiry.
- Keep rules as code with owners.
- Log denied traffic.
- Remove rules nobody can explain.

## Interview questions

### Basic

1. What is a WAF?
2. What does mTLS add to TLS?

### Intermediate

3. What is zero trust?
4. Why filter outbound traffic?

### Senior and staff

5. Secure service to service traffic for 300 services.
6. How do you segment without breaking everything?

### Scenario

7. One service is compromised. What stops it spreading?

## Answer outlines

### 1. WAF

A filter for HTTP requests based on rules.

### 2. mTLS

The server also verifies the client.

### 3. Zero trust

No implicit trust from network location.

### 4. Egress

To stop data leaving and attacker downloads.

### 5. At scale

Workload identity, a mesh or shared libraries, automated certificates, authorisation policy, gradual enforcement and observability.

### 6. Segment

Observe flows, write policy, audit mode, enforce by zone and keep a quick rollback.

### 7. Spread

Segmentation, identity checks, least privilege, egress limits, hardened workloads and detection.

## Quick recall

- Location is not identity.
- Default deny.
- mTLS authenticates; policy authorises.
- Filter outbound.
- WAF buys time.

Review these after 1, 3, 7, 21 and 60 days:

1. Three principles of zero trust?
2. What does a security group not see?
3. Why count mode?
4. What breaks mTLS most often?
5. Why did `reports` get 403?

## Wrapping up and further reading

Assume an attacker is already on one machine and draw where they can go next. Then remove those arrows.

Further reading:

- [NIST SP 800-207: zero trust architecture](https://csrc.nist.gov/pubs/sp/800/207/final)
- [OWASP: web application firewall](https://owasp.org/www-community/Web_Application_Firewall)
- [Python: ssl module](https://docs.python.org/3/library/ssl.html)
