---
title: "DNS: resolution, records, caching and debugging with dig"
date: 2026-12-29
tags: networking, dns, dig, caching, troubleshooting, interview
---

You changed a DNS record ten minutes ago. Your laptop shows the new address, a colleague still gets the old one and one server insists the name does not exist. Who is right?

The short answer is that all of them may be. DNS is a chain of servers, each passing the question further down, and nearly every step keeps a copy of the answer for a while. To debug it, you need to know who you asked and whether the answer was fresh.

## Why it matters

Almost every connection starts with a name, so a DNS fault looks like everything failing at once. Cloud load balancers, service discovery in Kubernetes and failover between regions all rely on it. "How does DNS resolution work?" is a standard interview question, and senior follow-ups are about caching, failure and using DNS to steer traffic.

[OSI and TCP/IP models](OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md) shows where this step sits in a web request, and [UDP and QUIC](UDP-and-QUIC.md) explains the transport DNS usually uses.

## The pieces involved

```mermaid
flowchart LR
    A["Application"] --> S["Stub resolver on your machine"]
    S --> R["Recursive resolver"]
    R --> Root["Root servers"]
    R --> TLD["Top level domain servers"]
    R --> Auth["Authoritative servers for the domain"]
```

| Part | Job |
|---|---|
| Stub resolver | Small library code that sends the question and waits |
| Recursive resolver | Does the legwork and caches answers |
| Root servers | Know who runs each top level domain |
| TLD servers | Know who runs each domain under them, such as under `com` |
| Authoritative server | Holds the real records for a zone |

A zone is the part of the name tree that one set of servers is responsible for.

It is like asking a librarian, who does not know the answer but knows which shelf guide to check, which leads to the next one.

## The resolution path

Names are read from right to left. `www.example.com.` ends with a dot, the root, which is usually left unwritten.

```mermaid
sequenceDiagram
    participant C as Your machine
    participant R as Recursive resolver
    participant O as Root
    participant T as com servers
    participant A as example.com servers
    C->>R: address of www.example.com?
    R->>O: www.example.com?
    O-->>R: ask the com servers
    R->>T: www.example.com?
    T-->>R: ask these example.com servers
    R->>A: www.example.com?
    A-->>R: the address
    R-->>C: the address
```

Your machine asks a recursive question: give me the answer. The resolver asks iterative questions, and each server either answers or refers it further down. The referral, giving the name of a server to ask next, is called a delegation. Resolvers often send only as much of the name as each server needs, to leak less.

When a delegation names a server inside the zone it delegates, such as `ns.example.com` for `example.com`, the parent must also supply that server's address. This is a glue record. Without it you could not find the server that tells you where the server is.

A resolver rarely does all these steps. The root and top level referrals are cached for a long time.

## Record types

| Type | Holds | Example use |
|---|---|---|
| A | IPv4 address | A web server |
| AAAA | IPv6 address | The same over IPv6 |
| CNAME | Another name to look up instead | `www` pointing to a provider's name |
| MX | Mail servers, with priority | Where mail is delivered |
| TXT | Free text | Domain checks and mail policy |
| NS | Servers for a zone | Delegation |
| SOA | Zone settings, including the negative cache time | One per zone |
| PTR | Name for an address | Reverse lookups |
| SRV | Host and port of a service | Service discovery |
| CAA | Which authorities may issue certificates | Limit who can issue for you |

A CNAME cannot sit beside other records of the same name. The top of a domain already has SOA and NS records, so it cannot be a CNAME. Many providers offer their own alias record to work around this.

## Caching and TTLs

Every record has a time to live, TTL, in seconds. A cache may reuse the answer until it runs out.

| TTL | Good for | Cost |
|---|---|---|
| Long, such as a day | Fewer queries, survives short outages | Changes spread slowly |
| Short, such as 60 seconds | Faster failover and changes | More queries, more dependence on the DNS servers |

Three things surprise people:

- Changing a record does not push anything. Caches keep the old value until it expires. Lower the TTL well before a planned change, at least one old TTL ahead.
- "Does not exist" is cached too. If you query a name before creating it, you may keep getting `NXDOMAIN`. That time comes from the zone's SOA record.
- Applications and libraries may cache on their own. A long-lived connection does not look the name up again at all.

The answers you may see:

| Response | Meaning |
|---|---|
| NOERROR with an answer | Here it is |
| NOERROR, empty answer | The name exists, but has no record of that type |
| NXDOMAIN | The name does not exist |
| SERVFAIL | The resolver could not get a valid answer |
| REFUSED | The server will not answer you |

