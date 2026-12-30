---
title: "The Linux networking stack: routing, netfilter, conntrack and sockets"
date: 2026-12-29
tags: linux, networking, netfilter, nftables, conntrack, sockets, sysctl, interview
---

A service is running and healthy, yet a client gets "connection refused", or simply waits until it times out. The server's logs show nothing. Where did the request go?

The short answer is that a packet passes through several stages in the kernel before your program sees it: an interface, a routing decision, packet filtering, address translation and finally a socket queue. Any stage can drop, change or redirect it. If you know the order of the stages, you can check them one at a time instead of guessing.

## Why it matters

Every server, container and Kubernetes node relies on this path. Kubernetes Services, Docker port publishing, cloud firewalls on the host and most network outages come back to it. Interviews for infrastructure roles often include "a request fails, walk me through how you debug it".

This article builds on [namespaces](Namespaces-and-Cgroups-How-Containers-Work.md), which the lab uses to build a small network on one machine. TCP, DNS and load balancing get their own articles in the networking track.

## The pieces involved

```mermaid
flowchart TD
    N["Network card and driver"] --> PR["Prerouting hook: connection tracking, DNAT"]
    PR --> R{"Routing: is this address mine?"}
    R -->|Yes| IN["Input hook: filtering"]
    IN --> S["Socket queue"]
    S --> A["Your application"]
    R -->|No| FW["Forward hook: filtering"]
    FW --> PO["Postrouting hook: SNAT, masquerade"]
    A --> OUT["Output hook, after a routing lookup"]
    OUT --> PO
    PO --> N2["Out through an interface"]
```

This is simplified, but it is the map to keep in your head. A packet arriving for this machine goes up through the input side to a socket. A packet for somewhere else, on a router or a container host, crosses the forward path. Packets your programs send go through the output side.

A hook is a point where the kernel lets packet rules run. The framework that provides the hooks is called netfilter.

## Interfaces, routes and neighbors

An interface is a point where packets enter or leave: a physical card such as `eth0`, the loopback `lo`, or a virtual one such as a veth pair, a bridge or a tunnel.

```bash
ip -brief link        # interfaces and whether they are up
ip -brief addr        # their addresses
ip -s link show eth0  # packet, error and drop counters
```

### Routing

The routing table says where to send a packet for a given destination. The most specific matching prefix wins, and `default` matches anything else. The examples here come from the lab network: a client, a router and a server.

```mermaid
flowchart LR
    C["client 10.1.0.2"] --- R1["router 10.1.0.1 and 10.2.0.1"]
    R1 --- S["server 10.2.0.2"]
```

```console
$ ip route                       # on the client
default via 10.1.0.1 dev c0
10.1.0.0/24 dev c0 proto kernel scope link src 10.1.0.2
$ ip route get 10.2.0.2
10.2.0.2 via 10.1.0.1 dev c0 src 10.1.0.2 uid 0
```

`ip route get` is the most useful of these. It asks the kernel which route, interface and source address it would use.

A machine only passes packets on for others if `net.ipv4.ip_forward` is 1.

### Both directions need a route

In the lab, after forwarding was enabled, the ping still failed. A packet capture on the server showed the request arriving:

```console
10:26:37.910949 IP 10.1.0.2 > 10.2.0.2: ICMP echo request, id 2390, seq 1, length 64
```

No reply followed, because the server had no route back to `10.1.0.0/24`. Seeing the request arrive does not mean the path works. Always ask how the reply gets home.

### Neighbors

To send a frame on the local network, the kernel needs the hardware (MAC) address of the next hop. It learns this with ARP for IPv4 and neighbor discovery for IPv6, and caches it.

```console
$ ip neigh
10.1.0.1 dev c0 lladdr ee:8b:29:15:9c:97 REACHABLE
```

`FAILED` or `INCOMPLETE` means the next hop is not answering. The cache has a size limit, which matters on large flat networks, as the incident below shows.

### MTU

The maximum transmission unit (MTU) is the largest packet a link carries. If a packet is too big and may not be fragmented, the router says so:

```console
$ ping -M do -s 1450 10.2.0.2
From 10.1.0.1 icmp_seq=1 Frag needed and DF set (mtu = 1400)
$ ip route get 10.2.0.2
    cache expires 599sec mtu 1400
```

The sender remembers the smaller value. This is path MTU discovery. If a firewall blocks those ICMP messages, small requests work while large transfers hang. Tunnels and overlays make the usable MTU smaller, so this is common.

## Netfilter, nftables and iptables

Netfilter is inside the kernel. `nftables` (the `nft` command) and the older `iptables` are tools that put rules on its hooks. On many current distributions the `iptables` command is a compatibility layer over nftables.

Rules are grouped into tables and chains. A base chain is attached to a hook with a type and priority, and rules are checked in order until one gives a verdict such as `accept`, `drop` or `reject`.

```bash
nft add table ip filter
nft 'add chain ip filter forward { type filter hook forward priority filter; policy accept; }'
nft 'add rule ip filter forward tcp dport 8000 counter drop'
nft list ruleset
```

The `counter` shows whether traffic is matching, which is far better than guessing:

```console
tcp dport 8000 counter packets 3 bytes 180 drop
```

A host firewall protecting its own services uses the `input` hook. A router or container host filtering traffic that passes through uses `forward`. Putting a rule on the wrong hook is a classic mistake.

### What the client sees

The same broken service produces different errors, and they narrow the search. These are lab results with `curl`:

| Situation | Client result |
|---|---|
| Firewall rule with `drop` | Waits, then exit 28, timed out |
| Rule with `reject with tcp reset` | Fails at once, exit 7 |
| Nothing listening on the port | Fails at once, exit 7 |
| Server listening only on `127.0.0.1` | Fails at once, exit 7 |

A timeout suggests that packets are disappearing: a drop rule, a missing route or a dead host. An immediate failure means something answered with a refusal.

## Connection tracking and NAT

Connection tracking, or conntrack, remembers flows passing through the machine. This lets a firewall allow replies to connections you started, and lets address translation work in both directions.

Network address translation (NAT) rewrites addresses or ports:

- SNAT and masquerade change the source, typically for traffic leaving a private network.
- DNAT changes the destination, as in port publishing and Kubernetes Services.

In the lab, masquerading on the router fixed the missing return route, because the server now saw the router as the sender:

```bash
nft add table ip nat
nft 'add chain ip nat postrouting { type nat hook postrouting priority srcnat; }'
nft 'add rule ip nat postrouting oifname "r1" masquerade'
```

```console
$ conntrack -L
icmp 1 29 src=10.1.0.2 dst=10.2.0.2 type=8 code=0 id=2397 src=10.2.0.2 dst=10.2.0.1 type=0 code=0 id=2397
```

Each entry holds two directions. The first is the original packet, client to server. The second is the expected reply, from the server to the router's address `10.2.0.1`. The router uses it to translate the reply back.

A port forward looks like this:

```bash
nft 'add chain ip nat prerouting { type nat hook prerouting priority dstnat; }'
nft 'add rule ip nat prerouting iifname "r0" tcp dport 8080 dnat to 10.2.0.2:8000'
```

```console
tcp 6 119 TIME_WAIT src=10.1.0.2 dst=10.1.0.1 dport=8080 src=10.2.0.2 dst=10.2.0.1 sport=8000 [ASSURED]
```

Some fields are removed for space. The client spoke to port 8080 on the router, and the reply is expected from port 8000 on the server.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Router with NAT
    participant S as Server
    C->>R: to 10.1.0.1 port 8080
    Note over R: DNAT and masquerade, entry stored
    R->>S: from 10.2.0.1 to 10.2.0.2 port 8000
    S-->>R: reply to 10.2.0.1
    Note over R: reverse the translation
    R-->>C: reply from 10.1.0.1 port 8080
