---
title: "TLS in depth: handshake, SNI, ALPN and mutual TLS"
date: 2026-12-29
tags: networking, tls, mtls, sni, alpn, security, interview
---

One server address answers for dozens of websites, each with its own certificate. Your service refuses a partner's connection unless they show a certificate too. A call works from your laptop and fails from a container. How does all of that fit into one handshake?

The short answer is that TLS does three jobs at the start of a connection: agrees on secret keys, proves who the server is and, if asked, proves who the client is. A few small extensions carry the details, such as which site you want and which protocol you will speak.

## Why it matters

Certificate errors cause real outages, and interviewers expect you to walk through the handshake, explain mutual TLS and diagnose a failure. Service meshes and zero trust designs are built on it.

This article starts with certificates, then covers the handshake and how TLS is run. [Cryptography basics](../Security/Cryptography/Cryptography-Basics-and-Key-Management.md) explains public and private keys.

## The pieces involved

```mermaid
flowchart LR
    C["Client with a trust store"] -- "TLS" --> S["Server with certificate and private key"]
    C -. "client certificate, if asked" .-> S
    CA["Certificate authority"] -. "signs" .-> S
```

| TLS gives you | Meaning |
|---|---|
| Confidentiality | Others cannot read the data |
| Integrity | Changes to the data are detected |
| Authentication | You know who holds the other end |

It does not tell you that the other side is honest or that its application is secure. It protects the connection, not the data once it arrives.

## Certificates and the chain of trust

A certificate binds a **name** to a **public key**, and an issuer signs it. The server proves during the handshake that it holds the matching private key.

```mermaid
flowchart LR
    R["Root CA, in the client's trust store"] -->|signs| I["Intermediate CA"]
    I -->|signs| L["Server certificate"]
```

The server sends its own certificate and the intermediates. The client already has the roots. It checks that:

1. The signatures lead to a root it trusts.
2. The name it asked for is in the **Subject Alternative Name** list. A wildcard covers one label: `*.example.com` matches `api.example.com`, not `a.b.example.com`.
3. Today is between the start and end dates.
4. The certificate is allowed to be used for this purpose.

To see what a server presents and when it expires:

```bash
openssl s_client -connect example.com:443 -servername example.com </dev/null 2>/dev/null |
  openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

| Error | Usual cause |
|---|---|
| Certificate has expired | Renewal failed, or the process never reloaded |
| Name does not match | The name is missing from the alternative names, or the wrong certificate was served |
| Unable to get local issuer certificate | Missing intermediate, or a private root the client does not trust |
| Self-signed certificate | No authority signed it |
| Certificate is not yet valid | Wrong clock, or issued for the future |

## The TLS 1.3 handshake

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: ClientHello: versions, ciphers, key share, SNI, ALPN
    S-->>C: ServerHello: choice and key share
    Note over C,S: Both can now derive keys. What follows is encrypted
    S-->>C: EncryptedExtensions, including the ALPN choice
    S-->>C: CertificateRequest, only for mutual TLS
    S-->>C: Certificate, CertificateVerify, Finished
    C->>S: Certificate and CertificateVerify, if asked
    C->>S: Finished
    C->>S: Application data
```

1. The client guesses which key exchange the server supports and sends its half straight away. That guess is why one round trip is enough. If it guesses wrong, the server asks again, costing one more.
2. The server replies with its half. Each side combines its own secret with the other's public half and reaches the same result, without ever sending it.
3. The server sends its certificate and signs the handshake so far, proving it holds the private key.
4. Each side sends `Finished`, a check that nobody altered the earlier messages.

The keys made this way are temporary. If someone steals the server's private key later, they still cannot decrypt recorded traffic. This is forward secrecy.

The fast symmetric cipher, not the certificate, protects the data.

## TLS 1.2 against TLS 1.3

| | TLS 1.2 | TLS 1.3 |
|---|---|---|
| Round trips for a full handshake | Two | One |
| Key exchange | Several, including ones without forward secrecy | Ephemeral, plus pre-shared keys for resumption |
| Server certificate on the wire | Visible | Encrypted |
| Old ciphers | Can be configured | Removed |

TLS 1.0 and 1.1 are retired. Allow 1.3 and, where clients need it, a well configured 1.2.

## Resumption and early data

A full handshake costs signatures and a round trip. After one, the server can give the client a ticket. Next time the client presents it, and both skip the certificate. This is resumption.