## What your machine does before asking

On Linux, most programs do not go straight to DNS. The order is set in `/etc/nsswitch.conf`, and usually `/etc/hosts` is checked first. `dig` skips all that and speaks DNS directly, which is why `dig` and your application can disagree. Use `getent hosts name` to see what programs see.

`/etc/resolv.conf` names the resolver and may list search domains. With search domains, a short name is tried with each suffix.

### The Kubernetes ndots trap

In a Kubernetes pod, `resolv.conf` usually has `ndots:5`. A name with fewer than five dots is tried with every search suffix before being tried as written. So `api.example.com` can cause several failed lookups, often for both A and AAAA, before the real one.

```mermaid
flowchart TD
    N["api.example.com, two dots"] --> Q{"Fewer than ndots dots?"}
    Q -->|Yes| S["Try each search suffix first"]
    S --> F["Then try the name as written"]
    Q -->|No| F
```

For external names used heavily, write a trailing dot, `api.example.com.`, or lower `ndots` for that workload.

## Split horizon, anycast and DNS as traffic control

Split horizon gives different answers depending on who asks, such as a private address inside your network and a public one outside. It is useful and a common source of confusion, so always note where you ran the query.

Anycast announces one server address from many places, so that each query reaches a nearby copy. Root and large public resolvers work this way.

DNS can also steer traffic by returning different addresses by weight, location or health. Remember its limits: you control the answer, not how long clients keep it, and existing connections stay where they are.

## Debugging with dig

```bash
dig www.example.com                 # ask your configured resolver
dig @1.1.1.1 www.example.com        # ask a specific resolver
dig +trace www.example.com          # follow the delegations from the root
dig +short example.com MX           # just the values
dig -x 1.1.1.1                      # reverse lookup
```

Read these parts of the output:

- `status` in the header: the response code.
- `flags`: `aa` means the answer is authoritative, `tc` means it was truncated.
- The answer section: the TTL in the second column counts down on a cached answer.
- `SERVER`: who actually replied.
- `Query time`: near zero usually means a cache.

A reliable order: ask your resolver, then ask the authoritative server directly. If they differ, it is caching. If the authoritative answer is wrong, fix the zone. If neither answers, follow `+trace` to find where the chain breaks.

## Common mistakes

### "DNS has propagated, or not yet"

Nothing spreads by itself. Caches expire. Check the authoritative server and the TTL left on the cached answer.

### Testing only with dig

Wrong: `dig` works, so the application must resolve too. Right: check with `getent`, and remember the application's own cache.

### Creating a record after querying it

The negative answer is cached. Create first, then test, or ask the authoritative server.

### Lowering the TTL at the moment of change

The old long TTL is already in caches. Lower it beforehand.

### Using DNS as instant failover

Clients and connections lag. Combine it with health checks and load balancers.

### Forgetting TCP on port 53

Large answers are retried over TCP. A firewall allowing only UDP causes puzzling failures.

## Hands-on lab

Goal: run your own root, top level and authoritative servers plus a resolver, follow a delegation, watch caching and break it.

```mermaid
flowchart LR
    C["dig"] --> R["resolver 127.0.0.53"]
    R --> A["root 127.0.0.2"]
    R --> B["lab servers 127.0.0.3"]
    R --> D["example.lab servers 127.0.0.4"]
```

Everything runs in one container with its own private names. You need Docker. The `NET_ADMIN` option lets the container add loopback addresses inside its own network.

### Setup

```bash
docker run --rm -it --cap-add=NET_ADMIN ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y bind9 bind9-dnsutils iproute2
```

Add the addresses and write a configuration for each of the four servers:

```bash
for address in 2 3 4 10 53; do ip addr add 127.0.0.$address/8 dev lo; done
mkdir -p /lab/root /lab/tld /lab/auth /lab/resolver && cd /lab

config() {  # name address extra
cat > $1/named.conf <<EOF
options {
    directory "/lab/$1";
    listen-on { $2; };
    listen-on-v6 { none; };
    pid-file "/lab/$1/named.pid";
    session-keyfile "/lab/$1/session.key";
    dnssec-validation no;
    $3
};
controls { };
EOF
}
config root 127.0.0.2 "recursion no;"
config tld 127.0.0.3 "recursion no;"
config auth 127.0.0.4 "recursion no;"
config resolver 127.0.0.53 "recursion yes; allow-query { any; };"

echo 'zone "." { type primary; file "zone"; };' >> root/named.conf
echo 'zone "lab" { type primary; file "zone"; };' >> tld/named.conf
cat >> auth/named.conf <<'EOF'
view "internal" {
    match-clients { 127.0.0.10; };
    zone "example.lab" { type primary; file "internal"; };
};
view "public" {
    match-clients { any; };
    zone "example.lab" { type primary; file "public"; };
};
EOF
echo 'zone "." { type hint; file "hints"; };' >> resolver/named.conf
```