```

NAT rules in a chain of type `nat` are consulted for the first packet of a connection. Later packets follow the stored entry, so changing a rule does not move existing connections.

### The table can fill

The conntrack table has a maximum, `net.netfilter.nf_conntrack_max`. When it is full, new connections are dropped and the kernel logs `nf_conntrack: table full, dropping packet`. Compare `nf_conntrack_count` with the maximum, and check `conntrack -S` for failed insertions.

## Sockets and queues

A socket is the endpoint a program uses. A server calls `socket`, `bind` (choose address and port), `listen` and then `accept` for each connection. A connection is identified by protocol, source address and port, and destination address and port.

```console
$ ss -lntp
State  Recv-Q Send-Q Local Address:Port Peer Address:Port Process
LISTEN 0      5            0.0.0.0:8000      0.0.0.0:*    users:(("python3",pid=2401,fd=3))
```

`0.0.0.0` means all IPv4 addresses. A socket bound to `127.0.0.1` cannot be reached from another machine or container.

For a listening socket, `Recv-Q` is the number of completed connections waiting for `accept`, and `Send-Q` is the limit, called the backlog. The effective limit is the smaller of the backlog the program asks for and `net.core.somaxconn`.

In a test, a server listened with a backlog of 1 and never called `accept`, while five clients connected:

```console
State  Recv-Q Send-Q Local Address:Port Peer Address:Port
LISTEN 4      1            0.0.0.0:8002      0.0.0.0:*
$ nstat -az TcpExtListenOverflows TcpExtListenDrops
TcpExtListenOverflows           3                  0.0
TcpExtListenDrops               3                  0.0
```

The queue went past its limit and further connection attempts were dropped. Treat the limit as approximate under a burst. From the client side this looks like slow or timed out connections, although the server process is up. It usually means the application is not accepting fast enough.

### TIME_WAIT and ports

The side that closes a connection first usually keeps it in `TIME_WAIT` for about a minute, so that late packets cannot be mistaken for a new connection. That is normal. A client opening very many short connections to the same destination can run short of local ports, set by `net.ipv4.ip_local_port_range`. The fix is to reuse connections.

```bash
ss -s                              # summary of socket states
ss -tan state time-wait | wc -l
```

## Sysctls

A sysctl is a kernel setting you can read or change at run time.

```bash
sysctl net.core.somaxconn
sudo sysctl -w net.core.somaxconn=8192                       # until reboot
echo "net.core.somaxconn = 8192" | sudo tee /etc/sysctl.d/90-app.conf
sudo sysctl --system                                         # reload from files
```

| Setting | Controls | Change it when |
|---|---|---|
| `net.ipv4.ip_forward` | Passing packets for others | The host is a router or container host |
| `net.core.somaxconn` | Upper limit for listen backlogs | Accept queues overflow and the application asks for more |
| `net.ipv4.tcp_max_syn_backlog` | Half-open connections | Many new connections arrive at once |
| `net.ipv4.ip_local_port_range` | Ports for outgoing connections | Ports run out |
| `net.netfilter.nf_conntrack_max` | Size of the conntrack table | The table is near full |
| `net.ipv4.neigh.default.gc_thresh3` | Hard limit of the neighbor cache | Very many hosts on one network |

Change a sysctl only when a counter or log shows that limit being hit. Copying a "tuning" list from the internet can create problems you cannot explain later. Some settings are separate in each network namespace and others apply to the whole machine, so check inside and outside the container.

## Common mistakes

### Trusting ping

A successful `ping` shows that ICMP gets there and back. It says nothing about your TCP port. Test the port itself:

```bash
curl -v --connect-timeout 3 http://10.2.0.2:8000/
```

### Listening on localhost inside a container

Wrong:

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

Right, when others must reach it:

```bash
python3 -m http.server 8000 --bind 0.0.0.0
```

Then control who can reach it with firewall or network rules.

### Flushing the firewall to "see if that fixes it"

Wrong: `nft flush ruleset` on a live host removes its protection, and on a container host also removes the rules that make networking work. Right: read the counters, or add a narrow temporary rule and remove it.

### Locking yourself out

Setting a `drop` policy on `input` over SSH before allowing SSH and established connections cuts your own session. Have console access, or schedule an automatic rollback before applying.

### Capturing without a filter

`tcpdump` on a busy interface is expensive and may record sensitive data. Filter by host and port, limit the packet count, and treat capture files as confidential.

```bash
tcpdump -ni eth0 -c 100 host 10.2.0.2 and port 8000
```

## Hands-on lab

Goal: build a client, a router and a server on one machine, then break and fix the path between them.

Creating network namespaces needs privilege. This lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM.

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y iproute2 iputils-ping nftables conntrack tcpdump curl python3
```

