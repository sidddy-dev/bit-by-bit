---
title: "Network debugging: finding where packets stop"
date: 2026-12-29
tags: networking, debugging, tcpdump, mtr, ss, curl, interview
---

A user says the site is slow. It works for you. The network team says their graphs are green, and the application team says their logs are clean. Someone has to find out where the time, or the packet, actually goes.

The short answer is to narrow the search one step at a time. Use `curl` to see which stage fails, `ping` and `mtr` to check the path, `ss` to see what the hosts think of their connections and `tcpdump` to see what really crossed the wire.

## Why it matters

"A service cannot reach another service" is one of the most common live troubleshooting rounds for SRE and production engineering roles. Interviewers listen for an order of checks and for correct reading of output, more than for a long list of commands.

This article is about method and reading evidence. For the concepts underneath, see [what happens when you type a URL](OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md), [TCP internals](TCP-Internals-Handshake-States-and-Congestion-Control.md), [DNS debugging](DNS-Resolution-Records-Caching-and-Debugging.md) and [the Linux networking stack](../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md).

## A method before any tool

1. State the symptom exactly: who, to where, since when, how often and what error.
2. Find the scope: one client or all, one server or all, one region or all.
3. Find a working case and compare it with the broken one.
4. Find the failing stage.
5. Form one theory, test it and change one thing at a time.

```mermaid
flowchart TD
    A["Run curl with timings"] --> B{"Where does it fail or slow?"}
    B -->|"Name lookup"| C["dig"]
    B -->|"Refused"| D["ss on the server: is it listening?"]
    B -->|"Connect times out or is slow"| E["mtr, then tcpdump at both ends"]
    B -->|"TLS"| F["openssl s_client"]
    B -->|"First byte is late"| G["Server and its dependencies"]
    B -->|"Transfer is slow"| H["ss -ti: loss and window"]
```

Keep the two directions in mind throughout. A request can arrive perfectly while the reply is lost, and the two may take different routes.

## ping

`ping` sends ICMP echo requests and times the replies.

```text
64 bytes from 10.0.2.2: icmp_seq=1 ttl=63 time=0.150 ms
3 packets transmitted, 3 received, 0% packet loss, time 2066ms
rtt min/avg/max/mdev = 0.117/0.181/0.277/0.068 ms
```

| Field | Meaning |
|---|---|
| icmp_seq | Gaps show missing replies |
| ttl | Hops left; here it started at 64 and crossed one router |
| time | Round trip for this probe |
| max | Worst case, often more useful than the average |
| mdev | How much the times vary |

Useful options: `-c 100` for a fixed count, `-i 0.2` for the interval, `-D` to print timestamps and `-M do -s 1472` to test whether full size packets fit, as explained in [the MTU lab](OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md).

A reply proves that ICMP works in both directions. No reply proves very little, because many hosts and firewalls drop ICMP while serving traffic normally.

## traceroute and mtr

Every IP packet has a time to live (TTL) that each router lowers by one. The router that lowers it to zero drops the packet and usually sends back an ICMP "time exceeded". `traceroute` sends probes with TTL 1, then 2, then 3, so each router on the way reveals itself.

`mtr` repeats this continuously and keeps statistics for every hop.

```bash
mtr -n --report -c 100 example.com
mtr -n --report -c 100 -T -P 443 example.com
```

The second form probes with TCP to port 443, which behaves more like your real traffic than ICMP does. `-n` skips name lookups.

### The loss that is not there

This is from the lab below. Nothing was wrong with the network:

```text
HOST: eafd16ae634f                Loss%   Snt   Last   Avg  Best  Wrst StDev
  1.|-- 10.0.1.1                  60.0%    30    0.1   0.1   0.1   0.2   0.0
  2.|-- 10.0.2.2                   0.0%    30    0.1   0.1   0.1   0.2   0.0
```

The router appears to lose 60% of packets, yet everything beyond it arrives. It forwards traffic normally, but limits how many ICMP error messages it generates, and five probes a second was over that limit.

The rule: **loss at a middle hop matters only if it continues to the destination.** The same applies to a single slow hop in the middle.

### What else can mislead

