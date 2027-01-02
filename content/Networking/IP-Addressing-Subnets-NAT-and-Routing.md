---
title: "IP addressing and routing: CIDR, subnets, NAT, IPv6 and BGP"
date: 2026-12-29
tags: networking, ip, cidr, routing, nat, ipv6, bgp, interview
---

Your app server has the address `10.0.1.10`. It can reach the database next door, but how does it know that the database is next door and the payment provider is not? And how can a machine with a private address talk to the internet at all?

The short answer: an IP address has a network part and a host part, and the prefix length says where one ends and the other begins. Machines send local traffic directly and everything else to a router. Each router picks the most specific route it knows. Private machines reach the internet because something translates their address on the way out.

## Why it matters

Almost every cloud design starts with an address plan. A range that is too small runs out. Ranges that overlap cannot be connected later without painful workarounds. Interviewers ask you to subnet a block, explain NAT, or say why one host cannot reach another.

Read [OSI and TCP/IP models](OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md) first if ARP, frames and packets are not familiar.

## The pieces involved

```mermaid
flowchart LR
    H["Host 10.0.1.10"] --> R["Subnet router"]
    D["Database 10.0.2.10"] --- R
    R --> N["NAT: private to public"]
    N --> I["Internet routers, using BGP"]
    I --> S["Remote server"]
```

| Term | Meaning |
|---|---|
| Prefix | A block of addresses that share their leading bits |
| Subnet | A prefix assigned to one network segment |
| Route | A rule saying which way to send packets for a prefix |
| Default route | The route used when nothing more specific matches |
| NAT | Rewriting addresses as packets pass a device |
| BGP | The protocol networks use to tell each other which prefixes they can reach |

A postal comparison helps. The prefix is like a postcode: sorting offices far away only need the first part, and the final street is worked out locally.

## Addresses and CIDR

An IPv4 address is 32 bits, written as four numbers from 0 to 255. Each number is 8 bits, called an octet.

```text
10.0.1.10  =  00001010 . 00000000 . 00000001 . 00001010
```

CIDR notation, Classless Inter-Domain Routing, adds a slash and a number: how many leading bits are the network part. In `10.0.1.0/24`, the first 24 bits identify the network and the last 8 identify hosts.

So a block holds 2 to the power of (32 minus the prefix length) addresses. A bigger number after the slash means a smaller block.

| Prefix | Mask | Addresses |
|---|---|---|
| `/8` | 255.0.0.0 | 16,777,216 |
| `/16` | 255.255.0.0 | 65,536 |
| `/20` | 255.255.240.0 | 4,096 |
| `/24` | 255.255.255.0 | 256 |
| `/27` | 255.255.255.224 | 32 |
| `/28` | 255.255.255.240 | 16 |
| `/32` | 255.255.255.255 | 1 |

In a traditional subnet the first address names the network and the last is the broadcast address, so a `/24` has 254 usable hosts. Clouds reserve more. AWS keeps the first four and the last address of every subnet, so a `/24` gives 251.

## Subnetting step by step

The question is usually: given an address and a prefix, what are the network, the last address and the size?

Take `172.16.200.77/27`.

1. The mask is 27 bits. That is three full octets and 3 bits of the fourth.
2. The block size in the fourth octet is 2 to the power of 5, which is 32. Blocks start at 0, 32, 64, 96 and so on.
3. 77 falls in the block starting at 64.
4. So the network is `172.16.200.64/27`, the last address is `172.16.200.95`, and there are 30 usable hosts on a traditional network.

When the prefix ends in an earlier octet, do the same there. For `10.20.30.40/20`, the third octet moves in blocks of 16, so 30 falls in the block starting at 16. The network is `10.20.16.0/20`, running to `10.20.31.255`.

Python can check your answers:

```python
import ipaddress

net = ipaddress.ip_interface("172.16.200.77/27").network
print(net, net[0], net[-1], net.num_addresses)
# 172.16.200.64/27 172.16.200.64 172.16.200.95 32
```

### Dividing and combining