### Part 1: build the network

```bash
for n in client router server; do ip netns add $n; ip -n $n link set lo up; done
ip link add c0 netns client type veth peer name r0 netns router
ip link add r1 netns router type veth peer name s0 netns server
ip -n client addr add 10.1.0.2/24 dev c0
ip -n router addr add 10.1.0.1/24 dev r0
ip -n router addr add 10.2.0.1/24 dev r1
ip -n server addr add 10.2.0.2/24 dev s0
ip -n client link set c0 up
ip -n router link set r0 up
ip -n router link set r1 up
ip -n server link set s0 up
ip -n client route add default via 10.1.0.1
ip netns exec router sysctl -w net.ipv4.ip_forward=0
```

### Part 2: routing

```bash
ip netns exec client ping -c 1 -W 1 10.2.0.2
ip netns exec router sysctl -w net.ipv4.ip_forward=1
ip netns exec server timeout 3 tcpdump -ni s0 -c 1 icmp &
sleep 1
ip netns exec client ping -c 1 -W 1 10.2.0.2
wait
```

Expected: both pings fail, but the capture shows the second request arriving. The server has no route back.

### Part 3: masquerade

```bash
ip netns exec router nft add table ip nat
ip netns exec router nft 'add chain ip nat postrouting { type nat hook postrouting priority srcnat; }'
ip netns exec router nft 'add rule ip nat postrouting oifname "r1" masquerade'
ip netns exec client ping -c 2 10.2.0.2
ip netns exec router conntrack -L
```

Expected: replies, and a conntrack entry whose reply direction points at `10.2.0.1`.

### Part 4: a service and a firewall

```bash
ip netns exec server python3 -m http.server 8000 >/dev/null 2>&1 &
sleep 1
ip netns exec client curl -s -o /dev/null -w '%{http_code}\n' http://10.2.0.2:8000/
ip netns exec router nft add table ip filter
ip netns exec router nft 'add chain ip filter forward { type filter hook forward priority filter; policy accept; }'
ip netns exec router nft 'add rule ip filter forward tcp dport 8000 counter drop'
ip netns exec client curl -sS -o /dev/null -m 3 http://10.2.0.2:8000/; echo "exit=$?"
ip netns exec router nft list chain ip filter forward
ip netns exec router nft flush chain ip filter forward
```

Expected: `200`, then `exit=28` with a non-zero counter.

### Break it

Run these, then find the cause from the client's side without reading the commands again:

```bash
ip -n server link set s0 mtu 1400
ip -n router link set r1 mtu 1400
ip netns exec server python3 -m http.server 8001 --bind 127.0.0.1 >/dev/null 2>&1 &
sleep 1
ip netns exec client curl -sS -m 3 http://10.2.0.2:8001/
ip netns exec client ping -c 1 -W 1 -M do -s 1450 10.2.0.2
```

There are two separate problems. For each, name the command that proves the cause and give the fix.

### Cleanup

```bash
exit
```

The container, its namespaces and its rules are removed.

## A real incident: Tinder's neighbor table and conntrack

This comes from Tinder's published account of moving to Kubernetes.

### The neighbor table fills

Symptom: in the early hours of 8 January 2019 the platform suffered a persistent outage. Node to pod communication and DNS lookups failed.

Trigger: in response to an unrelated increase in latency, pod and node counts were scaled up. The cluster had 605 nodes at the time.

Root cause: the ARP cache was exhausted on all nodes. Their network layer added neighbor entries for other nodes, and at that size the total passed the default hard limit, `gc_thresh3`. The kernel then dropped packets. The account notes that the log message for this is "neighbor table overflow".

Fix: raise `gc_thresh1`, `gc_thresh2` and `gc_thresh3`, and restart the network component (Flannel) so that missing networks were registered again.

### Intermittent DNS timeouts

The same account describes DNS lookup timeouts while the cluster's DNS answered 250,000 requests per second. The team linked them to a race in netfilter when NAT inserts conntrack entries, and saw the `insert_failed` counter rising. Their workaround was to run DNS on every node, so that DNS traffic needed no NAT. They state that the race still affected other traffic.