Now the zone files. Each parent delegates to its child with an `NS` record and glue:

```bash
cat > root/zone <<'EOF'
$TTL 300
.        SOA a.root. admin.root. 1 3600 600 86400 30
.        NS  a.root.
a.root.  A   127.0.0.2
lab.     NS  ns.lab.
ns.lab.  A   127.0.0.3
EOF
cat > tld/zone <<'EOF'
$TTL 300
@          SOA ns admin 1 3600 600 86400 30
@          NS  ns
ns         A   127.0.0.3
example    NS  ns.example
ns.example A   127.0.0.4
EOF
cat > auth/public <<'EOF'
$TTL 30
@     SOA   ns admin 1 3600 600 86400 30
@     NS    ns
@     MX    10 mail
@     TXT   "v=spf1 mx -all"
ns    A     127.0.0.4
www   A     192.0.2.10
api   CNAME www
mail  A     192.0.2.25
v6    AAAA  2001:db8::10
EOF
sed 's/192.0.2.10$/10.0.0.5/' auth/public > auth/internal
printf '.       3600 NS a.root.\na.root. 3600 A  127.0.0.2\n' > resolver/hints
```

Start the servers and point the container at your resolver:

```bash
start() { named -g -c /lab/$1/named.conf >/lab/$1/log 2>&1 & }
for name in root tld auth resolver; do start $name; done
sleep 2
cp /etc/resolv.conf /tmp/resolv.backup
echo "nameserver 127.0.0.53" > /etc/resolv.conf
```

### Step 1: follow the delegation by hand

```bash
dig @127.0.0.2 www.example.lab +norecurse +noall +authority +additional
dig @127.0.0.3 www.example.lab +norecurse +noall +authority +additional
dig @127.0.0.4 www.example.lab +norecurse
```

Expected: the root refers you to `lab`, the `lab` server refers you to `example.lab`, and the last answers with the `aa` flag.

### Step 2: let the resolver do it

```bash
dig www.example.lab +noall +answer
sleep 3
dig www.example.lab +noall +answer
dig +trace www.example.lab
```

Expected: the TTL is lower the second time, because the answer came from cache. `+trace` shows each referral.

### Step 3: record types

```bash
dig +short api.example.lab
dig +short example.lab MX
dig +short example.lab TXT
dig +short v6.example.lab AAAA
dig +short example.lab SOA
```

Expected: the first prints the CNAME target and then its address.

### Step 4: change a record

The first command puts the current answer in the resolver's cache. Paste the whole block at once, so the change happens before that copy expires.

```bash
dig +short www.example.lab
sed -i 's/ 1 3600/ 2 3600/; s/^www   A     192.0.2.10/www   A     192.0.2.20/' auth/public
kill -HUP $(cat auth/named.pid); sleep 1
dig @127.0.0.4 +short www.example.lab
dig +noall +answer www.example.lab
sleep 31
dig +noall +answer www.example.lab
```

Expected: the authoritative server has the new address at once. The resolver still gives the old one until its copy expires, then the new one.

### Step 5: cache a negative answer

```bash
dig new.example.lab +noall +comments +authority
sed -i 's/ 2 3600/ 3 3600/' auth/public
echo 'new   A     192.0.2.30' >> auth/public
kill -HUP $(cat auth/named.pid); sleep 1
dig @127.0.0.4 +short new.example.lab
dig new.example.lab +noall +comments
sleep 31
dig +short new.example.lab
```

Expected: `NXDOMAIN`, then the authoritative server knows the name while the resolver still says `NXDOMAIN`, then finally the address.

### Step 6: the hosts file and split horizon

```bash
cp /etc/hosts /tmp/hosts.backup
echo "192.0.2.99 www.example.lab" >> /etc/hosts
getent hosts www.example.lab
dig +short www.example.lab
cat /tmp/hosts.backup > /etc/hosts

dig @127.0.0.4 +short www.example.lab
dig -b 127.0.0.10 @127.0.0.4 +short www.example.lab
```