Each extra bit halves a block. A `/16` splits into four `/18` blocks, starting at third octet 0, 64, 128 and 192, or into 256 `/24` blocks.

The reverse is summarisation. `10.1.0.0/24` to `10.1.3.0/24` are four neighboring blocks that can be advertised as one `10.1.0.0/22`. Summaries keep routing tables small.

### Planning a network

Suppose you need public, private and database subnets in three zones.

- Choose a VPC or site range that no other network you might connect to already uses.
- Give the private subnets the most room, since workloads live there. Pods in some Kubernetes setups take an address each.
- Leave unused space. Growing later is much harder than reserving now.

```text
VPC            10.20.0.0/16
private   a, b, c   10.20.0.0/19    10.20.32.0/19   10.20.64.0/19
public    a, b, c   10.20.96.0/24   10.20.97.0/24   10.20.98.0/24
database  a, b, c   10.20.100.0/24  10.20.101.0/24  10.20.102.0/24
spare               10.20.128.0/17
```

## Private and special ranges

RFC 1918 sets aside three ranges for private networks. Anyone may use them, and internet routers do not carry them.

| Range | Span | Typical use |
|---|---|---|
| `10.0.0.0/8` | 10.0.0.0 to 10.255.255.255 | Cloud and company networks |
| `172.16.0.0/12` | 172.16.0.0 to 172.31.255.255 | Company networks, Docker |
| `192.168.0.0/16` | 192.168.0.0 to 192.168.255.255 | Homes and small offices |

The middle one is a common trap. `172.32.0.1` is not private.

| Range | Meaning |
|---|---|
| `127.0.0.0/8` | Loopback: this machine |
| `169.254.0.0/16` | Link-local: only this segment. Cloud metadata services use `169.254.169.254` |
| `100.64.0.0/10` | Shared space for carrier NAT, also used inside some cloud setups |
| `0.0.0.0/0` | Every address: the default route |
| `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` | Reserved for documentation |

## Routing and longest prefix match

A host first asks whether the destination is inside its own subnet. If so, it sends the frame directly. If not, it sends it to the router named in its routes.

A router, and Linux in general, may have several routes that match. The most specific one, with the longest prefix, wins. This rule is called longest prefix match.

```text
destination 10.20.5.9

0.0.0.0/0        via internet gateway     matches
10.0.0.0/8       via company network      matches
10.20.0.0/16     local                    matches and wins
```

```mermaid
flowchart TD
    P["Packet arrives"] --> M["Find all routes that contain the destination"]
    M --> Q{"Any match?"}
    Q -- no --> X["Drop and send unreachable"]
    Q -- yes --> L["Choose the longest prefix"]
    L --> T["Lower TTL and send to the next hop"]
```

Order in the table does not matter. When two routes have the same prefix, a metric or protocol preference decides. Linux can also choose between several routing tables using rules based on the source address and other fields, which is called policy routing.

Routes come from three places: the addresses on your own interfaces, static entries you or DHCP add, and routing protocols. Inside one organisation that is often OSPF or BGP. Between organisations it is BGP.

Every hop decides separately, and the reply follows its own decisions. The return path can differ from the outward one, and it can be missing altogether. Always check both directions.

## NAT

Private addresses cannot be routed on the internet, so a device at the edge rewrites them. This is network address translation.

```mermaid
sequenceDiagram
    participant H as Host 10.0.1.10
    participant N as NAT 203.0.113.1
    participant S as Server
    H->>N: from 10.0.1.10 port 44550
    N->>S: from 203.0.113.1 port 44550
    S-->>N: to 203.0.113.1 port 44550
    N-->>H: to 10.0.1.10 port 44550
```

The device records each connection, so it knows where replies belong. On Linux this is the connection tracking table. Many private hosts can share one public address because the port numbers keep connections apart, and the device changes a port if two hosts picked the same one.

| Kind | What it rewrites | Used for |
|---|---|---|
| Source NAT | The sender's address | Private hosts going out |
| Masquerade | Source NAT using whatever address the outgoing interface has | Home routers, containers |
| Destination NAT | The destination address | Port forwarding, publishing a service, some load balancing |

