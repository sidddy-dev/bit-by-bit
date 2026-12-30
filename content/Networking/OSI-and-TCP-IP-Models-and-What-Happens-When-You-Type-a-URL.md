---
title: "OSI and TCP/IP models: what happens when you type a URL"
date: 2026-12-29
tags: networking, osi, tcp/ip, mtu, arp, interview
---

You type `https://example.com`, press Enter, and a page appears. In that fraction of a second your computer looked up a name, found its way off the local network, opened a connection, agreed on encryption and moved data across machines owned by strangers. What actually happened?

The short answer is that networking is split into layers. Each layer does one job, adds its own small label to your data and hands it to the layer below. The other end removes the labels in reverse order. Once you can follow those labels, both the interview question and most network faults become much easier.

## Why it matters

"What happens when you type a URL?" is one of the most common interview questions, because it shows how deep you can go on any part of the path. At work, the layers give you an order for debugging: is it the name, the route, the port, the certificate or the application?

This is the first networking article. The [Linux networking stack](../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md) covers how one Linux machine routes, filters and receives packets.

## The pieces involved

```mermaid
flowchart LR
    C["Your laptop"] --> W["Switch or Wi-Fi"]
    W --> G["Gateway router"]
    G --> I["Many routers"]
    I --> L["Load balancer"]
    L --> S["Web server"]
```

A switch moves traffic within one local network. A router moves traffic between networks, and the router your computer uses to leave its own network is its default gateway. A load balancer shares incoming work between servers.

| Term | Meaning |
|---|---|
| Protocol | An agreed set of rules for talking |
| Header | A label added in front of the data, saying how to deliver it |
| Payload | What a layer is carrying for the layer above |
| MAC address | A hardware address, used to reach a neighbor on the same local network |
| IP address | A network address, used to reach a machine across networks |
| Port | A number that picks one program on a machine |

An analogy helps. A letter goes inside an envelope with a street address, and the envelope goes into a mail bag for the next sorting office. The bag changes at every office. The envelope does not.

## The two models

A model is a shared way of naming the jobs. The OSI model has seven layers and is mostly used as vocabulary. The TCP/IP model has four and is closer to how the internet is built.

| TCP/IP layer | OSI layers | Unit | Addressed by | Examples |
|---|---|---|---|---|
| Application | 7 Application, 6 Presentation, 5 Session | Message | Names and URLs | HTTP, DNS |
| Transport | 4 Transport | Segment or datagram | Port | TCP, UDP |
| Internet | 3 Network | Packet | IP address | IP, ICMP |
| Link | 2 Data link, 1 Physical | Frame, then bits | MAC address | Ethernet, Wi-Fi |

- The application layer is what your program means, such as "give me this page".
- The transport layer delivers to the right program. TCP gives an ordered, reliable stream of bytes. UDP sends separate messages with no delivery promise.
- The internet layer delivers to the right machine, across many networks. It makes a best effort and may drop packets. ICMP is its companion for error reports and tests such as `ping`.
- The link layer delivers to the next machine on the same local network.

When people say "layer 4 load balancer", they mean one that decides using IP addresses and ports. A "layer 7" one reads the request itself, such as the URL path.

Real protocols do not always fit neatly. TLS, which encrypts traffic, sits between the transport and the application. ARP, covered below, sits between the link and internet layers. Say that in an interview rather than forcing it into a box.

## Encapsulation

Wrapping data in headers, layer by layer, is called encapsulation. Your HTTP request is wrapped by TCP, then IP, then Ethernet:

```text
[ Ethernet header | IP header | TCP header  | HTTP request | checksum ]
  14 bytes          20 bytes    20 or more    your data      4 bytes
```

The sizes are for IPv4 without options in the IP header. The receiver unwraps in reverse, and each header says who is next:

1. The Ethernet header's type field says the payload is IPv4, `0x0800`.
2. The IP header's protocol field says the payload is TCP, number 6.
3. The TCP header's destination port says which program gets the data, such as port 443.

```mermaid
flowchart TD
    A["HTTP request"] --> B["TCP adds ports and sequence numbers"]
    B --> C["IP adds source and destination addresses"]
    C --> D["Ethernet adds MAC addresses and a checksum"]
    D --> E["Signals on cable, fiber or radio"]
```