Expected: `getent` returns the fake address while `dig` returns the real one. The authoritative server gives `10.0.0.5` to the internal source address and a public address to everyone else.

### Break it

Someone edits the delegation and gets the address wrong:

```bash
sed -i 's/ 1 3600/ 2 3600/; s/^ns.example A   127.0.0.4/ns.example A   127.0.0.9/' tld/zone
kill -HUP $(cat tld/named.pid)
kill $(cat resolver/named.pid); sleep 1
start resolver; sleep 2
dig www.example.lab
```

Expected: `SERVFAIL`, although the `example.lab` server is running and correct. Find the fault before reading on. Restarting the resolver emptied its cache, which is why the fault appears at once. Without that, it would surface only as cached entries expired.

Try `dig +trace +time=1 +tries=1 www.example.lab`, then ask the parent what it delegates:

```bash
dig @127.0.0.3 www.example.lab +norecurse +noall +authority +additional
```

The glue points to `127.0.0.9`, where nothing listens. Fix it:

```bash
sed -i 's/ 2 3600/ 3 3600/; s/^ns.example A   127.0.0.9/ns.example A   127.0.0.4/' tld/zone
kill -HUP $(cat tld/named.pid)
kill $(cat resolver/named.pid); sleep 1
start resolver; sleep 2
dig +short www.example.lab
```

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: an empty DNS record in AWS us-east-1

AWS published a summary of the disruption of 19 and 20 October 2025. Times are Pacific.

Background: DynamoDB, a database service, manages its DNS records by automation. One part, the planner, produces plans listing load balancers and weights. Several independent enactors apply those plans to Route 53, AWS's DNS service.

What happened: from 11:48 PM, the regional name `dynamodb.us-east-1.amazonaws.com` had an empty record. New connections to the service failed, for customers and for other AWS services that depend on it.

Root cause: a race condition. One enactor was unusually slow. Meanwhile another applied a much newer plan and then cleaned up old ones. The slow enactor overwrote the newer plan with its old one, because its check that its plan was newer had been made long before. The cleanup then deleted that old plan, which removed all the addresses and left the system unable to apply further updates.

```mermaid
sequenceDiagram
    participant S as Slow enactor
    participant R as DNS record
    participant F as Fast enactor
    Note over S: checks its plan is newer
    F->>R: apply a much newer plan
    S->>R: apply its old plan over it
    F->>R: clean up old plans, including the active one
    Note over R: empty
```

Detection and response: engineers identified DynamoDB's DNS state as the source by 12:38 AM. DNS information was restored by 2:25 AM, and clients recovered as cached records expired, up to 2:40 AM. Correcting the state needed manual work.

The longer tail: other services depending on DynamoDB had their own failures and backlogs, so the full event lasted until 2:20 PM.

Prevention: AWS said it had disabled this automation worldwide, and would fix the race and add protection against applying incorrect plans before turning it back on.

Lessons:

- A check made before a long operation can be stale by the time you act. It is the same race as a slow cache fill.
- Automation that edits DNS needs guards, such as refusing to publish an empty answer.
- Restoring a record is not instant recovery: caches and backlogs take time.
- Know what else depends on a name.