### Where NAT hurts

- Outside machines cannot start a connection to a private host without a forwarding rule. Do not treat that as a firewall. Filtering is a separate job.
- Ports run out. Connections from one public address to one destination address and port must each use a different source port. An AWS NAT gateway supports up to 55,000 simultaneous connections per IPv4 address to each unique destination.
- Idle entries expire. An AWS NAT gateway times out a connection idle for 350 seconds, so long-lived idle connections need keepalives.
- The server sees the NAT address, not the client, which affects logs, rate limits and allow lists.

[AWS VPC networking](../AWS/Networking/VPC-Networking-Subnets-Routing-and-Security.md) shows the AWS setup.

## IPv6 basics

IPv4 has about 4.3 billion addresses, which is not enough. IPv6 addresses are 128 bits, written as eight groups of hexadecimal digits.

```text
full       2001:0db8:0000:0000:0000:0000:0000:0001
shortened  2001:db8::1
```

Leading zeros in a group can be dropped, and one run of all-zero groups can become `::`. It can appear only once, or the length would be ambiguous.

A normal subnet is a `/64`. The first half names the network and the second half the interface.

| Range | Meaning |
|---|---|
| `2000::/3` | Global addresses, routable on the internet |
| `fe80::/10` | Link-local, present on every interface, never routed |
| `fc00::/7` | Unique local, private use |
| `::1` | Loopback |
| `2001:db8::/32` | Documentation |

What changes compared with IPv4:

- There is no broadcast. Multicast does those jobs.
- Neighbor Discovery replaces ARP.
- Hosts can build their own addresses from router advertisements, and DHCPv6 is also available.
- Routers never fragment.
- NAT is not needed to save addresses, so filtering must do the protecting.

### Dual stack

Most networks run both, called **dual stack**. A stack is the software that handles one kind of address, so a dual-stack machine, network or service handles both IPv4 and IPv6.

For a service, you can see it in DNS. An `A` record holds an IPv4 address and an `AAAA` record holds an IPv6 address. A dual-stack name has both, and the client picks one.

Some services keep the old name for IPv4 and offer a second name for dual stack. Amazon ECR does this:

```bash
dig +short A    123456789012.dkr.ecr.us-east-1.amazonaws.com   # IPv4 addresses
dig +short AAAA 123456789012.dkr.ecr.us-east-1.amazonaws.com   # no IPv6 addresses
dig +short AAAA 123456789012.dkr-ecr.us-east-1.on.aws          # has IPv6 addresses
```

Moving to the new name is then more than a network change. Anything that matches the hostname, such as a proxy allow list or a [registry login pattern](../Kubernetes/Troubleshooting/FailedMount-No-Basic-Auth-Credentials-After-Changing-the-ECR-Hostname.md), needs the new name too. Firewall rules and policies that list addresses need IPv6 ranges.

To let IPv6-only machines reach IPv4-only services, NAT64 translates, usually with DNS64 to produce addresses that lead to it.

## BGP at a high level

The internet is made of many independently run networks called autonomous systems, or AS. Each has a number. The Border Gateway Protocol, BGP, is how they tell each other which prefixes they can reach.

```mermaid
flowchart LR
    Y["AS 64500 owns 203.0.113.0/24"] -- "I can reach it" --> P["AS 64501, a provider"]
    P -- "reach it through 64501 then 64500" --> O["AS 64502, another network"]
```

A network announces a prefix to its neighbors. Each neighbor that passes it on adds its own AS number to the AS path. When a network hears several routes to the same prefix, it chooses using its own policy first, often based on cost and contracts, then things such as the shortest AS path.

Keep two decisions apart. BGP chooses the best route for each exact prefix. Forwarding then uses the longest prefix among the chosen routes. So a more specific announcement wins even if its path is worse.

| Term | Meaning |
|---|---|
| eBGP | BGP between different autonomous systems |
| iBGP | BGP carrying routes within one |
| Transit | Paying a provider to reach the rest of the internet |
| Peering | Two networks exchanging their own traffic directly |
| Anycast | Announcing one prefix from many places, so each user reaches a nearby one |