### What changes at each hop

Here is one TCP connection request from a lab client to a server two routers away, captured at both ends. The lines are trimmed.

```console
# leaving the client
2a:e6:04:3d:5f:91 > 22:15:71:c3:82:ce, IPv4, ttl 64
    10.1.0.2.59218 > 10.2.0.2.8000: Flags [S], options [mss 1460, ...]

# arriving at the server
36:d9:e9:31:fe:19 > fa:1d:24:fc:b7:f0, IPv4, ttl 62
    10.1.0.2.59218 > 10.2.0.2.8000: Flags [S], options [mss 1460, ...]
```

Both MAC addresses are different. The IP addresses and ports are the same. The TTL, a hop counter that stops packets from looping forever, dropped by one at each router.

That is the key idea: a frame is for one hop, and a packet is for the whole journey. The exception is network address translation, or NAT, where a router deliberately rewrites IP addresses and often ports. Your home router does this so that many devices can share one public address.

## ARP

To send a frame, your computer needs the MAC address of the next machine. It knows only IP addresses. The Address Resolution Protocol, ARP, bridges the two for IPv4.

It first asks whether the destination is on its own network, by comparing addresses using the subnet mask. The answer decides whose MAC address it needs.

```mermaid
flowchart TD
    A["Destination IP"] --> Q{"Same local network?"}
    Q -- yes --> D["Find the MAC of the destination"]
    Q -- no --> G["Find the MAC of the gateway"]
    D --> S["Send the frame"]
    G --> S
```

This catches many people out. For a server across the internet, your computer never learns the server's MAC address. It sends the frame to the gateway, with the server's IP address inside.

The question goes to everyone on the local network, and the owner answers directly. This is real output from the lab:

```console
2a:e6:04:3d:5f:91 > ff:ff:ff:ff:ff:ff, ARP: Request who-has 10.1.0.1 tell 10.1.0.2
22:15:71:c3:82:ce > 2a:e6:04:3d:5f:91, ARP: Reply 10.1.0.1 is-at 22:15:71:c3:82:ce
```

`ff:ff:ff:ff:ff:ff` is the broadcast address. The answer is cached, and `ip neigh` shows it:

```console
$ ip neigh
10.1.0.1 dev c0 lladdr 22:15:71:c3:82:ce REACHABLE
```

Things worth knowing for senior questions:

- ARP has no authentication. A hostile machine on the same network can answer for the gateway and intercept traffic, which is called ARP spoofing.
- A machine can announce itself without being asked. This "gratuitous ARP" is how some failover tools move a shared IP address to a standby server.
- IPv6 does not use ARP. It uses Neighbor Discovery, built on ICMPv6.
- Cloud virtual networks often behave differently. AWS VPC does not support broadcast, so do not assume that a failover design relying on gratuitous ARP will work there. Move the address through the cloud provider's API instead.

## MTU, MSS and fragmentation

The maximum transmission unit, MTU, is the largest IP packet a link can carry in one frame. On ordinary Ethernet it is 1,500 bytes. The smallest MTU along a route is the path MTU.

TCP avoids oversized packets by telling the other side its maximum segment size, MSS: the most data it wants in one segment. It is sent when the connection opens.

```text
MTU                              1,500
minus IPv4 header                   20
minus TCP header                    20
MSS                              1,460
minus TCP timestamps option         12
data usually in each segment     1,448
```

With IPv6 the IP header is 40 bytes, so the MSS is 1,440.

### When a packet is too big

IPv4 allows a router to cut a packet into fragments. This is best avoided: losing one fragment loses the whole packet, and only the first fragment carries the port numbers, which upsets firewalls and load balancers.

So TCP normally sets a "don't fragment" flag. A router that cannot forward the packet drops it and sends back an ICMP message saying "fragmentation needed", with the MTU that would fit. The sender remembers it and sends smaller packets. This is path MTU discovery.

```mermaid
sequenceDiagram
    participant S as Server
    participant R as Router with a small link
    participant C as Client
    S->>R: 1500 byte packet, do not fragment
    R-->>S: ICMP fragmentation needed, MTU 1400
    S->>R: 1400 byte packet
    R->>C: 1400 byte packet
```