Source: [AWS: summary of the DynamoDB service disruption](https://aws.amazon.com/message/101925/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Old address still returned | Cached answer | TTL left, authoritative answer |
| NXDOMAIN for a new record | Negative cache or wrong zone | SOA minimum, authoritative answer |
| SERVFAIL | Broken delegation, dead servers or DNSSEC failure | `dig +trace`, each server directly |
| Works with dig, not in the app | Hosts file, search domains, app cache | `getent hosts`, `resolv.conf` |
| Slow requests, DNS in the delay | Dead resolver first in the list, or ndots | Query times, pod `resolv.conf` |
| Different answers in different places | Split horizon, weighted or location records | Where each query came from |
| Large answers fail | TCP 53 blocked | `dig +tcp` |
| Intermittent failures in a cluster | Cluster DNS overloaded | DNS server metrics and errors |

## At scale

### DNS is a dependency of everything

Use more than one authoritative server in separate places. For very important domains, consider what happens if your DNS provider fails. Keep a way into your systems that does not depend on the DNS you may need to repair.

### Cluster DNS

In Kubernetes every lookup goes to a shared service. Watch its request rate, errors and latency. A cache on each node and fewer wasted search lookups reduce load.

### Changing records safely

- Keep zones in version control and review changes.
- Refuse automated changes that empty a record or remove most of its values.
- Lower TTLs before migrations and keep the old target running until they expire.
- Query from several networks after a change.

### Security

DNS answers can be forged or a domain hijacked. DNSSEC signs records so resolvers can check them. Encrypted transports, DNS over TLS or HTTPS, hide queries on the way to the resolver. They solve different problems. Protect the registrar account too, since whoever controls it controls the delegation.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. Explain what happens when a resolver looks up `www.example.com`.
   - Follow-up: what is a glue record?
2. What is the difference between A, CNAME, MX and NS records?
   - Follow-up: why can the top of a domain not be a CNAME?

### Intermediate

3. You changed a record and some users see the old value. Why, and what do you do?
4. What is the difference between NXDOMAIN, SERVFAIL and an empty answer?
5. `dig` returns the right address but the application connects to the wrong one. Explain.

### Senior and staff

6. How would you move a busy service to a new address with no downtime?
   - Follow-up: how long must the old one stay up?
7. How does DNS-based failover work, and what are its limits?
8. Applications in a Kubernetes cluster see slow external calls. How could DNS be involved?
9. How would you stop automation from publishing a broken record?

### Live troubleshooting

10. "Nothing can reach our API, and monitoring says the servers are healthy." Walk through it.

## Answer outlines

### 1. Resolution

Caches first, then root, top level domain and authoritative servers by referral. Glue is the address of a name server that lies inside the zone being delegated.

### 2. Records

A is an address, CNAME an alias, MX mail servers and NS the servers of a zone. The top of a domain must have SOA and NS records, and a CNAME cannot share a name with them.

### 3. Old value

Cached until TTL expiry, or an application or connection holding it. Check the authoritative answer, wait or flush where you can, keep the old target running and lower TTLs earlier next time.

### 4. Response codes

NXDOMAIN: no such name. SERVFAIL: the resolver failed to get an answer. Empty NOERROR: the name exists without that record type.

### 5. Wrong address in the app

Hosts file, name service order, search domains, an application cache or an existing pooled connection. Compare with `getent` and inspect the live connections.

### 6. Moving a service

Lower the TTL at least one old TTL early, run both, switch the record, watch traffic on the old one and keep it until traffic stops, which may be longer than the TTL. Then raise the TTL again.

### 7. DNS failover

Health checks change the answer. Recovery is limited by detection time, TTL, clients that cache longer and open connections. A load balancer or anycast is faster for some cases.

### 8. Slow calls in a cluster

`ndots` and search suffixes multiply queries, cluster DNS may be overloaded or packets dropped, and upstream resolvers may be slow. Measure lookup time, use trailing dots, add node caching and scale cluster DNS.

### 9. Guarding automation

Validate before publishing, refuse empty or drastically smaller record sets, check the version at the moment of writing and not earlier, roll out in stages, keep a known good copy and give people a way to stop it.

### 10. Unreachable API

Healthy servers suggest the path to them. Resolve the name from outside and check the answer, then the authoritative servers, delegation and recent changes. Then connectivity, TLS and the load balancer.

## Quick recall

- Stub, recursive, root, TLD, authoritative.
- TTL is how long a copy lives.
- Negative answers are cached.
- `dig` skips `/etc/hosts`, `getent` does not.
- Ask the authoritative server to separate caching from wrong data.
- `ndots` can multiply lookups in pods.
- Lower TTLs before you change, not during.

Review these after 1, 3, 7, 21 and 60 days:

1. Which server gives the final answer for a zone?
2. What does the `aa` flag mean?
3. Which record sets the negative cache time?
4. What does `dig +trace` do?
5. When does DNS use TCP?
6. What is split horizon?
7. Why is DNS failover not instant?
8. What race caused the 2025 DynamoDB DNS failure?

## Wrapping up and further reading

When a name misbehaves, ask three things: who answered, how old the answer is and what the authoritative server says. Build the lab once, because following a delegation you wrote yourself makes the whole system concrete.

Further reading:

- [RFC 1034: domain names, concepts](https://www.rfc-editor.org/rfc/rfc1034)
- [RFC 1035: domain names, implementation](https://www.rfc-editor.org/rfc/rfc1035)
- [RFC 2308: negative caching](https://www.rfc-editor.org/rfc/rfc2308)
- [dig manual page](https://manpages.ubuntu.com/manpages/noble/en/man1/dig.1.html)
- [resolv.conf manual page](https://man7.org/linux/man-pages/man5/resolv.conf.5.html)
- [Kubernetes: DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [AWS: summary of the DynamoDB service disruption](https://aws.amazon.com/message/101925/)