BGP largely trusts what neighbors say. Networks therefore filter what they accept, and many use RPKI, a signed record of which AS may originate a prefix and how specific it may be. It checks the origin, not the whole path.

BGP also appears inside data centers, and some Kubernetes network plugins use it to advertise pod ranges.

## Common mistakes

### Thinking a bigger slash number means a bigger network

Wrong: "`/28` is larger than `/24`." Right: `/28` has 16 addresses and `/24` has 256.

### Choosing a popular range for everything

Wrong: every environment uses `10.0.0.0/16`. Two such networks cannot be peered or joined by a VPN without translation. Right: keep a written plan with a unique range for each.

### Wrong subnet mask

A host with `/16` on a network that is really `/24` believes distant subnets are local. It asks for their MAC address with ARP, gets no answer and fails, while the internet may still work.

### Forgetting the return route

A request can arrive and the reply still go nowhere. Right: check routes at the destination too.

### Treating NAT as security

NAT blocks unsolicited inbound connections as a side effect. It does not filter outbound traffic or inspect anything. Use firewall rules.

### Blocking ICMPv6

IPv6 needs ICMPv6 for neighbor discovery and for "packet too big". Dropping it all breaks the network.

## Hands-on lab

Goal: build a small network with a router, then use NAT, longest prefix match, IPv6 and a broken subnet mask.

```mermaid
flowchart LR
    H["host 10.0.1.10"] --- R["router"]
    D["db 10.0.2.10"] --- R
    R --- W["web 203.0.113.10"]
    R --- O["other 192.0.2.10"]
```

`web` stands for a server on the internet: it has no route back to the private ranges. `other` will play an impostor. All addresses are private or reserved for documentation, and nothing leaves the container.

You need Docker. The lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM.