- A hop shown as `???` did not answer. If later hops answer, it forwards fine.
- The report shows the outward path only. Run `mtr` from the other end too.
- With several equal paths, different probes can take different ones, which mixes their results.
- Tunnels and MPLS can hide routers or make them look oddly slow.

## ss

`ss` asks the kernel about sockets. It replaces `netstat`.

```bash
ss -lntp
ss -tn state established
ss -tn state syn-sent
ss -ti dst 10.0.2.2
ss -s
```

The flags mean: `-l` listening, `-n` numbers, `-t` TCP, `-u` UDP, `-p` process and `-i` internal TCP details.

### Recv-Q and Send-Q

The same two columns mean different things depending on the state.

| Socket state | Recv-Q | Send-Q |
|---|---|---|
| Listening | Connections waiting to be accepted | The limit of that queue |
| Established | Bytes the application has not read | Bytes the peer has not acknowledged |

A large Recv-Q on an established socket points at a slow application. A large Send-Q points at the network or a slow receiver. A listening socket whose Recv-Q exceeds its Send-Q has a full accept queue:

```text
State  Recv-Q Send-Q Local Address:Port
LISTEN 2      1            0.0.0.0:8000
```

Linux allows one more than the limit, so 2 against a limit of 1 is full.

### Inside one connection

`ss -ti` on a server sending a large reply, over a path with 100 ms of added delay (shortened):

```text
Recv-Q Send-Q
0      107152
  cubic rtt:101.661/1.326 mss:1448 cwnd:40 unacked:40 notsent:49232
```

- `rtt` is the smoothed round trip time and its variation, in milliseconds.
- `cwnd` is the congestion window in segments.
- `unacked` is the number of segments in flight. Here it equals `cwnd`, so the sender is waiting for acknowledgements.
- `notsent` is data queued but not yet sent. In flight (40 × 1448) plus 49,232 gives the Send-Q of 107,152.
- `retrans`, when present, shows retransmissions.

## tcpdump

`tcpdump` shows packets as they pass an interface.

```bash
tcpdump -ni eth0 'host 10.0.2.2 and port 443'
tcpdump -ni eth0 'tcp[tcpflags] & (tcp-syn|tcp-rst) != 0'
tcpdump -ni any icmp
tcpdump -ni eth0 -s 128 -C 100 -W 5 -w /var/tmp/cap.pcap 'port 443'
```

The last one writes to at most five files of about 100 MB, keeping only the first 128 bytes of each packet. `-n` avoids name lookups, which are slow and add DNS traffic of their own.

### Reading the flags

| Printed | Meaning |
|---|---|
| `[S]` | SYN, opening a connection |
| `[S.]` | SYN and ACK |
| `[.]` | ACK only |
| `[P.]` | Data to be delivered promptly, with ACK |
| `[F.]` | FIN, closing one direction |
| `[R]` or `[R.]` | Reset, refusing or aborting |

### Three patterns to recognize

Refused. A SYN is answered at once by a reset:

```text
10.0.1.2.51298 > 10.0.2.2.81: Flags [S], seq 737193648
10.0.2.2.81 > 10.0.1.2.51298: Flags [R.], seq 0, ack 737193649
```

Silently dropped. The same SYN, with the same sequence number, again and again:

```text
15:12:34.938944 10.0.1.2.60760 > 10.0.2.2.80: Flags [S], seq 4042563291
15:12:35.955863 10.0.1.2.60760 > 10.0.2.2.80: Flags [S], seq 4042563291
15:12:36.978566 10.0.1.2.60760 > 10.0.2.2.80: Flags [S], seq 4042563291
```

Recent kernels send the first few retries about a second apart, while older ones double the gap each time. Delays of about 1, 3 or 7 seconds in request timings are a classic sign of lost SYNs.

Healthy. `[S]`, `[S.]`, `[.]`, then data with `[P.]` and acknowledgements.

### Where tcpdump looks

On the way in, it sees packets **before** the host firewall. On the way out, it sees them **after** it. So a server capture can show an arriving SYN that the firewall then drops, and an outgoing packet that the firewall blocks never appears.

A capture can also show packets larger than the MTU because of network card offloads.

## Wireshark and tshark

Wireshark is the graphical analyzer, and `tshark` is its command line version. A common workflow is to capture with `tcpdump` on the server and open the file on your laptop.