```mermaid
flowchart LR
    P["Pod DNS query"] --> N{"Needs NAT?"}
    N -->|"Yes: remote DNS pod"| R["Conntrack insert can race and drop"]
    N -->|"No: DNS on the same node"| L["Answered locally"]
```

Lessons:

- Limits that are fine on ten nodes can fail at six hundred. Test at the size you plan to reach.
- Scaling out during an incident can make a different limit fail.
- Watch drop counters, not only whether services respond.

Source: [Tinder Engineering: Tinder's move to Kubernetes](https://medium.com/tinder/tinders-move-to-kubernetes-cda2a6372f44).

## Troubleshooting

Work from the program outwards:

```mermaid
flowchart TD
    A["Is the program listening, on the right address? ss -lntp"] --> B["Which route will be used? ip route get"]
    B --> C["Is the next hop reachable? ip neigh"]
    C --> D["Is a rule matching? nft list ruleset"]
    D --> E["Do packets arrive, and do replies leave? tcpdump"]
    E --> F["Are counters rising? nstat, conntrack -S, ip -s link"]
```

The diagram reads top to bottom: listener, route, neighbor, rules, packets and then counters.

| Symptom | Likely cause | What to check |
|---|---|---|
| Connection refused | Nothing listening, loopback only, or a reject rule | `ss -lntp`, rule counters |
| Connection times out | Drop rule, missing route, dead host or cloud firewall | `tcpdump` on both ends, `ip route get` |
| Request arrives, no reply leaves | Server not accepting or no route back | `ss -lnt`, `ip route get <client>` |
| Small requests work, large ones hang | MTU and blocked ICMP | `ping -M do -s <size>` |
| New connections fail under load | Accept queue, conntrack table or ports | `nstat`, kernel log, `ss -s` |
| Intermittent failures on large clusters | Neighbor table or conntrack insert failures | Kernel log, `conntrack -S` |
| Works on the host, not from containers | Forwarding, NAT or forward rules | `ip_forward`, `nft list ruleset` |
| Works by IP, not by name | Name resolution | `getent hosts`, resolver configuration |

## At scale

### Kubernetes

Traffic to a Service address is translated to a pod address on each node. `kube-proxy` can program this with iptables or nftables, and some network plugins replace it with eBPF programs. Long lists of iptables rules are checked in order and become slow to update in large clusters, which is one reason for the alternatives.

### Performance

Incoming packets are processed in softirq context, on particular CPUs. A single busy CPU can limit throughput while the others are idle. Look at `mpstat -P ALL 1` and `/proc/softirqs`. Multiple receive queues and features such as receive side scaling spread the work.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| NAT | Private addressing, simple publishing | State that can fill or race, hidden client addresses |
| Routed pod or host addresses | No translation, easier debugging | The network must carry the routes |
| Overlay network | Works over any underlying network | Smaller MTU, extra processing, one more layer to debug |
| eBPF data path | Faster lookups, rich visibility | Needs newer kernels and different tools |
| Bigger queues and tables | Fewer drops in bursts | Memory, and longer waits that hide overload |

### What a staff engineer watches

- Drop and overflow counters, conntrack and neighbor table usage against their limits.
- TCP retransmission rate and connection errors, per node.
- DNS latency and failures, which show network trouble early.
- Limits that grow with cluster size, reviewed before each large expansion.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between "connection refused" and "connection timed out"?
   - Follow-up: which does a `drop` rule produce?
2. How does a host decide where to send a packet?
   - Follow-up: what does it need for the next hop on a local network?

### Intermediate

3. Walk through what happens to an incoming packet until the application reads it.
   - Follow-up: where can it be dropped?
4. What is connection tracking, and why does NAT need it?
   - Follow-up: you change a DNAT rule, but old connections still go to the old server. Why?
5. What is the listen backlog?
   - Follow-up: how would you know it is overflowing?

### Senior and staff

6. Small requests succeed but large responses hang. Explain.
   - Follow-up: why might this appear only after adding a VPN or overlay?
7. A node logs that the conntrack table is full. What do you do now, and later?
   - Follow-up: is raising the limit enough?
8. How does a Kubernetes Service address reach a pod?
   - Follow-up: what changes in a cluster with thousands of Services?

### Live troubleshooting

9. After doubling a cluster, random requests between services fail for a second or two. Talk through your investigation.

## Answer outlines

### 1. Refused and timed out

Refused means an answer came back, a reset or a rejection. Timed out means nothing usable came back. A `drop` rule gives a timeout.

### 2. Choosing a route

Longest matching prefix in the routing table, with policy rules if configured. Then it resolves the next hop's hardware address with ARP or neighbor discovery.

### 3. Incoming packet

Card and driver, interrupt and softirq processing, prerouting with conntrack and DNAT, routing decision, input filtering, TCP processing, socket queue, `accept` and `read`. Drops can happen at the card's ring buffer, filters, conntrack, a full queue or for lack of a route or neighbor.

### 4. Conntrack and NAT

It stores each flow and its expected reply, so later packets are translated consistently and replies are reversed. Existing entries keep the old translation until they end or are deleted.

### 5. Backlog

The queue of established connections waiting to be accepted, capped by the program's request and `somaxconn`. Watch `Recv-Q` on the listener and the listen overflow counters. Fix slow accepting first, then size the queue.

### 6. Large responses hang

Full-size packets exceed the path MTU and the ICMP message that should report it is blocked. Tunnels add headers and reduce the usable size. Confirm with sized pings, then fix the MTU, allow the ICMP messages or clamp the TCP segment size.

### 7. Conntrack full

Now: confirm with the log and counts, raise the limit if memory allows, and reduce the source of new connections. Later: find why there are so many flows, reuse connections, review timeouts, exempt traffic that does not need tracking and alert at a percentage of the limit.

### 8. Service to pod

The Service address is virtual. Rules or eBPF programs on the node choose a ready backend and rewrite the destination, and conntrack keeps the connection on it. With many Services, rule update time and lookup cost matter, so consider other modes and measure.

### 9. After doubling the cluster

Note that the change is size. Check kernel logs for neighbor and conntrack messages, `conntrack -S` for insert failures, DNS latency, retransmissions and node resource limits. Compare affected and unaffected nodes. Mitigate by raising the proven limit or scaling back, then add the limit to capacity planning.

## Quick recall

- Path in: interface, prerouting, routing, input, socket.
- Path through: prerouting, routing, forward, postrouting.
- `ip route get` shows the real decision.
- Both directions need a route.
- Refused means something answered. Timeout means silence.
- Conntrack remembers flows so NAT can reverse itself.
- `Recv-Q` on a listener is the accept queue.
- Tables and queues have limits, and counters show when they are hit.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the five netfilter hooks.
2. Which hook filters traffic passing through a router?
3. What is the difference between SNAT and DNAT?
4. What does `127.0.0.1` as a listen address imply?
5. Which command shows whether a rule is matching?
6. What log message points to a full conntrack table?
7. What is `gc_thresh3`?
8. Why can large transfers fail while ping works?

## Wrapping up and further reading

Network problems feel mysterious when you treat the kernel as a black box. They become ordinary when you follow the packet: is anything listening, is there a route both ways, what do the rules say, what arrives and what is being counted as dropped. Saying those checks in order is also a strong way to answer a troubleshooting question.

Further reading:

- [ip-route(8) manual page](https://man7.org/linux/man-pages/man8/ip-route.8.html)
- [nft manual page, netfilter project](https://www.netfilter.org/projects/nftables/manpage.html)
- [listen(2) manual page](https://man7.org/linux/man-pages/man2/listen.2.html)
- [arp(7) manual page](https://man7.org/linux/man-pages/man7/arp.7.html)
- [Linux kernel documentation: IP sysctl](https://docs.kernel.org/networking/ip-sysctl.html)
- [Kubernetes: virtual IPs and service proxies](https://kubernetes.io/docs/reference/networking/virtual-ips/)
- [Tinder Engineering: Tinder's move to Kubernetes](https://medium.com/tinder/tinders-move-to-kubernetes-cda2a6372f44)