### Setup

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y iproute2 iputils-ping iptables conntrack curl python3
```

```bash
for n in host db router web other; do ip netns add $n; ip -n $n link set lo up; done
ip link add h0 netns host type veth peer name r-host netns router
ip link add d0 netns db type veth peer name r-db netns router
ip link add w0 netns web type veth peer name r-web netns router
ip link add o0 netns other type veth peer name r-other netns router
ip -n host addr add 10.0.1.10/24 dev h0
ip -n db addr add 10.0.2.10/24 dev d0
ip -n web addr add 203.0.113.10/24 dev w0
ip -n other addr add 192.0.2.10/24 dev o0
ip -n router addr add 10.0.1.1/24 dev r-host
ip -n router addr add 10.0.2.1/24 dev r-db
ip -n router addr add 203.0.113.1/24 dev r-web
ip -n router addr add 192.0.2.1/24 dev r-other
ip -n host link set h0 up
ip -n db link set d0 up
ip -n web link set w0 up
ip -n other link set o0 up
for i in r-host r-db r-web r-other; do ip -n router link set $i up; done
ip -n host route add default via 10.0.1.1
ip -n db route add default via 10.0.2.1
ip netns exec router sysctl -qw net.ipv4.ip_forward=1
```

### Step 1: read the routes

```bash
ip -n router route
ip -n host route get 10.0.2.10
ip netns exec host ping -c1 -W1 10.0.2.10
```

Expected: the router has one connected route per interface. The host reaches the database `via 10.0.1.1`, and the reply has `ttl=63`, one lower than it started.

### Step 2: add NAT

```bash
ip netns exec host ping -c1 -W1 203.0.113.10
```

Expected: 100% packet loss. The request arrives, but `web` has no route back to `10.0.1.10`.

```bash
ip netns exec router iptables -t nat -A POSTROUTING -s 10.0.0.0/16 -o r-web -j MASQUERADE
ip netns exec host ping -c1 -W1 203.0.113.10
```

It now works. Start two web servers that will both claim the address `198.51.100.10`, and make a request:

```bash
mkdir -p /srv/web /srv/other
echo "real service" > /srv/web/index.html
echo "impostor" > /srv/other/index.html
ip -n web addr add 198.51.100.10/32 dev lo
ip -n other addr add 198.51.100.10/32 dev lo
ip netns exec web python3 -m http.server 80 --directory /srv/web >/tmp/web.log 2>&1 &
ip netns exec other python3 -m http.server 80 --directory /srv/other >/tmp/other.log 2>&1 &
sleep 1
ip netns exec host curl -s --max-time 3 http://203.0.113.10/
ip netns exec router conntrack -L -p tcp
tail -1 /tmp/web.log
```

Expected: the server's log shows the request coming from `203.0.113.1`. The connection tracking entry shows both directions, trimmed here:

```console
src=10.0.1.10 dst=203.0.113.10 sport=44550 dport=80 src=203.0.113.10 dst=203.0.113.1 sport=80 dport=44550
```

### Step 3: longest prefix match

```bash
ip -n router route add 198.51.100.0/24 via 203.0.113.10
ip netns exec router iptables -t nat -A POSTROUTING -s 10.0.0.0/16 -o r-other -j MASQUERADE
ip netns exec host curl -s --max-time 3 http://198.51.100.10/
ip -n router route add 198.51.100.0/25 via 192.0.2.10
ip netns exec host curl -s --max-time 3 http://198.51.100.10/
ip -n router route
ip -n router route del 198.51.100.0/25
ip netns exec host curl -s --max-time 3 http://198.51.100.10/
```

Expected: `real service`, then `impostor`, then `real service` again. The original route never changed. A more specific one simply took over. Keep this in mind for the incident below.

### Step 4: IPv6

```bash
ip netns exec router sysctl -qw net.ipv6.conf.all.forwarding=1
ip -n host addr add fd00:1::10/64 dev h0 nodad
ip -n router addr add fd00:1::1/64 dev r-host nodad
ip -n router addr add fd00:2::1/64 dev r-db nodad
ip -n db addr add fd00:2::10/64 dev d0 nodad
ip -n host -6 route add default via fd00:1::1
ip -n db -6 route add default via fd00:2::1
sleep 2
ip netns exec host ping -6 -c1 -W2 fd00:2::10
ip -n host -6 addr show dev h0
ip -n host -6 neigh
```

Expected: the ping works. `h0` has your `fd00:` address and a `fe80:` link-local address you never configured. The neighbor table lists the router. The `nodad` option skips duplicate address detection to keep the lab quick.

### Break it

Someone types the wrong prefix length:

```bash
ip -n host addr flush dev h0 scope global
ip -n host addr add 10.0.1.10/16 dev h0
ip -n host route add default via 10.0.1.1
ip netns exec host ping -c1 -W1 10.0.2.10
ip netns exec host ping -c1 -W1 203.0.113.10
```

The database is unreachable, yet the internet server answers. Find out why before reading on. Try `ip -n host route get 10.0.2.10` and `ip -n host neigh`.

The answer: the route now says `10.0.2.10 dev h0` with no `via`, because the host thinks the database is on its own segment. The neighbor entry is `INCOMPLETE`, since nobody there answers for that address. Addresses outside `10.0.0.0/16` still go through the gateway.

Fix it:

```bash
ip -n host addr flush dev h0 scope global
ip -n host addr add 10.0.1.10/24 dev h0
ip -n host route add default via 10.0.1.1
ip netns exec host ping -c1 -W1 10.0.2.10
```

The flush removes both IPv4 and the global IPv6 address, which is fine at the end of the lab.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: the YouTube route hijack

RIPE NCC, a regional internet registry, published a study of this event from 24 February 2008. Times are UTC.

YouTube announced `208.65.152.0/22`. Pakistan set out to block the site. At 18:47, Pakistan Telecom (AS 17557) began announcing `208.65.153.0/24`, and its upstream provider PCCW Global passed that announcement to the rest of the internet.

Symptoms: routers around the world received a more specific route for part of YouTube's range, so longest prefix match sent that traffic to Pakistan.

Response:

| Time | Action | Effect |
|---|---|---|
| 20:07 | YouTube announced the same `/24` | BGP now had a choice, and some traffic still went to Pakistan |
| 20:18 | YouTube announced two `/25` blocks | Routers that received them preferred YouTube |
| 20:51 | The hijacked path grew longer by one AS | More routers preferred YouTube's `/24` |
| 21:01 | PCCW Global withdrew the routes from Pakistan Telecom's AS | The hijack ended |

```mermaid
flowchart TD
    A["YouTube: 208.65.152.0/22"] --> B["Hijack: 208.65.153.0/24, more specific"]
    B --> C["YouTube: two /25 blocks, more specific still"]
    C --> D["Upstream withdraws the bad route"]