There are two filter languages. **Capture filters**, such as `port 443`, decide what is recorded. **Display filters** decide what is shown:

```text
tcp.analysis.retransmission
tcp.analysis.duplicate_ack
tcp.analysis.zero_window
tcp.flags.reset == 1
dns.flags.rcode != 0
tls.handshake.type == 1
```

```bash
tshark -r cap.pcap -Y tcp.analysis.retransmission
```

"Follow TCP Stream" shows one conversation, and the I/O and TCP stream graphs show stalls at a glance. To decrypt your own TLS traffic, have the client write its session keys to the file named by `SSLKEYLOGFILE`, if it supports that.

The `tcp.analysis` labels are Wireshark's deductions from what was captured. Packets missed by the capture can look like network loss.

A capture can contain passwords, tokens and personal data. Get permission, filter narrowly, keep it short, restrict access and delete it afterwards.

## curl timing

`curl` can report when each stage finished, counted in seconds from the start.

```bash
curl -s -o /dev/null -w 'dns %{time_namelookup}\nconnect %{time_connect}\ntls %{time_appconnect}\nfirst byte %{time_starttransfer}\ntotal %{time_total}\ncode %{http_code} ip %{remote_ip}\n' https://example.com
```

Subtract neighbouring values to get each stage.

| Stage | Calculation | If it is large |
|---|---|---|
| DNS | namelookup | Resolver or cache misses |
| TCP | connect minus namelookup | Distance or lost SYNs |
| TLS | appconnect minus connect | Extra round trips or a slow peer |
| Waiting | starttransfer minus appconnect | Server time plus a round trip |
| Transfer | total minus starttransfer | Size, loss, window or a slow sender |

For plain HTTP, appconnect is zero. From the lab:

| Case | connect | first byte |
|---|---|---|
| Healthy | 0.000 | 0.003 |
| Server sleeps 500 ms | 0.000 | 0.502 |
| 100 ms added to the path | 0.100 | 0.202 |

A slow server leaves the connect time untouched. A slow path raises both.

Two more options help: `--resolve name:443:address` tests one particular server while keeping the right hostname, and `-v` shows the address, the TLS details and the headers.

## Analysing packet loss

Loss can happen in many places, and most of them keep a counter. Read a counter twice and see whether it is rising.

| Where | How to check |
|---|---|
| Interface and driver | `ip -s link`, `ethtool -S eth0` |
| Outgoing queue | `tc -s qdisc show dev eth0` |
| Firewall | `iptables -L -v -n`, or counters in `nft list ruleset` |
| Connection tracking table | `dmesg` for "table full" |
| Accept queue | `nstat -az TcpExtListenOverflows TcpExtListenDrops` |
| UDP receive buffer | `nstat -az UdpRcvbufErrors` |
| TCP retransmissions | `nstat -az TcpRetransSegs TcpOutSegs`, `ss -ti` |
| Between hosts | Capture at both ends and compare |

The last row is the decisive test. If a packet appears in the sender's capture and not in the receiver's, it was lost between the two capture points. If it appears in both and no reply follows, look at the receiver.

A retransmission means the sender did not get an acknowledgement in time, or saw signs of a gap. The data, or the acknowledgement, may have been lost or only delayed or reordered.

A little loss matters more on long paths. A rough model for classic loss based congestion control is:

```text
throughput ≈ 1.2 × MSS / (RTT × √loss)
```

With a 1448 byte MSS, 100 ms and 1% loss, that is about 1.4 Mbit/s for one connection, however fast the link is. Algorithms such as BBR react differently.

## Common mistakes

### Calling middle hop loss a fault

Wrong: "Hop 4 loses 60%, call the provider." Right: check whether the destination shows loss.

### Stopping at ping

Wrong: "Ping works, so the port is reachable." Test the actual protocol and port.

### Capturing at one end only

One capture cannot say whether a missing reply was never sent or was lost on the way.

### Forgetting the return path

A missing route or a firewall on the way back looks like a dead server from the client.

### Capturing everything in production

It fills disks, costs CPU and collects private data. Filter, limit and rotate.

### Trusting averages

