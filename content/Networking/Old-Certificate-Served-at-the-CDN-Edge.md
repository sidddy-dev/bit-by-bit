---
title: "The origin has the new certificate, so why do visitors get the old one?"
date: 2027-01-01
tags: networking, tls, cdn, certificates, troubleshooting, interview
---

Visitors to a customer's site get TLS certificate errors. New certificates were uploaded to the CDN, and the origin load balancer is serving the new, valid one. What do you check, and how do you fix it?

The short answer: the browser talks to the CDN, not to your origin. So connect to the CDN exactly as a visitor would, read the certificate it serves, and compare its fingerprint with the one you expect. If they differ, list the certificates the CDN holds for that name, replace the one in use, and check again from outside. A successful upload proves nothing about what is served.

## Why it matters

An expired certificate is easy to spot and most teams monitor for it. A certificate that is valid by date but wrong, revoked or simply old slips past that monitor.

Interviewers use this to see whether you know where TLS ends when a CDN is in front.

Related notes: [TLS, SNI and mutual TLS](TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md), [CDN and edge](CDN-and-Edge-Cache-Keys-Invalidation-and-DDoS.md) and [DNS debugging](DNS-Resolution-Records-Caching-and-Debugging.md).

## The pieces involved

```mermaid
flowchart LR
    B["Browser"] -->|"TLS connection 1"| E["CDN edge"]
    E -->|"TLS connection 2"| O["Origin load balancer"]
    U["Your upload"] --> S[("CDN certificate store")]
    S -->|"one record is chosen"| E
```

There are two separate TLS connections, each with its own certificate.

| Word | Meaning |
|---|---|
| Edge | A CDN server close to the visitor |
| Origin | Your own server or load balancer behind the CDN |
| SNI | Server Name Indication: the host name the client sends, so the server can pick a certificate |
| Serial number | A number the issuing authority gives each certificate |
| Fingerprint | A hash of the whole certificate, so two copies match only if they are identical |
| Revocation | The issuer cancelling a certificate before its expiry date |

## How it works

### The three states that look alike

| State | Date check | Revocation check | Typical clue |
|---|---|---|---|
| Expired | Fails | Not needed | Every client complains |
| Revoked | Passes | Fails | Some browsers complain, some do not |
| Old but still good | Passes | Passes | Fingerprint differs from the new one |

### Why one visitor sees an error and another does not

| Client | How it learns about revocation |
|---|---|
| Firefox desktop | A compressed list of all revocations, called CRLite |
| Chrome | CRLSets, a selected list. Mozilla's comparison put it at about 1% of revocations |
| `curl` and `openssl s_client` | Not checked unless you ask |

So "it works for me" tells you very little.

A second factor is HSTS, a header that tells browsers to use HTTPS only. For a site that sends it, visitors cannot click past a certificate error.

### What to check, in order

```mermaid
flowchart TD
    A["Certificate error reported"] --> B["Where does DNS send this name?"]
    B --> C["Read the certificate at each edge address"]
    C --> D{"Same fingerprint as expected?"}
    D -->|yes| E["Check the chain, the names and revocation"]
    D -->|no| F["List what the CDN holds for this name"]
    F --> G["Replace the record in use"]
    G --> H["Check again from outside"]
```

Step 1, find where visitors go. Check IPv4 and IPv6, and every name, because the apex and `www` can differ:

```sh
dig +short www.example.com
dig +short AAAA www.example.com
```

Step 2, read what is served, at the edge and at the origin:

```sh
show() {
  openssl s_client -connect "$1:443" -servername "$2" </dev/null 2>/dev/null |
    openssl x509 -noout -serial -issuer -dates -fingerprint -sha256
}
show EDGE_ADDRESS www.example.com
show ORIGIN_ADDRESS www.example.com
```

Keep `-servername`. It sends SNI, and without it a shared server may hand you a default certificate.

Compare fingerprints. Matching names and dates are not enough, because two certificates can share both. A serial number is unique only for one issuer, so the fingerprint is the safer test.

Step 3, check revocation. Find where the issuer publishes it:

```sh
openssl s_client -connect EDGE_ADDRESS:443 -servername www.example.com </dev/null 2>/dev/null |
  openssl x509 -out served.pem
openssl x509 -in served.pem -noout -serial -ocsp_uri -ext crlDistributionPoints
```

Two methods exist. OCSP asks an online service about one certificate. A CRL, or certificate revocation list, is a file of cancelled serial numbers. Some authorities, including Let's Encrypt, no longer offer OCSP, so be ready to use the CRL:

```sh
curl -s -o crl.der CRL_URL
openssl crl -inform DER -in crl.der -noout -text | grep -A3 "Serial Number: SERIAL"
```

Output from the second command means the certificate is revoked.

Step 4, list what the CDN holds. The examples here use Fastly's API for Platform TLS:

```sh
curl -s -H "Fastly-Key: $FASTLY_API_TOKEN" \
  "https://api.fastly.com/tls/bulk/certificates?filter%5Btls_domain.id%5D=www.example.com&sort=-created_at"
```

Look for several records covering the same name, and compare `not_before`, `not_after`, `created_at` and `updated_at`. This list does not tell you which one is being served. Only the handshake in step 2 does.

### How to fix it

| Action | What it does | Take care |
|---|---|---|
| `PATCH` a record | Replaces its certificate | Names missing from the new certificate lose TLS |
| `POST` a certificate | Adds a record, and is documented to take over its names | Check that it really did |
| `DELETE` a record | Removes it | Documented to disable TLS for all names on that certificate |

Replacing the record in use is the clearest choice:

```sh
curl -X PATCH -H "Fastly-Key: $FASTLY_API_TOKEN" -H "Content-Type: application/vnd.api+json" \
  --data @replacement.json "https://api.fastly.com/tls/bulk/certificates/CERTIFICATE_ID"
```

Build `replacement.json` as the API reference describes. Other Fastly TLS products have different endpoints, and the control panel has a Replace certificate button.

Do not delete records to tidy up in the middle of an incident. If a wrong record will not give way, ask the CDN vendor, and include the fingerprints you expected and received.

A new certificate can take a while to reach every edge location. Fastly's guide says up to an hour for a newly activated one. Repeat step 2 for every affected name until they all match.

If the old certificate was revoked because its private key leaked, the new one must use a new key.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Testing the origin and calling it fixed | Test the edge | Visitors never see the origin's certificate |
| Trusting "upload successful" | Read the served fingerprint | Stored and served are different things |
| Comparing only names and expiry | Compare fingerprints | Both can match on different certificates |
| Treating a clean `openssl` check as proof | Check revocation separately | It is off by default |
| Testing in one browser | Check with the tools above | Browsers learn about revocation differently |
| Uploading the same file again | Find which record is in use | More records can add confusion |
| Deleting the old record first | Put the new one in service first | You may switch TLS off |

## Hands-on lab

Goal: build an edge that serves a revoked certificate while the origin is fine, then repair it.

You need Docker. Everything runs in one throwaway container. The "edge" is a toy server with an invented selection rule: the certificate with the latest expiry wins, and on a tie it keeps the one already in use. It shows how duplicates can go wrong. It is not how any particular CDN works.

Make an empty folder and save these two files in it.

`setup.sh`, which creates a certificate authority and two certificates with the same expiry:

```sh
set -e
mkdir -p issued store origin
cat > ca.cnf <<'EOF'
[ca]
default_ca = lab
[lab]
database = index.txt
new_certs_dir = issued
certificate = ca.pem
private_key = ca.key
serial = serial
crlnumber = crlnumber
default_md = sha256
default_crl_days = 7
unique_subject = no
copy_extensions = copy
policy = names
[names]
commonName = supplied
EOF
: > index.txt
echo 1000 > serial
echo 1000 > crlnumber
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout ca.key -out ca.pem -subj "/CN=Lab CA" 2>/dev/null

END=$(date -u -d "+90 days" +%Y%m%d%H%M%SZ)
for name in old new; do
  openssl req -newkey rsa:2048 -nodes -keyout $name.key -out $name.csr -subj "/CN=shop.example.test" \
    -addext "subjectAltName=DNS:shop.example.test" 2>/dev/null
  openssl ca -batch -notext -config ca.cnf -enddate "$END" -in $name.csr -out $name.pem 2>/dev/null
done

cp old.pem store/1.pem && cp old.key store/1.key
cp new.pem origin/1.pem && cp new.key origin/1.key
echo "ready: old and new certificates share the same expiry"
```

`edge.py`:

```python
"""A toy TLS server that holds several certificates and picks one. Not how any real CDN is written."""
import pathlib
import socket
import ssl
import subprocess
import sys

store, port = pathlib.Path(sys.argv[1]), int(sys.argv[2])
active = None


def expiry(cert):
    out = subprocess.check_output(["openssl", "x509", "-noout", "-enddate", "-in", str(cert)], text=True)
    return ssl.cert_time_to_seconds(out.strip().split("=", 1)[1])


def choose():
    """Invented rule: latest expiry wins, and on a tie keep the record already in use."""
    global active
    certs = sorted(store.glob("*.pem"))
    latest = max(map(expiry, certs), default=None)
    best = [c for c in certs if expiry(c) == latest]
    if active not in best:
        active = best[0] if best else None
    return active


with socket.create_server(("127.0.0.1", port)) as server:
    while True:
        conn, _ = server.accept()
        conn.settimeout(5)
        try:
            cert = choose()
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            if cert:
                context.load_cert_chain(cert, cert.with_suffix(".key"))
            context.wrap_socket(conn, server_side=True).close()
        except OSError:
            conn.close()
```

### Step 1: start the edge and the origin

From that folder:

```sh
docker run --rm -it -v "$PWD:/lab" -w /lab python:3.13-slim bash
```

Everything below is typed inside the container:

```bash
bash setup.sh
cert_from() { openssl s_client -connect 127.0.0.1:$1 -servername shop.example.test </dev/null 2>/dev/null | openssl x509; }
peek() { cert_from $1 | openssl x509 -noout -serial -enddate; }
python3 edge.py store 8443 & python3 edge.py origin 9443 & sleep 1
echo edge; peek 8443
echo origin; peek 9443
```

The edge shows serial `1000` and the origin `1001`, with the same expiry date.

### Step 2: revoke the old certificate

```bash
openssl ca -config ca.cnf -revoke old.pem
openssl ca -config ca.cnf -gencrl -out crl.pem
openssl s_client -connect 127.0.0.1:8443 -servername shop.example.test -CAfile ca.pem -verify_return_error </dev/null 2>/dev/null | grep -m1 "Verify return code"
cert_from 8443 > served.pem
openssl verify -CAfile ca.pem -crl_check -CRLfile crl.pem served.pem || echo "revoked, as expected"
```

The handshake check says `0 (ok)`. The check with the revocation list says `certificate revoked`. Same certificate, two answers.

### Step 3: upload the replacement as a second record

```bash
cp new.pem store/2.pem && cp new.key store/2.key
peek 8443
```

Still `1000`. The upload worked and changed nothing.

### Step 4: replace the record in use

```bash
cp new.pem store/1.pem && cp new.key store/1.key
peek 8443
cert_from 8443 > served.pem
openssl verify -CAfile ca.pem -crl_check -CRLfile crl.pem served.pem
```

Now `1001`, and the check says `OK`.

### Break it

Put the old certificate back, then add one that expires later:

```bash
cp old.pem store/1.pem && cp old.key store/1.key
rm store/2.*
peek 8443
openssl ca -batch -notext -config ca.cnf -days 200 -in new.csr -out later.pem
cp later.pem store/3.pem && cp new.key store/3.key
peek 8443
```

The edge switches without any deletion. Explain why this upload worked and step 3 did not.

Then delete every record and connect:

```bash
rm store/*
openssl s_client -connect 127.0.0.1:8443 </dev/null 2>&1 | grep -E "alert|no peer certificate"
```

The handshake fails outright, which is what removing the only certificate for a name does.

### Clean up

Type `exit`. The container is removed. Delete the folder, which holds the lab's private keys.

## A practice scenario

This is a practice scenario, not a report of a particular event.

A certificate authority revokes a batch of certificates. A team issues replacements, uploads them to the CDN and updates the origin. Both steps report success.

Days later, some visitors still get warnings. The origin looks perfect, and the old certificate's expiry date is months away, so no monitor has fired.

The clue comes from comparing fingerprints at the edge and the origin. They differ. The CDN holds several records for the same name, some with identical expiry times, and the edge is still using an old one.

The fix is to get the right certificate into service with the vendor's help, then check every affected name. Afterwards the team renews by replacing records, and adds a step that reads the served fingerprint after every renewal.

Public documentation may say that a new upload takes over. Treat that as what should happen, and measure what does.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `ERR_CERT_REVOKED` or `SEC_ERROR_REVOKED_CERTIFICATE` | Revoked certificate served | CRL or OCSP for the served one |
| `ERR_CERT_DATE_INVALID` | Expired, or the visitor's clock is wrong | Dates at the edge |
| `ERR_CERT_COMMON_NAME_INVALID` | Name not on the certificate | `-ext subjectAltName`, and SNI |
| `ERR_CERT_AUTHORITY_INVALID` | Missing intermediate or unknown issuer | `-showcerts` to see the chain |
| Only some visitors affected | Browser differences, or some edges not updated | Each address, and more than one location |
| Origin right, edge wrong | CDN still using an old record | Records held for the name |
| Edge cannot reach the origin | Problem on the second connection | CDN error logs and the origin's chain |