IPv6 routers never fragment. They send an ICMPv6 "packet too big" message, and every IPv6 link must carry at least 1,280 bytes.

### The black hole

If a firewall drops that ICMP message, the sender never learns. It retransmits the same large packet again and again. Small things still work: the connection opens and short replies arrive. Large transfers hang. Remember this pattern, because it is a favourite interview scenario.

Tunnels and overlay networks add their own headers, leaving less room. VXLAN over IPv4 adds 50 bytes, so a 1,500-byte network carries an inner MTU of 1,450.

## What happens when you type a URL

Assume `https://example.com/`, no cached answers and HTTP over TCP.

```mermaid
sequenceDiagram
    participant B as Browser
    participant G as Gateway
    participant D as DNS resolver
    participant S as Server
    B->>G: ARP for the gateway MAC
    G-->>B: MAC address
    B->>D: What is the address of example.com?
    D-->>B: An IP address
    B->>S: TCP SYN
    S-->>B: SYN and ACK
    B->>S: ACK
    B->>S: TLS ClientHello with the server name
    S-->>B: ServerHello, certificate and Finished
    B->>S: Finished, then the HTTP request
    S-->>B: HTTP response
```

1. Parse the URL. The scheme is `https`, the host is `example.com`, the port is 443 by default and the path is `/`. The browser may upgrade to HTTPS from its own rules, or answer from its cache without touching the network.
2. Find the next hop. The computer picks a route and, if it does not already know the gateway's MAC address, uses ARP.
3. Resolve the name. The browser and operating system check their caches. Otherwise a DNS resolver is asked, and it asks the root, top-level domain and authoritative servers as needed. DNS usually uses UDP port 53, though encrypted forms exist.
4. Open a TCP connection with a three-way handshake: SYN, then SYN and ACK, then ACK. Along the way a NAT router may rewrite your address and port.
5. Secure it with TLS. The client names the site it wants, called SNI, and checks the server's certificate. Both sides agree on keys and on the HTTP version, using ALPN. TLS 1.3 normally needs one round trip. See [TLS](TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md).
6. Send the HTTP request. It often reaches a content delivery network first, then a load balancer, an application server and perhaps a database.
7. Receive the response. TCP delivers it in order, acknowledging and retransmitting as needed.
8. Render the page. The browser reads the HTML and fetches style sheets, scripts and images, reusing connections where it can.

HTTP/3 differs at steps 4 and 5. It runs on QUIC over UDP, which combines the transport and TLS handshakes into one round trip.

### Where the time goes

A round trip is the time for a message to go and an answer to return. With a 100 millisecond round trip, the TCP handshake, TLS handshake and request cost about 300 milliseconds before the first byte, plus DNS and server time. This is why nearby edge servers and reused connections matter.

You can measure the stages with `curl`:

```bash
curl -s -o /dev/null -w 'dns %{time_namelookup}\nconnect %{time_connect}\ntls %{time_appconnect}\nfirst byte %{time_starttransfer}\ntotal %{time_total}\n' https://example.com
```

One real run printed:

```text
dns 0.008842
connect 0.013659
tls 0.083975
first byte 0.096440
total 0.096689
```

Each number is seconds since the start, so subtract to get a stage. Here the TCP connection took about 5 milliseconds and TLS about 70. A very short connect followed by a much longer TLS step can be a hint that something nearby, such as a proxy, answered the TCP connection.

In an interview, give the whole path in a minute, then ask which part to explore.

## Debugging layer by layer

| Question | Layer | Command |
|---|---|---|
| Is the interface up and the neighbor known? | Link | `ip link`, `ip neigh` |
| Is there a route, and where does it stop? | Internet | `ip route get`, `ping`, `mtr` |
| Does the name resolve? | Application | `dig example.com` |
| Is the port reachable? | Transport | `nc -vz example.com 443`, `ss -lnt` on the server |
| Is the certificate right? | TLS | `openssl s_client -connect example.com:443 -servername example.com` |
| Does the request succeed? | Application | `curl -v`, then server logs |

You do not have to start at the bottom. `curl -v` shows how far a request gets, and the message tells you where to look:

| What you see | What it suggests |
|---|---|
| Could not resolve host | DNS |
| Connection refused | The host answered, but nothing is listening or a firewall rejects it |
| Connection timed out | Packets or replies are being lost or dropped |
| Certificate error | TLS name, expiry, chain or an intercepting proxy |
| HTTP 500 to 599 | The network worked, so look at the application or its dependencies |
| Connects, then a large reply stalls | MTU, among other causes |

## Common mistakes

### Trusting ping

Wrong: "Ping works, so the network is fine." Right: ping tests ICMP with a small packet. It does not prove that a TCP port is open or that large packets get through.

### Blocking all ICMP

Wrong: dropping every ICMP message "for security". Right: allow at least the messages that report errors, especially "fragmentation needed" and IPv6 "packet too big".

### Testing MTU without the flag

Wrong: `ping -s 2000 host`. The packet may simply be fragmented, and the ping succeeds. Right: `ping -M do -s 1472 host`, which forbids fragmentation. The 1,472 bytes plus 8 of ICMP and 20 of IP make 1,500.

### Expecting the server's MAC address

Wrong: looking for a remote server in `ip neigh`. Right: only neighbors appear there. For a remote server, check the entry for the gateway.

### Mixing up MTU and MSS

MTU is the largest IP packet on a link. MSS is the largest amount of TCP data in a segment, and each side announces its own.

### Believing oversized captures

Network cards and drivers often split and join segments to save work. A capture on the sending host can then show a "packet" far larger than the MTU. It was split before it reached the wire.

## Hands-on lab

Goal: watch ARP and encapsulation happen, then create an MTU black hole and fix it three ways.

```mermaid
flowchart LR
    C["client 10.1.0.2"] --- R1["r1"]
    R1 --- R2["r2"]
    R2 --- S["server 10.2.0.2"]
```

The client and server are two routers apart. The link between `r1` and `r2` is the one you will make narrow.

You need Docker. The lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM.

### Setup

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container, install the tools:

```bash
apt-get update && apt-get install -y iproute2 iputils-ping iptables tcpdump curl python3 ethtool
```

Then build the network. The `ethtool` line turns off offloading, so captures show the real packets.

```bash
for n in client r1 r2 server; do ip netns add $n; ip -n $n link set lo up; done
ip link add c0 netns client type veth peer name r1a netns r1
ip link add r1b netns r1 type veth peer name r2a netns r2
ip link add r2b netns r2 type veth peer name s0 netns server
ip -n client addr add 10.1.0.2/24 dev c0
ip -n r1 addr add 10.1.0.1/24 dev r1a
ip -n r1 addr add 10.12.0.1/24 dev r1b
ip -n r2 addr add 10.12.0.2/24 dev r2a
ip -n r2 addr add 10.2.0.1/24 dev r2b
ip -n server addr add 10.2.0.2/24 dev s0
for pair in "client c0" "r1 r1a" "r1 r1b" "r2 r2a" "r2 r2b" "server s0"; do
  set -- $pair
  ip -n $1 link set $2 up
  ip netns exec $1 ethtool -K $2 tso off gso off gro off tx off >/dev/null
done
ip -n client route add default via 10.1.0.1
ip -n server route add default via 10.2.0.1
ip -n r1 route add 10.2.0.0/24 via 10.12.0.2
ip -n r2 route add 10.1.0.0/24 via 10.12.0.1
ip netns exec r1 sysctl -qw net.ipv4.ip_forward=1
ip netns exec r2 sysctl -qw net.ipv4.ip_forward=1
```

### Step 1: watch ARP

```bash
ip -n client neigh
ip netns exec client tcpdump -i c0 -e -n -c 2 arp &
sleep 1
ip netns exec client ping -c1 10.2.0.2
sleep 1
ip -n client neigh
```

Expected: the first `neigh` prints nothing. The capture shows a broadcast request for `10.1.0.1` and a reply. The cache then holds the gateway, not the server.

### Step 2: watch the headers change

Start a web server with a small and a large file:

```bash
mkdir -p /srv/www
echo hello > /srv/www/small.txt
head -c 1000000 /dev/zero > /srv/www/big.bin
ip netns exec server python3 -m http.server 8000 --directory /srv/www >/tmp/http.log 2>&1 &
```