An average of 11 ms can hide a probe that took nearly two seconds, as the incident below shows.

## Hands-on lab

Goal: inject seven faults and learn what each looks like.

You need Docker. Start a throwaway privileged container, which the lab needs to create network namespaces. Do not run it on a shared or production host.

```text
docker run --rm -it --privileged ubuntu:24.04 bash
```

```mermaid
flowchart LR
    C["client 10.0.1.2"] --- R["router"] --- S["server 10.0.2.2"]
```

### Step 1: build the network

```bash
export DEBIAN_FRONTEND=noninteractive
apt-get update >/dev/null 2>&1 </dev/null
apt-get install -y iproute2 iputils-ping mtr-tiny tcpdump tshark curl python3 iptables ethtool >/dev/null 2>&1 </dev/null

for n in client router server; do ip netns add $n; ip -n $n link set lo up; done
ip link add c0 netns client type veth peer name r0 netns router
ip link add s0 netns server type veth peer name r1 netns router
ip -n client addr add 10.0.1.2/24 dev c0
ip -n router addr add 10.0.1.1/24 dev r0
ip -n router addr add 10.0.2.1/24 dev r1
ip -n server addr add 10.0.2.2/24 dev s0
ip -n client link set c0 up; ip -n router link set r0 up
ip -n router link set r1 up; ip -n server link set s0 up
ip -n client route add default via 10.0.1.1
ip -n server route add default via 10.0.2.1
ip netns exec router sysctl -qw net.ipv4.ip_forward=1
for x in client:c0 router:r0 router:r1 server:s0; do
  ip netns exec ${x%:*} ethtool -K ${x#*:} tso off gso off gro off
done

c() { ip netns exec client "$@"; }
r() { ip netns exec router "$@"; }
s() { ip netns exec server "$@"; }
t() { c curl -s -o /dev/null --connect-timeout 5 -w 'connect %{time_connect}  first byte %{time_starttransfer}  total %{time_total}  code %{http_code}\n' "$@"; }
```

Offloads are turned off so that captures show packets of realistic size.

```bash
cat > /tmp/web.py <<'EOF'
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            time.sleep(0.5)
        body = b"x" * (5_000_000 if self.path == "/big" else 100)
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

ThreadingHTTPServer(("0.0.0.0", 80), Handler).serve_forever()
EOF
ip netns exec server python3 /tmp/web.py &
sleep 1
```

### Step 2: the healthy baseline

```bash
c ping -c 3 10.0.2.2
c mtr -n --report -c 10 10.0.2.2
t http://10.0.2.2/
t http://10.0.2.2/slow
```

Expected: no loss, two hops and a first byte about 0.5 seconds later for `/slow`.

### Step 3: a slow path

```bash
r tc qdisc add dev r1 root netem delay 100ms
t http://10.0.2.2/
c curl -s -o /dev/null http://10.0.2.2/big &
BIG=$!
sleep 0.5
s ss -tin state established
wait $BIG
r tc qdisc del dev r1 root
```

Expected: connect about 0.1 and first byte about 0.2. Find `rtt`, `cwnd` and Send-Q.

### Step 4: nothing listening

```bash
ip netns exec client tcpdump -n -i c0 -c 2 'tcp port 81' &
TD=$!
sleep 2
t http://10.0.2.2:81/; echo "curl exit $?"
wait $TD
```

Expected: exit code 7, a SYN and an immediate reset.

### Step 5: a silent drop

```bash
s iptables -A INPUT -p tcp --dport 80 -j DROP
ip netns exec server timeout 8 tcpdump -n -i s0 'tcp port 80' &
TD=$!
sleep 1
t http://10.0.2.2/ &
CURL=$!
sleep 2
c ss -tn state syn-sent
wait $CURL; echo "curl exit $?"
wait $TD
s iptables -L INPUT -v -n
s iptables -D INPUT -p tcp --dport 80 -j DROP
```

Expected: exit code 28 and repeated SYNs. The server capture shows them arriving, and the firewall counter shows where they went.

### Step 6: fake loss, then real loss