## At scale

- Keep an inventory: which certificate, by fingerprint, is installed where.
- After every renewal, have the pipeline read the served fingerprint and fail if it differs.
- Probe from outside, at the edge, for every name. Check dates, names, chain and revocation.
- Renew by replacing, and clean up unused records on a quiet day with a plan to undo.
- Before a planned revocation, prove by fingerprint that nothing still serves that certificate.
- Automate issuance and renewal, because shorter lifetimes leave no room for manual steps.

The trade-off: automatic selection by the CDN is convenient, and it hides which certificate is in use. Measuring from outside gives that back.

## Interview questions

Core:

1. Where does TLS end when a CDN is in front of your site?
2. What is the difference between an expired and a revoked certificate?
3. What does SNI do, and why does it matter when you test?

Working level:

4. Visitors get certificate errors, new certificates are uploaded to the CDN, and the origin serves a valid one. What do you check, and how do you fix it?
5. Follow up: why did your expiry monitoring not warn you?
6. Follow up: `openssl s_client` says the certificate is fine, but a customer still sees an error. Why?
7. Is it safe to delete the old certificate from the CDN?

Senior:

8. How would you make sure a renewal has taken effect everywhere?
9. A provider revokes many of your certificates with little notice. What is your plan?

## Answer outlines

1. Twice: visitor to edge, and edge to origin, with separate certificates.
2. Expired is past its date. Revoked was cancelled early and still looks valid by date.
3. It tells the server which name you want. Without it you may test a default certificate.
4. Resolve the name, read the edge and origin certificates with SNI, compare fingerprints, check revocation, list the CDN's records, replace the one in use and verify. In short: "The origin is not what visitors see, so I test the edge. If the fingerprint is wrong, I find which records cover the name, put the right one into service, and check again from outside."
5. It watched the expiry date, and possibly the origin. Revocation does not change the date.
6. `s_client` does not check revocation by default. Also consider another edge address, IPv6, another name or a cached connection.
7. Not until you know which record serves which name. Some CDNs disable TLS for every name on a deleted certificate.
8. Read the served fingerprint for every name and address after deploying, from more than one location, and alert on a mismatch.
9. Use the inventory to list affected certificates, issue replacements with new keys if needed, deploy by replacing, verify by fingerprint, and only then retire old records.

## Quick recall

- Test what the visitor connects to.
- Uploaded is not served.
- Compare fingerprints, not dates.
- Revoked still has a future expiry date.
- Browsers check revocation differently.
- Replace before you delete.

Review after 1, 3, 7, 21 and 60 days:

1. Why can a correct origin be irrelevant?
2. What do you compare between two certificates?
3. Why might only Firefox users see an error?
4. What can go wrong when you delete a CDN certificate?

Answers: visitors connect to the edge; the fingerprint; it checks all revocations while Chrome checks a selection; TLS may be disabled for every name on it.

## Wrapping up and further reading

Ask the question a visitor's browser asks, at the address it uses, and believe that answer over any dashboard.

Further reading:

- [Fastly bulk certificates API](https://www.fastly.com/documentation/reference/api/tls/platform/)
- [Fastly: TLS with your own certificates](https://www.fastly.com/documentation/guides/getting-started/domains/securing-domains/setting-up-tls-with-your-own-certificates/)
- [Mozilla on CRLite](https://hacks.mozilla.org/2025/08/crlite-fast-private-and-comprehensive-certificate-revocation-checking-in-firefox/)
- [Chromium CRLSets](https://www.chromium.org/Home/chromium-security/crlsets/)
- [Let's Encrypt: ending OCSP support](https://letsencrypt.org/2024/12/05/ending-ocsp)
- [OpenSSL s_client](https://docs.openssl.org/master/man1/openssl-s_client/) and [verify](https://docs.openssl.org/master/man1/openssl-verify/)
- [RFC 5280, certificates and CRLs](https://www.rfc-editor.org/rfc/rfc5280.html) and [RFC 6797, HSTS](https://www.rfc-editor.org/rfc/rfc6797.html)