TLS 1.3 also allows 0-RTT, sending data along with the first message. An attacker can copy that message and send it again, so use it only for requests that are safe to repeat, or leave it off.

When several servers share a name, they need to share the ticket keys for resumption to work, and those keys need protecting and rotating.

## SNI and ALPN

### Server Name Indication

The server must choose a certificate before any HTTP request arrives, so the client states the name it wants in the first message. This is SNI.

It is sent in the clear, so an observer can see which site you visit even though they cannot read the pages. A newer extension, Encrypted Client Hello, can hide it where client, server and DNS all support it.

A client that sends no SNI gets the server's default certificate, which often produces a name mismatch.

### Application-Layer Protocol Negotiation

In the same message the client lists protocols it speaks, such as `h2` and `http/1.1`, and the server picks one. This is ALPN. It chooses HTTP/2 without an extra round trip. HTTP/3 uses it too, inside QUIC.

## Mutual TLS

In ordinary TLS only the server proves who it is. In mutual TLS, mTLS, the client does as well, with its own certificate and private key.

```mermaid
flowchart TD
    H["Handshake"] --> C{"Client certificate signed by a trusted CA?"}
    C -->|No| R["Reject"]
    C -->|Yes| I["Read the identity from the certificate"]
    I --> A{"Is this identity allowed to do this?"}
    A -->|No| F["Forbidden"]
    A -->|Yes| OK["Serve the request"]
```

The last decision is the one people forget. A valid certificate says who is calling, not what they may do. Any certificate your authority has signed passes the first check.

It suits service to service traffic, where no human types a password. The hard part is not the handshake but the lifecycle: issuing, rotating and revoking certificates for many workloads. Service meshes and workload identity systems exist to automate it.

## Where TLS ends

| Arrangement | What happens | Trade-off |
|---|---|---|
| Terminate at the proxy | The proxy decrypts, sends plain traffic inward | Simple, inner network sees plain data |
| Re-encrypt | The proxy decrypts, then opens TLS to the backend | Protected inside, two sets of certificates |
| Pass through | A layer 4 balancer forwards the encrypted stream | End to end, no routing on the request, only on SNI |

When a proxy terminates mutual TLS, it usually passes the client's identity to the application in a header. The proxy must remove that header from incoming requests, and the application must accept it only from the proxy. Otherwise anyone can claim to be anyone.

## Trust stores, revocation and renewal

A client trusts what is in its trust store, and there is often more than one: the operating system, the language runtime and the browser may differ. A minimal container may have none at all. That explains many "works on my laptop" errors.

Revocation, cancelling a certificate before it expires, works unevenly. Clients may consult a published list or an online service called OCSP, or skip the check. Let's Encrypt turned its OCSP service off in August 2025 in favour of lists. This is one reason lifetimes keep getting shorter, which makes automated renewal essential.

Renewal is not finished until the running process has loaded the new certificate. Alert on what the server actually presents, not only on the file.

## Common mistakes

### Turning verification off

Wrong: `curl -k`, or `verify=False` in code, to get past an error. Right: add the correct authority to the trust store, or fix the certificate.

### Serving only the leaf certificate

Some clients fill the gap from a cache, others fail. Send the full chain.

### Trusting any valid client certificate

Wrong: allow every certificate from the company authority. Right: check the identity against what that caller may do.

### Forgetting the SNI when testing

Wrong: `openssl s_client -connect host:443` and trusting the certificate shown. Right: add `-servername`.

### Renewing without reloading

The new file sits on disk while the process serves the old certificate until it expires.

## Hands-on lab

Goal: watch SNI and ALPN, see what an observer can read, resume a session, set up mutual TLS and break the chain.

```mermaid
flowchart LR
    C["openssl and curl"] --> N["nginx on 8443"]
    N --> A["a.lab"]
    N --> B["b.lab"]
    N --> M["api.lab with client certificates"]
```

You need Docker. No special privileges are needed. Every certificate is made for the lab and thrown away with the container.

### Setup

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y nginx curl openssl tcpdump
```

Create a root, an intermediate, three server certificates and one client certificate:

```bash
mkdir -p /lab && cd /lab
echo "127.0.0.1 a.lab b.lab api.lab" >> /etc/hosts

key() { openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out $1.key 2>/dev/null; }
key root
openssl req -x509 -new -key root.key -days 30 -out root.crt -subj "/CN=Lab Root" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign"
key int
openssl req -new -key int.key -subj "/CN=Lab Intermediate" -out int.csr
printf "basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign\n" > int.ext
openssl x509 -req -in int.csr -CA root.crt -CAkey root.key -CAcreateserial -days 20 -extfile int.ext -out int.crt 2>/dev/null

issue() {  # file subject extensions
  key $1
  openssl req -new -key $1.key -subj "$2" -out $1.csr
  printf "$3\n" > $1.ext
  openssl x509 -req -in $1.csr -CA int.crt -CAkey int.key -CAcreateserial -days 10 -extfile $1.ext -out $1.crt 2>/dev/null
  cat $1.crt int.crt > $1.full.crt
}
issue a "/O=HiddenOrgA/CN=a.lab" "subjectAltName=DNS:a.lab\nextendedKeyUsage=serverAuth"
issue b "/O=HiddenOrgB/CN=b.lab" "subjectAltName=DNS:b.lab\nextendedKeyUsage=serverAuth"
issue api "/CN=api.lab" "subjectAltName=DNS:api.lab\nextendedKeyUsage=serverAuth"
issue client "/CN=billing-service" "extendedKeyUsage=clientAuth"
cat int.crt root.crt > ca-chain.crt
```

Run three sites on one port:

```bash
cat > nginx.conf <<'EOF'
pid /lab/nginx.pid;
error_log /lab/error.log info;
events {}
http {
    access_log /lab/access.log;
    ssl_protocols TLSv1.2 TLSv1.3;
    server {
        listen 8443 ssl http2 default_server;
        server_name a.lab;
        ssl_certificate /lab/a.full.crt;
        ssl_certificate_key /lab/a.key;
        location / { return 200 "site A over $ssl_protocol\n"; }
    }
    server {
        listen 8443 ssl http2;
        server_name b.lab;
        ssl_certificate /lab/b.full.crt;
        ssl_certificate_key /lab/b.key;
        location / { return 200 "site B over $ssl_protocol\n"; }
    }
    server {
        listen 8443 ssl http2;
        server_name api.lab;
        ssl_certificate /lab/api.full.crt;
        ssl_certificate_key /lab/api.key;
        ssl_client_certificate /lab/ca-chain.crt;
        ssl_verify_client on;
        ssl_verify_depth 2;
        location / { return 200 "hello $ssl_client_s_dn\n"; }
    }
}
EOF
nginx -c /lab/nginx.conf
```

### Step 1: one port, several certificates

```bash
for name in a.lab b.lab; do
  openssl s_client -connect 127.0.0.1:8443 -servername $name -CAfile root.crt </dev/null 2>/dev/null | grep -E '^subject=|Verify return code'
done
openssl s_client -connect 127.0.0.1:8443 -noservername -CAfile root.crt </dev/null 2>/dev/null | grep -E '^subject='
```

Expected: each name gets its own certificate. With no SNI you get the default, `a.lab`.

### Step 2: protocol and version

```bash
openssl s_client -connect a.lab:8443 -alpn h2,http/1.1 -CAfile root.crt </dev/null 2>/dev/null | grep -E 'ALPN|^New|Server Temp Key'
openssl s_client -connect a.lab:8443 -tls1_2 -CAfile root.crt </dev/null 2>/dev/null | grep -E '^New|Server Temp Key'
openssl s_client -connect a.lab:8443 -tls1_1 </dev/null 2>&1 | grep -oE 'no protocols available|alert [a-z ]+|Cipher is \(NONE\)' | head -2
```

Expected: `h2` chosen over TLS 1.3, then a TLS 1.2 cipher, then a refusal for TLS 1.1. In this lab setup the client itself declines to offer 1.1.

### Step 3: what an observer can read

```bash
for version in tls1_2 tls1_3; do
  tcpdump -i lo -U -w $version.pcap 'tcp port 8443' >/dev/null 2>&1 & T=$!
  sleep 1
  openssl s_client -connect a.lab:8443 -servername a.lab -$version </dev/null >/dev/null 2>&1
  sleep 1; kill $T; wait $T
  for text in a.lab HiddenOrgA; do
    if grep -aqF "$text" $version.pcap; then echo "$version: $text visible"; else echo "$version: $text hidden"; fi
  done