Capture the first packet at both ends:

```bash
ip netns exec client tcpdump -i c0 -e -n -v -c 1 'tcp dst port 8000' >/tmp/c.txt 2>/dev/null &
ip netns exec server tcpdump -i s0 -e -n -v -c 1 'tcp dst port 8000' >/tmp/s.txt 2>/dev/null &
sleep 1
ip netns exec client curl -s http://10.2.0.2:8000/small.txt
sleep 1
cat /tmp/c.txt /tmp/s.txt
```

Expected: different MAC addresses, TTL 64 then 62, the same IP addresses and ports, and `mss 1460`.

### Step 3: narrow the middle link

```bash
ip -n r1 link set r1b mtu 1400
ip -n r2 link set r2a mtu 1400
ip netns exec client curl -s -o /dev/null -w 'code %{http_code} bytes %{size_download} time %{time_total}\n' --max-time 10 http://10.2.0.2:8000/big.bin
ip -n server route get 10.1.0.2
```

Expected: all 1,000,000 bytes arrive, and the route shows `mtu 1400` with an expiry time. The server was told by `r2` and remembered.

Now probe the limit. A 1,372 byte ping makes a 1,400 byte packet:

```bash
ip netns exec client ping -c1 -M do -s 1372 10.2.0.2
ip netns exec client ping -c1 -M do -s 1373 10.2.0.2
```

Expected: the first works. The second reports `Frag needed and DF set (mtu = 1400)`.

### Break it

Now play the careless firewall, then forget what both ends learned:

```bash
for r in r1 r2; do ip netns exec $r iptables -A OUTPUT -p icmp --icmp-type fragmentation-needed -j DROP; done
ip -n server route flush cache
ip -n client route flush cache
ip netns exec client curl -s -o /dev/null -w 'small: code %{http_code} bytes %{size_download}\n' --max-time 10 http://10.2.0.2:8000/small.txt
ip netns exec client curl -s -o /dev/null -w 'big: code %{http_code} bytes %{size_download} time %{time_total}\n' --max-time 10 http://10.2.0.2:8000/big.bin
```

In a test run, the small file arrived. The large one returned status 200 with 0 bytes and gave up after 10 seconds. The response headers were small enough to get through, and the body was not.

Diagnose it before reading on. Watch the server's large packets arrive at `r2` while you repeat the download:

```bash
ip netns exec r2 tcpdump -i r2b -n -c 14 'src 10.2.0.2 and greater 1000' &
sleep 1
ip netns exec client curl -s -o /dev/null --max-time 10 http://10.2.0.2:8000/big.bin
sleep 1
```

You should see a burst of large segments, then the first one, shown as `seq 0:1448`, sent again and again with growing gaps. Nothing acknowledges it.

### Three fixes

First, clamp the MSS. The routers rewrite the value in the opening handshake, so both ends send smaller segments:

```bash
for r in r1 r2; do ip netns exec $r iptables -t mangle -A FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu; done
ip netns exec client curl -s -o /dev/null -w 'bytes %{size_download}\n' --max-time 10 http://10.2.0.2:8000/big.bin
```

The download works, and a capture at the server now shows `mss 1360`. Remove the rules before the next test:

```bash
for r in r1 r2; do ip netns exec $r iptables -t mangle -D FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu; done
```

Second, let the server's TCP detect the black hole by itself:

```bash
ip netns exec server sysctl -w net.ipv4.tcp_mtu_probing=1
ip netns exec client curl -s -o /dev/null -w 'bytes %{size_download} time %{time_total}\n' --max-time 30 http://10.2.0.2:8000/big.bin
ip netns exec server sysctl -w net.ipv4.tcp_mtu_probing=0
```

It works, but it took about 6 seconds in a test run, because TCP first had to time out. It is a safety net, not a cure.

Third, fix the real fault by allowing the ICMP messages again:

```bash
for r in r1 r2; do ip netns exec $r iptables -D OUTPUT -p icmp --icmp-type fragmentation-needed -j DROP; done
ip -n server route flush cache
ip netns exec client curl -s -o /dev/null -w 'bytes %{size_download} time %{time_total}\n' --max-time 10 http://10.2.0.2:8000/big.bin
```