```bash
c mtr -n --report -c 30 -i 0.2 10.0.2.2

r tc qdisc add dev r0 root netem loss 5%
c mtr -n --report -c 200 -i 0.2 10.0.2.2
s nstat -n >/dev/null
ip netns exec server tcpdump -n -i s0 -s 96 -w /tmp/loss.pcap 'tcp port 80' 2>/dev/null &
TD=$!
sleep 1
t http://10.0.2.2/big
sleep 1; kill -INT $TD; wait $TD
s nstat TcpRetransSegs TcpOutSegs
r tc -s qdisc show dev r0
tshark -r /tmp/loss.pcap -Y tcp.analysis.retransmission 2>/dev/null | wc -l
r tc qdisc del dev r0 root
```

One run gave these results. Yours will differ, because the loss is random.

| Measure | Result |
|---|---|
| Hop 1 loss with no fault | 60% |
| Hop 1 loss with 5% fault added | 77.5% |
| Destination loss with fault | 5.5% |
| Segments retransmitted | 185 of 3458 |
| Packets dropped by the queue | 197 |
| Retransmissions labelled by tshark | 174 |

The first number is the ICMP rate limit. The destination figure is the real loss. The kernel and `tshark` count differently, so they need not match exactly.

### Step 7: a full accept queue

```bash
ip netns exec server python3 -c 'import socket,time; l=socket.socket(); l.bind(("0.0.0.0",8000)); l.listen(1); time.sleep(60)' &
STUCK=$!
sleep 1
for i in 1 2 3 4; do c curl -s -o /dev/null --max-time 6 http://10.0.2.2:8000/ & sleep 0.3; done
sleep 1
s ss -lnt
c ss -tn state syn-sent
s nstat -az TcpExtListenOverflows TcpExtListenDrops
kill $STUCK
```

Expected: the listening socket on port 8000 shows Recv-Q 2 and Send-Q 1, two clients wait in `SYN-SENT` and the overflow counter is above zero. The application never calls `accept`, so the network looks broken although it is not.

### Break it

Keep the lab open. Ask a friend to apply one of these without telling you, then diagnose it:

- Delete the server's default route.
- Turn off forwarding on the router.
- Drop TCP packets from port 80 in the router's FORWARD chain.

For each, write down what `curl`, `mtr` and a capture at each end show.

### Clean up

Type `exit`. The container and everything in it are removed.

## A real incident: Cloudflare's latency spikes