```

The study also shows a limit of the defence: the `/25` announcements reached far fewer networks than the `/24`. In general, many networks filter blocks that small, so announcing something more specific only goes so far.

Root cause: a route meant to block a site was announced beyond the network that made it, and the upstream provider accepted it and spread it.

Lessons:

- Filter what you accept from customers and what you send to others.
- Watch how your prefixes look from outside, and alert on a new origin or a more specific block.
- Publish RPKI records so others can reject wrong origins.
- Agree in advance who to call. Much of the fix here depended on another company.

Source: [RIPE NCC: YouTube hijacking, a RIS case study](https://www.ripe.net/about-us/news/youtube-hijacking-a-ripe-ncc-ris-case-study/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Network is unreachable | No matching route | `ip route` |
| One other subnet fails, internet works | Wrong subnet mask or overlapping range | `ip addr`, `ip route get` |
| Request arrives, no reply | Missing return route or NAT | Routes on the far side, a capture there |
| Private host cannot reach the internet | No default route, NAT missing or filtering | Route table, NAT rules, security rules |
| New connections fail under load through NAT | Port or connection table exhaustion | NAT gateway error metrics, `conntrack -C` |
| Idle connections drop | NAT idle timeout | Keepalive settings |
| VPN or peering cannot reach a subnet | Overlapping ranges or missing route | Both address plans |
| Works over IPv4 only | IPv6 route or filter missing | `ip -6 route`, `ping -6` |

## At scale

### Address space is a design limit

- Containers can use addresses quickly. With the AWS VPC CNI, pods take addresses from the VPC subnets, so subnet size limits how far a cluster can grow.
- Connecting many networks needs unique ranges. Record allocations centrally and allocate from it, not from memory.
- Summarisable allocation, such as one block per region, keeps route tables short.

### NAT as a bottleneck

NAT holds state for every connection, so it has limits on ports, connections and throughput. Reuse connections, spread traffic across more addresses or gateways, and keep traffic to cloud services off NAT with private endpoints. Put a gateway in each zone, so one zone's failure does not remove internet access from the others.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Large subnets | Room to grow | Address space used up sooner |
| Many small subnets | Separation and control | More routes and rules, waste per subnet |
| One shared NAT | Lower cost, one outgoing address | A shared failure point and limit |
| NAT per zone | Resilience, less cross-zone traffic | Higher cost |
| Public IPv6 addresses | No NAT | Filtering must be right |

### What a staff engineer watches

- Free addresses in each subnet, with an alert well before zero.
- NAT connection counts, errors and bytes processed.
- Route table changes, reviewed like code.
- BGP session state and the prefixes announced and received, if you run BGP.
- External checks that your own prefixes are still reached the way you expect.

## Interview questions

Answer each out loud, and work the sums by hand.

### Basic

1. How many addresses are in a `/26`, and how many are usable in an AWS subnet of that size?
   - Follow-up: what network is `192.168.1.130/26` in?
2. What are the private IPv4 ranges?
   - Follow-up: is `172.32.0.1` private?

### Intermediate

3. A router has routes for `0.0.0.0/0`, `10.0.0.0/8` and `10.20.0.0/16`. Where does a packet for `10.20.5.9` go?
   - Follow-up: does the order of the routes matter?
4. How does NAT let many hosts share one address?
   - Follow-up: what limits the number of connections?
5. What changes with IPv6?
   - Follow-up: if there is no NAT, what protects hosts?

### Senior and staff

6. Design the address plan for an organisation with several regions and many clusters.
   - Follow-up: two acquired companies use the same range. Now what?
7. How does BGP choose a route, and where does longest prefix match fit?
   - Follow-up: how would you defend against a hijack of your prefix?
8. Services behind a NAT gateway fail to connect at peak. Investigate.

### Live troubleshooting

9. "My server can reach the internet but not the database in the next subnet." Walk through it.

## Answer outlines

### 1. A /26

64 addresses. AWS reserves five, leaving 59. `192.168.1.130/26` is in `192.168.1.128/26`, which ends at `.191`.

### 2. Private ranges

`10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`. The second ends at `172.31.255.255`, so `172.32.0.1` is not private.

### 3. Route choice

The `/16`, as the longest matching prefix. Order does not matter.

### 4. NAT

It rewrites the source address, and the port if needed, records the mapping and reverses it for replies. Source ports per destination, the size of the connection table and the number of public addresses limit it. Idle timeouts also apply.

### 5. IPv6

128-bit addresses, `/64` subnets, link-local addresses, Neighbor Discovery, multicast in place of broadcast and no router fragmentation. Security groups and firewalls protect hosts, plus gateways that allow only outbound connections where wanted.

### 6. Address plan

Reserve a large block, divide it by region then environment then cluster, keep it summarisable, leave room and track it in one place. Size pod ranges explicitly. For overlapping acquisitions, renumber when you can. Meanwhile expose only the needed services through private endpoints, proxies or NAT.

### 7. BGP

For each prefix it compares routes by local policy, then attributes such as AS path length. Forwarding then takes the longest prefix. For defence, publish RPKI records, filter, monitor announcements from outside, and have contacts ready. Announcing a more specific block can help, but filtering limits how far very small blocks travel.

### 8. NAT at peak

Check NAT error and connection metrics, then whether one destination takes most connections, which suggests port exhaustion. Look at connection reuse and retry storms. Reuse connections, add addresses or gateways, or use private endpoints.

### 9. Next subnet

Check the address and mask, then `ip route get` for the database. Then the gateway's neighbor entry, routes on the router and the return route, then firewall or security group rules, then whether the database is listening. Capture at each end to see where the packet stops.

## Quick recall

- `/n` leaves 32 minus n host bits.
- Private: `10/8`, `172.16/12`, `192.168/16`.
- Longest prefix wins.
- Check the route back.
- NAT keeps state and can run out of ports.
- IPv6: `/64` subnets, link-local everywhere, no broadcast.
- BGP trusts neighbors, so filter and verify.

Review these after 1, 3, 7, 21 and 60 days:

1. How many addresses are in a `/20`?
2. What is the block size in the last octet for a `/28`?
3. Which five addresses does AWS reserve in a subnet?
4. What does the `MASQUERADE` target do?
5. Why did YouTube's `/25` announcements beat the `/24`?
6. What does `fe80::` tell you about an address?
7. What does RPKI check, and what does it not check?
8. Why can a wrong mask break one subnet but not the internet?

## Wrapping up and further reading

Most routing questions come down to two things: which prefix matches most specifically, and how does the reply get home. Practise subnetting until it takes seconds, then run the lab and break the mask yourself.

Further reading:

- [RFC 4632: CIDR](https://www.rfc-editor.org/rfc/rfc4632)
- [RFC 1918: private address allocation](https://www.rfc-editor.org/rfc/rfc1918)
- [RFC 8200: the IPv6 specification](https://www.rfc-editor.org/rfc/rfc8200)
- [RFC 4271: BGP-4](https://www.rfc-editor.org/rfc/rfc4271)
- [RFC 6811: BGP prefix origin validation](https://www.rfc-editor.org/rfc/rfc6811)
- [AWS: subnet CIDR blocks](https://docs.aws.amazon.com/vpc/latest/userguide/subnet-sizing.html)
- [AWS: NAT gateway basics](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-basics.html)
- [AWS: troubleshooting NAT gateways](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-troubleshooting.html)
- [RIPE NCC: YouTube hijacking case study](https://www.ripe.net/about-us/news/youtube-hijacking-a-ripe-ncc-ris-case-study/)