Expected: the whole file in a few milliseconds.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: Cloudflare and lost ICMP messages

Cloudflare described this on its engineering blog.

Symptoms: a very small number of users behind IP tunnels, mostly carrying IPv6 over IPv4, could not reach Cloudflare services. Tunnels have a smaller MTU, so these users depended on path MTU discovery.

Detection: the post mentions that a couple of affected users reported the problem.

Root cause: Cloudflare had increased its use of ECMP, equal cost multi-path routing, to spread traffic across servers. The router picks a server by hashing packet fields. For TCP it used addresses and ports. For ICMP it used only the addresses, and the "too big" message comes from some router's address, not the user's. So the message could land on a different server from the one holding the connection.

```mermaid
flowchart LR
    R["Router with a small link"] -- "ICMP too big" --> E["ECMP router"]
    U["User traffic"] --> E
    E -- "TCP connection" --> A["Server A"]
    E -- "ICMP goes elsewhere" --> B["Server B"]
```

Fix: as temporary measures, Cloudflare lowered the MTU on IPv6 paths to 1,280 and enabled Linux's path MTU probing for IPv4. For a fuller solution it built a small daemon, `pmtud`, that broadcasts these ICMP messages to all servers, so the right one receives them.

Lesson: no firewall had to block anything. A load balancing change was enough to stop an error message reaching its destination. When you add a layer that spreads traffic, ask what happens to the ICMP messages that belong to those connections.