done
```

Expected: the server name is visible in both. The certificate's organisation is visible in TLS 1.2 and hidden in TLS 1.3.

### Step 4: resume a session

```bash
(printf 'GET / HTTP/1.0\r\nHost: a.lab\r\n\r\n'; sleep 1) | openssl s_client -connect a.lab:8443 -servername a.lab -CAfile root.crt -sess_out session.pem -ign_eof 2>/dev/null | grep -E '^New|^Reused'
openssl s_client -connect a.lab:8443 -servername a.lab -CAfile root.crt -sess_in session.pem </dev/null 2>/dev/null | grep -E '^New|^Reused'
```

Expected: `New` and then `Reused`. The first command waits briefly because TLS 1.3 sends tickets after the handshake.

### Step 5: mutual TLS

```bash
curl -sS --cacert root.crt https://api.lab:8443/
curl -sS --cacert root.crt --cert client.full.crt --key client.key https://api.lab:8443/
```

Expected: a 400 response saying no certificate was sent, then `hello CN=billing-service`. Now try a certificate with the same name that signed itself:

```bash
key rogue
openssl req -x509 -new -key rogue.key -days 5 -subj "/CN=billing-service" -out rogue.crt -addext "extendedKeyUsage=clientAuth"
curl -sS --cacert root.crt --cert rogue.crt --key rogue.key https://api.lab:8443/
grep -a 'client SSL certificate verify error' error.log | tail -1
```

Expected: rejected. The name means nothing without a signature from a trusted authority.

### Break it

Serve the certificate without its intermediate:

```bash
sed -i 's|/lab/a.full.crt|/lab/a.crt|' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
curl -sS --cacert root.crt https://a.lab:8443/
```

Expected: `unable to get local issuer certificate`, although the certificate is valid and you trust the root. Diagnose it before reading on:

```bash
openssl s_client -connect a.lab:8443 -servername a.lab -CAfile root.crt -showcerts </dev/null 2>/dev/null | grep -E '^ [0-9] s:|^   i:|Verify return code'
```

The server sends one certificate, issued by the intermediate, and the client has no way to link it to the root. Restore the full chain:

```bash
sed -i 's|/lab/a.crt;|/lab/a.full.crt;|' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
curl -sS --cacert root.crt https://a.lab:8443/
```

### Cleanup

Type `exit`. The container, keys and certificates are removed.

## A real incident: an old root expires

Let's Encrypt described this change in advance.

Background: its newer root, ISRG Root X1, was trusted by modern devices. To reach older ones, certificates could also be traced to an older root, DST Root CA X3, through a cross-signature. A cross-signature is a second signature that lets one certificate lead to two roots.

What happened: DST Root CA X3 expired on 30 September 2021.

```mermaid
flowchart TD
    L["Server certificate"] --> I["Intermediate"]
    I --> R["ISRG Root X1"]
    R --> O["Cross signed by DST Root CA X3, which expired"]
    R --> T["Trusted directly by up to date clients"]