Cloudflare [described](https://blog.cloudflare.com/the-story-of-one-latency-spike/) in 2015 how a few requests out of thousands were slow, while application logs looked fine.

- Pings to the router showed a worst time of about 123 ms, caused by the test machine.
- Pings to a server just behind the router showed a worst time of 1,868 ms, although the average was under 12 ms and the summary said 0% loss.
- That placed the problem between the router and the server.
- `tcpdump` on the server showed an echo request arriving and the reply leaving 1.3 seconds later, so the delay was inside the host.
- Kernel tracing found that a routine compacting TCP receive buffers, `tcp_collapse`, could stall packet processing for around 20 ms at a time.
- Lowering the maximum receive buffer reduced the worst stall to a few milliseconds. They settled on 4 MiB, trading against throughput on long paths.

The lesson is the method: compare two targets, narrow to one host, capture there, then look inside.

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Immediate "connection refused" | Nothing listening, wrong address or a rejecting firewall | `ss -lntp` on the server |
| Connect times out | Drop, missing route or full accept queue | Capture on the server |
| SYN arrives, no reply leaves | Host firewall or full queue | Firewall and listen counters |
| Reply leaves, client never sees it | Return path | Capture on the client, then `mtr` from the server |
| Delays of about 1 or 3 seconds | Lost packets being retried | Retransmission counters |
| Small requests work, large ones hang | MTU black hole | `ping -M do` with large sizes |
| Connection dies after being idle | NAT or load balancer idle timeout | Compare timeouts and keepalives |
| Resets in the middle of traffic | A process, proxy or firewall aborting | Capture to see which side sends it first |
| Slow only on large transfers | Loss, small window or slow reader | `ss -ti` and queue sizes |

## At scale

You cannot log in to every host and capture. Large systems collect evidence continuously.

- Flow logs record who talked to whom and, in cloud services such as VPC Flow Logs, whether traffic was accepted or rejected. They do not record contents.
- Retransmission rate, connect time percentiles and drop counters belong on dashboards.
- Probes between racks, zones and regions find a bad link before users report it.
- eBPF tools such as `tcpretrans` report events as they happen with less overhead than capturing everything.
- With many parallel paths, one bad link affects only the connections hashed onto it. Test with many source ports, not one.
- Traffic mirroring copies packets to an analysis host when a capture on the source is not possible.

At senior level, say how you would detect the problem next time, not only how you found it.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. How does `traceroute` work?
2. What is the difference between "connection refused" and "connection timed out"?
3. What do Recv-Q and Send-Q mean?

### Deeper

4. `mtr` shows 50% loss at hop 3 and none at the destination. What do you conclude?
5. The server's capture shows the SYN arriving, but the client times out. What could be wrong?
6. How do you tell whether slowness is the network or the server?

### Senior and staff

7. About 1% of requests between two services take exactly one second longer. How do you investigate?
8. How would you detect a single bad link in a network with many parallel paths?

### Live

9. "Service A cannot reach service B on port 443. Go."

## Answer outlines

### 1. traceroute

Probes with increasing TTL. Each router that drops one returns ICMP time exceeded. The destination answers differently, which ends the trace.

### 2. Refused and timed out

Refused means something answered with a reset or an error at once. Timed out means no answer, so a drop, a routing problem or a full queue.

### 3. Queues

On a listening socket, waiting connections and the limit. On an established one, unread bytes and unacknowledged bytes.

### 4. Hop 3 loss

The router is probably limiting ICMP replies while forwarding normally. Confirm with more probes and with TCP probes to the real port. No action for that hop.

### 5. SYN arrives

Host firewall after the capture point, nothing replying because the accept queue is full, or a SYN and ACK that is sent but lost on the return path. Look for it in the server capture first.

### 6. Network or server

Split the timing. Connect time tracks the path, and waiting time after it includes the server. Confirm with a capture: the gap between the request and the first reply byte, measured on the server, is server time.

### 7. One extra second

One second matches a retransmission timeout on a SYN, but verify. Check connect times against request times, retransmission and listen counters, then capture at both ends filtered to SYNs. Look for a shared host, path or time of day. Also consider a fixed one second wait in code.

### 8. One bad link

Probe with many flows so that hashing covers all paths, record which five values fail, correlate with path information, compare interface error counters and drain the suspect link to confirm.

### 9. A cannot reach B

Ask what changed and whether it ever worked. Check the name resolves to the expected address. Run `curl -v` for the stage. Refused: check the listener. Timeout: check routes, security rules in both directions, then capture at both ends. TLS error: check the certificate, SNI and any client certificate. State each result before the next step.

## Quick recall

- Scope first, then find the failing stage.
- Middle hop loss matters only if it reaches the destination.
- Refused is an answer; a timeout is silence.
- Repeated SYNs mean no reply is getting back.
- Inbound captures happen before the firewall.
- Connect time is the path; waiting includes the server.
- Capture at both ends.

Review these after 1, 3, 7, 21 and 60 days:

1. What do Recv-Q and Send-Q mean on a listening socket?
2. Which flags show a refused connection?
3. Why can `mtr` report loss that does not exist?
4. Name the stages `curl` can time.
5. Where would you look for dropped packets on a host?
6. Why does the same loss hurt more on a long path?
7. What must you consider before capturing in production?

## Wrapping up and further reading

Good network debugging is less about knowing many tools than about asking one question at a time and believing the evidence. Run the lab, then break it until you can name each fault from its output.

Further reading:

- [mtr manual page](https://manpages.ubuntu.com/manpages/noble/man8/mtr.8.html)
- [ss manual page](https://man7.org/linux/man-pages/man8/ss.8.html)
- [tcpdump manual page](https://www.tcpdump.org/manpages/tcpdump.1.html)
- [Capture filter syntax](https://www.tcpdump.org/manpages/pcap-filter.7.html)
- [Wireshark display filters](https://www.wireshark.org/docs/man-pages/wireshark-filter.html)
- [curl: timing variables for --write-out](https://curl.se/docs/manpage.html#-w)
- [Cloudflare: the story of one latency spike](https://blog.cloudflare.com/the-story-of-one-latency-spike/)