Source: [Cloudflare: Path MTU discovery in practice](https://blog.cloudflare.com/path-mtu-discovery-in-practice/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `ip neigh` shows FAILED for the gateway | Gateway down or wrong subnet | `ip link`, `ip addr`, the subnet mask |
| Local hosts work, remote ones do not | Missing or wrong default route | `ip route` |
| IP address works, name does not | DNS | `dig`, the resolver settings |
| Ping works, port does not | Service down or firewall | `ss -lnt`, firewall rules |
| Connection opens, large transfers hang | Path MTU black hole | `ping -M do`, ICMP rules |
| Only VPN or tunnel users fail | Smaller path MTU | MSS in the SYN, clamping rules |
| Works from some places only | Routing or filtering on one path | `mtr` from both ends |
| Intermittent failures to one address | Two machines using the same IP | Whether its MAC changes in `ip neigh` |

## At scale

### Where MTU differs

- Overlay networks in containers and clusters add headers. Set the inner MTU to match, and check it after changing the network plugin.
- Data centers may use jumbo frames. On AWS, instances can use 9,001 bytes inside a VPC, but traffic over an internet gateway or a VPN connection is limited to 1,500.
- A mismatch often hides until a large response, a big header or a bulk copy appears, so test with realistic sizes.

### Load balancers and layers

| Choice | You gain | You pay |
|---|---|---|
| Layer 4 balancing | Speed, works for any TCP or UDP protocol | Cannot route on the request |
| Layer 7 balancing | Routing by path or header, retries, TLS handling | More work per request, more to configure |

A layer 7 proxy ends one connection and opens another. The server then sees the proxy's IP address, and the client address has to be passed in a header or the PROXY protocol. Path MTU and timeouts are separate on each side.

### Neighbor tables

On a large flat network every host may need thousands of neighbor entries, and Linux limits the table. The [Linux networking stack](../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md) article describes a real outage of this kind.

### What a staff engineer watches

- TCP retransmissions, connection failures and resets, per service and per zone.
- Interface errors and drops.
- Synthetic checks that transfer large bodies, not just small health checks.
- DNS time and failures, and TLS handshake time.
- A written MTU for each network and tunnel, checked when anything in the path changes.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. Name the four TCP/IP layers and what each delivers to.
   - Follow-up: where does TLS fit?
2. What does ARP do?
   - Follow-up: whose MAC address do you need for a server on another network?

### Intermediate

3. What changes and what stays the same when a packet crosses a router?
   - Follow-up: what changes if the router does NAT?
4. What is the difference between MTU and MSS?
   - Follow-up: how does a sender learn the path MTU?
5. What happens when you type a URL and press Enter?
   - Follow-up: how does HTTP/3 change it?

### Senior and staff

6. Small requests succeed but large uploads hang, and only for VPN users. What do you do?
   - Follow-up: you cannot change the firewall in the middle. What now?
7. You put several servers behind ECMP and some users now stall. Why might that be?
   - Follow-up: how would you prove it?
8. After moving to an overlay network, some services fail on large responses. Explain.

### Live troubleshooting

9. "The site is down for our customers, but it works for you." Walk through your investigation.

## Answer outlines

### 1. Four layers

Application delivers meaning between programs, transport delivers to a port, internet delivers to an IP address across networks and link delivers to the next hop by MAC address. TLS sits between application and transport.

### 2. ARP

It finds the MAC address for an IPv4 address on the local network, by broadcasting a question and caching the reply. For a remote server you need the gateway's MAC.

### 3. Crossing a router

The router replaces the frame, so MAC addresses change. It reduces the TTL and updates the IP header checksum. IP addresses and ports stay. With NAT, an address and often a port are rewritten, checksums are updated and the router keeps a table so replies can be mapped back.

### 4. MTU and MSS

MTU limits an IP packet on a link. MSS limits TCP data per segment and is announced when the connection opens. Path MTU discovery relies on routers returning ICMP errors for packets that are too big and must not be fragmented.

### 5. Typing a URL

Parse and check caches, choose a route and use ARP, resolve the name, TCP handshake, TLS handshake with certificate check, HTTP request through CDN and load balancer to the application, response, then render and fetch other resources. HTTP/3 uses QUIC over UDP with a combined handshake.

### 6. VPN users

Suspect path MTU. Compare with a user off the VPN, test with `ping -M do` at different sizes and capture to see large segments being retransmitted. Allow the ICMP messages. If you cannot, clamp the MSS at the VPN device or lower the interface or route MTU, and consider MTU probing on the server.

### 7. ECMP

ICMP "too big" messages are hashed differently from the TCP connection they refer to, so they reach the wrong server. Prove it by capturing on several servers for the ICMP message while one affected connection stalls. Fix with routing that forwards such errors correctly, distribution of the ICMP messages, or a lower MSS.

### 8. Overlay network

The overlay's headers reduce the space for the inner packet. If the inner MTU is too high and errors are not delivered, large packets vanish. Set the correct inner MTU.

### 9. Down for them, not for you

Get the exact error, time, location and network. Check DNS answers from their side, then reachability, TLS and HTTP status, since each points to a different layer. Compare paths, look at recent changes and regional dashboards, and check edge and load balancer logs for their requests.

## Quick recall

- Application, transport, internet, link: message, segment, packet, frame.
- A frame is for one hop, a packet for the whole journey.
- Remote destination means ARP for the gateway.
- Ethernet MTU 1,500, IPv4 MSS 1,460.
- Dropped "too big" messages make a black hole: small works, large hangs.
- URL: caches, route, ARP, DNS, TCP, TLS, HTTP, render.

Review these after 1, 3, 7, 21 and 60 days:

1. Which layer uses ports?
2. What destination MAC does an ARP request use?
3. Which header changes at every hop?
4. Why is the MSS 1,460 on ordinary Ethernet?
5. What does `ping -M do -s 1472` test?
6. Why can a small request succeed while a large response hangs?
7. What does MSS clamping do?
8. Why did ECMP break path MTU discovery at Cloudflare?

## Wrapping up and further reading

The layers are a tool for asking better questions. Know which header does what, follow one request from end to end, and check each layer with its own command. Run the lab once, because a black hole you have built yourself is easy to recognise later.

Further reading:

- [RFC 1122: requirements for internet hosts](https://www.rfc-editor.org/rfc/rfc1122), which describes the internet's layers
- [RFC 826: Address Resolution Protocol](https://www.rfc-editor.org/rfc/rfc826)
- [RFC 1191: path MTU discovery](https://www.rfc-editor.org/rfc/rfc1191)
- [RFC 4821: packetization layer path MTU discovery](https://www.rfc-editor.org/rfc/rfc4821)
- [Linux tcp manual page](https://man7.org/linux/man-pages/man7/tcp.7.html)
- [AWS: network MTU for EC2 instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/network_mtu.html)
- [Cloudflare: Path MTU discovery in practice](https://blog.cloudflare.com/path-mtu-discovery-in-practice/)