```

Who was affected, according to Let's Encrypt:

- Older devices that did not trust the newer root would see certificate warnings, with an exception for older Android devices.
- Clients using OpenSSL 1.0.x could fail even though they trusted the newer root, because of a quirk in how the chain was checked.

The advice: check that all clients of your API trust the newer root, and use OpenSSL 1.1.0 or later.

Lessons:

- A certificate can be perfectly valid and still fail, because of how a particular client builds the chain.
- Know your oldest clients, especially devices that do not receive updates.
- Root expiry dates are published years ahead. Put them in your calendar.
- Test with the real client libraries, not only a browser.

Source: [Let's Encrypt: DST Root CA X3 expiration](https://letsencrypt.org/docs/dst-root-ca-x3-expiration-september-2021/).

## Troubleshooting

Certificate errors such as expiry and name mismatch are listed under certificates above. These are the handshake problems.

| Symptom | Likely cause | What to check |
|---|---|---|
| Wrong certificate returned | No SNI, or default server matched | Test with `-servername` |
| `no protocols available` or version alert | No shared TLS version | Both sides' minimum versions |
| Handshake failure alert | No shared cipher or curve | Server configuration, client age |
| Server asks for a certificate | Mutual TLS required | Client certificate, key and chain |
| `unknown ca` alert | The other side does not trust your issuer | Its CA bundle |
| Works in browser, fails in code | Different trust store or missing intermediate | What the server sends, CA bundle path |
| Fails right after start on a new machine | Clock is wrong | System time |
| HTTP/2 not used | ALPN not offered or not enabled | `-alpn h2` |

## At scale

### Cost

The expensive parts are full handshakes: signatures and round trips. Reuse connections, enable resumption and use elliptic curve keys, which make server signing cheaper than large RSA keys.

### Certificates as inventory

Keep a list of every certificate, its owner, where it is served and when it expires. Automate issuance and rotation, alert early and test the alert. Scan your endpoints, since lists drift from reality.

### Rotating an authority

Changing a certificate authority is harder than changing a certificate. First add the new authority to every trust store, then issue from it, and remove the old one only when nothing uses it.

### What a staff engineer watches

Handshake errors by type and client, days left on served certificates, protocol and cipher versions in use and the share of resumed handshakes.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What does TLS protect, and what does it not?
2. Walk through a TLS 1.3 handshake.
   - Follow-up: why is one round trip enough?

### Intermediate

3. What are SNI and ALPN?
   - Follow-up: what can an observer still learn?
4. How is mutual TLS different?
   - Follow-up: is a valid client certificate enough to allow a request?
5. What is forward secrecy?

### Senior and staff

6. Design service to service authentication for 200 services.
   - Follow-up: how do you rotate the authority?
7. Where would you terminate TLS, and why?
8. Handshakes are using too much CPU. What do you do?

### Live troubleshooting

9. "Since this morning, one partner cannot connect. Everyone else can." Investigate.

## Answer outlines

### 1. Protection

Confidentiality, integrity and authentication of the connection. Not the security of either application, nor data after it is decrypted, nor the fact that two addresses are talking.

### 2. Handshake

ClientHello with a key share, ServerHello with the other share, then encrypted certificate, proof of the private key and Finished both ways. One round trip because the client sends its share before knowing the server's choice.

### 3. SNI and ALPN

SNI names the site so the server picks a certificate. ALPN agrees the application protocol. An observer can still see addresses, sizes, timing and usually the server name.

### 4. Mutual TLS

The client also presents a certificate and signs. Then check that identity against an authorisation policy.

### 5. Forward secrecy

Session keys come from temporary values, so a later theft of the server's long-term key does not decrypt past traffic.

### 6. Service authentication

Short-lived certificates issued automatically to workloads with verifiable identities, mutual TLS enforced by a library or proxy, authorisation by identity, monitoring of expiry and a rehearsed way to add a new authority before removing the old.

### 7. Termination

At the edge for routing and simplicity, re-encrypting where the internal network is not trusted or rules require it, pass through when only the backend may hold the key. Protect identity headers.

### 8. CPU

Measure full against resumed handshakes. Improve connection reuse and resumption, move to elliptic curve keys, look for clients that reconnect constantly and scale or offload termination.

### 9. One partner

Ask for their exact error and time. Check what changed: your certificate, chain, root, protocol versions or ciphers, and their trust store or client certificate expiry. Compare their handshake with a working one in server logs or a capture.

## Quick recall

- ClientHello carries the key share, SNI and ALPN.
- TLS 1.3 needs one round trip and hides the certificate.
- SNI is normally visible.
- mTLS identifies the caller, and authorisation is separate.
- Send the full chain.
- Reload after renewal.
- Never fix an error by turning verification off.

Review these after 1, 3, 7, 21 and 60 days:

1. Which message carries SNI?
2. What does ALPN choose?
3. Why is 0-RTT risky?
4. What proves the server holds the private key?
5. What does a missing intermediate look like?
6. Why must a proxy strip identity headers?
7. Why did some OpenSSL 1.0 clients fail in September 2021?

## Wrapping up and further reading

For any TLS problem, ask which of the three jobs failed: agreeing keys, proving the server or proving the client. Then `openssl s_client` with the right server name usually shows you. Run the lab, especially the missing intermediate, so the error is familiar when it is real.

Further reading:

- [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446)
- [RFC 6066: TLS extensions, including SNI](https://www.rfc-editor.org/rfc/rfc6066)
- [RFC 7301: ALPN](https://www.rfc-editor.org/rfc/rfc7301)
- [RFC 5280: certificates and path validation](https://www.rfc-editor.org/rfc/rfc5280)
- [nginx: the SSL module](https://nginx.org/en/docs/http/ngx_http_ssl_module.html)
- [Let's Encrypt: ending OCSP support](https://letsencrypt.org/2024/12/05/ending-ocsp)
- [Let's Encrypt: DST Root CA X3 expiration](https://letsencrypt.org/docs/dst-root-ca-x3-expiration-september-2021/)
