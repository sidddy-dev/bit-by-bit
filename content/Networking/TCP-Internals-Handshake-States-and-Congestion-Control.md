---
title: "TCP internals: handshake, states, retransmission and congestion control"
date: 2026-12-29
tags: networking, tcp, congestion control, time_wait, troubleshooting, interview
---

Your service calls another one. Most requests take 5 milliseconds, but some take exactly 1 second, a few take 40 milliseconds longer than they should, and now and then a connection just hangs. The application code did nothing unusual. What is going on underneath?

The short answer is that TCP is doing a lot of work for you. It sets up a connection, numbers every byte, resends what gets lost, holds back when the receiver or the network cannot keep up, and tears the connection down in stages. Each of those leaves a recognisable signature when something goes wrong.

## Why it matters

Almost every request your services make, whether to a database, a cache or an HTTP API, runs over TCP. Interviewers use it to test depth: the handshake, `TIME_WAIT` against `CLOSE_WAIT`, why one lost packet matters and what congestion control does.

This builds on [OSI and TCP/IP models](OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md). The [Linux networking stack](../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md) covers sockets and listen queues.

## The pieces involved

TCP gives two programs a reliable, ordered stream of bytes in both directions. It does not keep message boundaries: two writes may arrive as one read, or one write as several.

```mermaid
flowchart LR
    A["Application writes bytes"] --> S["Send buffer"]
    S --> N["Network: may delay, lose or reorder"]
    N --> R["Receive buffer"]
    R --> B["Application reads bytes"]
    R -- "acknowledgements and window" --> S
```

| Term | Meaning |
|---|---|
| Segment | One TCP packet: a header and perhaps some data |
| Sequence number | The position of the first byte in the segment |
| ACK | The next byte the receiver expects |
| Round trip time, RTT | Time from sending data to hearing it arrived |
| Receive window | How much more the receiver can accept |
| Congestion window | How much the sender believes the network can carry |

A connection is identified by the source address and port and the destination address and port. That is why one server port can serve many thousands of clients.

## The handshake

Before data flows, both sides agree on starting sequence numbers and options.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: SYN, my sequence starts at x
    S-->>C: SYN and ACK, mine starts at y, expecting x+1
    C->>S: ACK, expecting y+1
    C->>S: request data
    S-->>C: response data
```

This is a real exchange from the lab, trimmed. Times are since the first packet.

```console
0.000000 10.0.0.1.54096 > 10.0.0.2.9000: Flags [S], options [mss 1460,sackOK,TS,wscale 7]
0.000036 10.0.0.2.9000 > 10.0.0.1.54096: Flags [S.], options [mss 1460,sackOK,TS,wscale 7]
0.000060 10.0.0.1.54096 > 10.0.0.2.9000: Flags [.], ack 1
0.000135 10.0.0.1.54096 > 10.0.0.2.9000: Flags [P.], seq 1:7, length 6
```

In `tcpdump`, `S` is SYN, a dot is ACK, `P` asks for the data to be delivered promptly, `F` is FIN and `R` is reset. The options are agreed here and nowhere else: the maximum segment size, selective acknowledgement, timestamps and window scaling.

The handshake costs one round trip before any data. TLS adds more, which is why reusing connections matters.

### When it fails

Two failures look very different, and telling them apart is a favourite question.

- Connection refused: the host answered with a reset at once. Nothing listens on that port, or a firewall rejects it.
- Connection timed out: nothing came back. A firewall drops the packets, the host is down, the route is broken or the server's accept queue is full.

Linux resends an unanswered SYN. On a recent kernel in the lab the gaps were 1, 1, 1, 1, 1, 2 and 4 seconds, and by default an attempt gives up after about 131 seconds. Older kernels double from the start. So a request that is slow by almost exactly one second often means a SYN or its reply was lost.

The server keeps half-open connections in a SYN queue and completed ones in the accept queue until the application calls `accept`. Under a SYN flood, SYN cookies let the server answer without storing anything.

## Sequence numbers and reliability

Every byte has a number. The receiver replies with the next number it expects, so `ack 7` means "I have everything up to byte 6".

If data is not acknowledged in time, the sender retransmits it. The retransmission timeout, RTO, is calculated from the measured round trip time and its variation. Linux does not let it fall below about 200 milliseconds, and doubles it after each failure.

Waiting for a timeout is slow, so TCP has quicker signals:

- If later segments arrive but one is missing, the receiver keeps repeating the same ACK. These duplicate ACKs tell the sender to resend at once, called fast retransmit.
- Selective acknowledgement, SACK, lists what did arrive, so only the gaps are resent.
- Modern Linux also uses timing to spot loss, and sends a probe when the last packets of a burst may be lost.

A lost packet delays everything behind it, because TCP delivers in order. This is called head-of-line blocking, and it is one reason HTTP/3 moved to QUIC.

Note the limit of the guarantee. An ACK means the other kernel received the bytes, not that the application processed them. Important operations need an application-level reply.

## Closing and connection states

Each direction closes separately, with a FIN and an ACK.

```mermaid
sequenceDiagram
    participant A as Side that closes first
    participant B as Other side
    A->>B: FIN
    B-->>A: ACK
    Note over B: CLOSE_WAIT until its application closes
    B->>A: FIN
    A-->>B: ACK
    Note over A: TIME_WAIT for 60 seconds
```

```mermaid
stateDiagram-v2
    [*] --> SYN_SENT: connect
    [*] --> LISTEN: listen
    LISTEN --> SYN_RECV: SYN arrives
    SYN_SENT --> ESTABLISHED: SYN and ACK arrive
    SYN_RECV --> ESTABLISHED: ACK arrives
    ESTABLISHED --> FIN_WAIT_1: we close first
    FIN_WAIT_1 --> FIN_WAIT_2: our FIN acknowledged
    FIN_WAIT_2 --> TIME_WAIT: peer FIN arrives
    TIME_WAIT --> [*]: after 60 seconds
    ESTABLISHED --> CLOSE_WAIT: peer FIN arrives
    CLOSE_WAIT --> LAST_ACK: application calls close
    LAST_ACK --> [*]: final ACK
```

The diagram leaves out rarer paths, such as both sides closing at once.

### TIME_WAIT and CLOSE_WAIT

These two are often confused.

| State | Which side | What it means | If you see thousands |
|---|---|---|---|
| `TIME_WAIT` | Closed first | Waiting so late packets cannot disturb a new connection, and to resend the last ACK | Usually normal. Reuse connections if ports run short |
| `CLOSE_WAIT` | Received the FIN | The peer has finished, and your application has not closed | A bug: a socket leak |

The kernel clears `TIME_WAIT` by itself. It cannot clear `CLOSE_WAIT`, because only your program can call `close`.

`FIN_WAIT_2` is the other end waiting. If the application has already closed the socket, Linux drops it after `net.ipv4.tcp_fin_timeout`, 60 seconds by default. That setting does not change how long `TIME_WAIT` lasts.

A reset, `R`, ends a connection immediately with no orderly close. You see it when nothing listens on a port, when a program closes a socket with unread data, or when a middlebox gives up on a connection.

## Flow control

The receiver must not be overrun. Each ACK carries its receive window, the free space it has. The sender never has more unacknowledged data in flight than that.

If the application stops reading, the buffer fills, the window shrinks to zero and the sender pauses, probing now and then. In `ss`, a growing `Recv-Q` on an established connection means the local application is not reading fast enough. A growing `Send-Q` means data is waiting to be acknowledged.

The window field in the header only goes to 65,535 bytes. Window scaling, agreed in the handshake, multiplies it. This matters on long fast paths. To fill a link you need the bandwidth-delay product in flight: at 1 Gbit/s and 100 ms that is 12.5 MB.

## Congestion control

The network in between can also be overrun, and it does not send a window. The sender has to guess. It keeps a congestion window, and may have in flight only the smaller of that and the receive window.

```mermaid
flowchart TD
    A["Start: about 10 segments"] --> B["Slow start: roughly double each round trip"]
    B --> C["Congestion avoidance: grow carefully"]
    C -->|loss detected| D["Reduce the window"]
    D --> C
    C -->|timeout| E["Start again from a very small window"]
    E --> B
```

Slow start is only slow compared with sending everything at once. It grows quickly until it reaches a threshold or sees loss.

| Algorithm | Main signal | Behaviour |
|---|---|---|
| Reno | Loss | Halves on loss, grows by about one segment a round trip |
| CUBIC, the Linux default | Loss | Reduces less, then grows along a curve back towards the old size and beyond |
| BBR | Measured bandwidth and delay | Tries to send at the path's rate without treating every loss as congestion |

Loss is expensive. In the lab, over a simulated 100 ms round trip, a 10 second transfer averaged 120 Mbit/s with no loss. With 1% loss it averaged 2.5 Mbit/s. The numbers will differ on your machine, but the shape will not.

A rough rule for Reno-style control is that throughput is about `1.2 × segment size / (RTT × square root of loss rate)`. Here that predicts about 1.4 Mbit/s, and CUBIC did somewhat better. The lesson: throughput falls as delay rises and as loss rises, however much bandwidth you buy.

## Keepalives, timeouts and small packets

### Dead peers

An idle TCP connection sends nothing. If the other machine loses power, or a firewall forgets the connection, you may never find out, and a read can wait forever.

| Timer | What it covers | Linux default |
|---|---|---|
| Connect timeout | No answer to SYN | About 131 seconds |
| Retransmission limit, `tcp_retries2` | Sent data that is never acknowledged | About 15 minutes |
| Keepalive, `tcp_keepalive_time` | An idle connection, only if the socket enables it | First probe after 2 hours |
| `TCP_USER_TIMEOUT` | How long sent data may stay unacknowledged, per socket | Off |
| Application timeout | Whatever you set | Often none |

Always set connect and request timeouts in your application. For long-lived idle connections, enable keepalive with an interval shorter than the idle timeout of anything in the path. An AWS NAT gateway drops idle connections after 350 seconds, far less than the 2 hour default.

### Nagle and delayed ACK

Two sensible habits can combine badly.

- Nagle's algorithm: while some data is unacknowledged, hold back further small writes and combine them.
- Delayed ACK: wait briefly before acknowledging, hoping to send the ACK along with a reply.

If a program writes a header and then a body, the second write waits for an ACK, while the receiver delays that ACK because it cannot reply until it has the body. Linux typically delays about 40 ms. Fix it by writing once, or by setting `TCP_NODELAY`.

## Common mistakes

### Treating TIME_WAIT as the problem

Wrong: hunting for a sysctl to make it vanish. Right: reuse connections with pooling and HTTP keep-alive, so fewer connections are closed at all.

### Ignoring CLOSE_WAIT

Wrong: restarting the service every night. Right: find the code path that does not close the socket, often an error path. Use a context manager or equivalent.

### No timeouts

Wrong: `requests.get(url)` with no timeout, which can wait indefinitely. Right: set a connect timeout and a read timeout on every call.

### Assuming one write is one read

Wrong: calling `recv` once and expecting a whole message. Right: read until you have the length or delimiter your protocol defines.

### Confusing HTTP keep-alive with TCP keepalive

HTTP keep-alive means reusing a connection for more requests. TCP keepalive means probing an idle connection to see whether the peer is still there.

### Retrying without care

Wrong: retrying at once, in every layer. Right: retry only safe operations, with backoff, jitter and a limit, because retries add load to something already struggling.

## Hands-on lab

Goal: watch the handshake, create a socket leak, compare refused with dropped, measure what loss does, detect a dead peer and fix a 40 ms stall.

```mermaid
flowchart LR
    C["client 10.0.0.1"] --- S["server 10.0.0.2"]
```

You need Docker. The lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM.

### Setup

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y iproute2 iptables tcpdump python3 iperf3
```

If the `iperf3` package asks whether to run as a service, answer no.

```bash
ip netns add client; ip netns add server
ip link add c0 netns client type veth peer name s0 netns server
ip -n client addr add 10.0.0.1/24 dev c0
ip -n server addr add 10.0.0.2/24 dev s0
ip -n client link set c0 up
ip -n server link set s0 up
ip -n client link set lo up
ip -n server link set lo up
mkdir -p /lab && cd /lab
```

Create a server that can be told to leak sockets, and a client:

```bash
cat > server.py <<'PY'
import socket
import sys

leak = "leak" in sys.argv
held = []
listener = socket.create_server(("10.0.0.2", 9000))
while True:
    conn, _ = listener.accept()
    conn.recv(100)
    conn.sendall(b"ok\n")
    if leak:
        held.append(conn)  # the bug: never closed
    else:
        conn.close()
PY

cat > client.py <<'PY'
import socket
import time

conn = socket.create_connection(("10.0.0.2", 9000), timeout=10)
conn.sendall(b"hello\n")
print(conn.recv(100))
time.sleep(0.5)
conn.close()
PY
```

### Step 1: one connection, start to finish

```bash
ip netns exec server python3 server.py &
SERVER=$!
sleep 1
ip netns exec client tcpdump -i c0 -n -ttttt 'tcp port 9000' >trace.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 client.py
sleep 1
kill $CAPTURE; wait $CAPTURE
cat trace.txt
ip netns exec server ss -tan
kill $SERVER
```

Expected: three handshake packets, the data, then FINs. The server closed first, so it has a `TIME-WAIT` entry and the client has none. Look for the pause of about 40 ms before the client acknowledges the server's FIN. That is delayed ACK.

### Step 2: leak sockets

```bash
ip netns exec server python3 server.py leak &
SERVER=$!
sleep 1
for i in 1 2 3; do ip netns exec client python3 client.py; done
sleep 1
ip netns exec server ss -tan state close-wait
ip netns exec client ss -tan state fin-wait-2
kill $SERVER
sleep 1
ip netns exec server ss -tan state close-wait
```

Expected: three `CLOSE-WAIT` sockets on the server, each with 1 in `Recv-Q`, and three `FIN-WAIT-2` sockets on the client. When the server process is killed, the kernel closes its sockets and they disappear. That is why a restart appears to fix a leak.

### Step 3: refused and dropped

```bash
ip netns exec client python3 -c 'import socket; socket.create_connection(("10.0.0.2", 9999))'
```

Expected: `ConnectionRefusedError` at once. Now drop packets silently and capture:

```bash
ip netns exec server iptables -A INPUT -p tcp --dport 9000 -j DROP
ip netns exec client tcpdump -i c0 -n -ttttt 'tcp port 9000' >syn.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 -c 'import socket; socket.create_connection(("10.0.0.2", 9000), timeout=15)'
kill $CAPTURE; wait $CAPTURE
cat syn.txt
ip netns exec server iptables -F
```

Expected: `TimeoutError` after 15 seconds, and repeated SYNs with the same sequence number. Note the gaps between them.

### Step 4: delay and loss

`netem` adds delay and loss. Give each direction 50 ms, then measure:

```bash
ip netns exec client tc qdisc add dev c0 root netem delay 50ms limit 100000
ip netns exec server tc qdisc add dev s0 root netem delay 50ms limit 100000
ip netns exec server iperf3 -s -D
sleep 1
ip netns exec client iperf3 -c 10.0.0.2 -t 10
```

Now add 1% loss and look inside the connection while it runs:

```bash
ip netns exec client tc qdisc change dev c0 root netem delay 50ms loss 1% limit 100000
ip netns exec client iperf3 -c 10.0.0.2 -t 10 >loss.txt &
TEST=$!
sleep 6
ip netns exec client ss -tin dst 10.0.0.2
wait $TEST
cat loss.txt
ip netns exec client tc qdisc del dev c0 root
ip netns exec server tc qdisc del dev s0 root
```

Expected: throughput falls sharply and retransmissions appear. In the `ss` output, find `rtt`, `cwnd`, `ssthresh` and `bytes_retrans`.

### Step 5: a peer that silently vanishes

```bash
cat > hold.py <<'PY'
import socket

held = []
listener = socket.create_server(("10.0.0.2", 9001))
while True:
    held.append(listener.accept())
PY

cat > idle.py <<'PY'
import socket
import sys
import time

conn = socket.create_connection(("10.0.0.2", 9001))
if "keepalive" in sys.argv:
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 5)
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 2)
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
conn.settimeout(30)
start = time.time()
try:
    conn.recv(100)
except OSError as error:
    print(f"{error} after {time.time() - start:.0f}s")
PY
```

Connect, then cut the network under the connection:

```bash
ip netns exec server python3 hold.py &
SERVER=$!
sleep 1
for mode in plain keepalive; do
  ip netns exec client python3 idle.py $mode &
  CLIENT=$!
  sleep 1
  ip netns exec server iptables -A INPUT -p tcp --dport 9001 -j DROP
  ip netns exec server iptables -A OUTPUT -p tcp --sport 9001 -j DROP
  wait $CLIENT
  ip netns exec server iptables -F
done
kill $SERVER
```

Expected: without keepalive, only the program's own 30 second timeout ends the wait. With it, the kernel reports `Connection timed out` after about 11 seconds: 5 idle, then 3 probes 2 seconds apart.

### Break it

This client and server work correctly, but slowly:

```bash
cat > slow_server.py <<'PY'
import socket

listener = socket.create_server(("10.0.0.2", 9002))
while True:
    conn, _ = listener.accept()
    buffered = b""
    while chunk := conn.recv(100):
        buffered += chunk
        while len(buffered) >= 8:
            buffered = buffered[8:]
            conn.sendall(b"ok")
    conn.close()
PY

cat > slow_client.py <<'PY'
import socket
import statistics
import time

conn = socket.create_connection(("10.0.0.2", 9002))
times = []
for _ in range(200):
    start = time.perf_counter()
    conn.sendall(b"head")
    conn.sendall(b"body")
    conn.recv(2)
    times.append((time.perf_counter() - start) * 1000)
print(f"median {statistics.median(times):.2f} ms, total {sum(times):.0f} ms")
PY

ip netns exec server python3 slow_server.py &
SERVER=$!
sleep 1
ip netns exec client tcpdump -i c0 -n -ttt 'tcp port 9002' >stall.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 slow_client.py
sleep 1
kill $CAPTURE; wait $CAPTURE
grep -v '00:00:00.000' stall.txt | head
```

The network here has almost no delay, yet the median request takes about 40 ms. Look at the capture and explain why before reading on. The `grep` keeps only packets that came 1 ms or more after the one before.

The cause is Nagle meeting delayed ACK. Fix it two ways and compare:

```bash
sed 's/b"head")/b"headbody")/; /b"body")/d' slow_client.py > one_write.py
sed 's/^times = \[\]/conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)\ntimes = []/' slow_client.py > nodelay.py
ip netns exec client python3 one_write.py
ip netns exec client python3 nodelay.py
kill $SERVER
```

Expected: both medians fall to well under 1 ms.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: leaked sockets and connections that time out

Cloudflare published this debugging story on its engineering blog.

Symptoms: now and then a request failed with error 522, meaning Cloudflare could not connect onward. The network to the customer's server was fine. The engineers eventually found that, very rarely, one program on a machine could not connect to another program on the same machine.

Detection: `tcpdump` showed SYN packets on the loopback interface with no reply. The listener's accept queue was empty, which ruled out the usual suspect. `ss` showed hundreds of `CLOSE-WAIT` sockets.

Root cause: the listening application leaked sockets. The clients closed properly, waited in `FIN-WAIT-2` until it expired, and their ports became free. When a new connection was later given the same port, the server still held the old `CLOSE-WAIT` socket for that exact pair of addresses and ports. The new SYN got no proper answer, and `connect` eventually timed out.

```mermaid
sequenceDiagram
    participant C as Client port 36613
    participant S as Leaking server
    C->>S: connect, use, close
    Note over S: stays in CLOSE_WAIT for ever
    Note over C: FIN_WAIT_2 expires, port becomes free
    C->>S: new SYN reuses port 36613
    Note over C,S: no usable reply, then timeout
```

Fix and lesson: close your sockets. The post's advice is to watch for `CLOSE-WAIT`, which points at a leak on this machine, while many `FIN-WAIT-2` sockets point at the machine on the other end.

Source: [Cloudflare: This is strictly a violation of the TCP specification](https://blog.cloudflare.com/this-is-strictly-a-violation-of-the-tcp-specification/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Connection refused | Nothing listening, or rejected | `ss -lnt` on the server |
| Connect slow by about 1 second | Lost SYN or full accept queue | `nstat -az TcpExtListenDrops`, capture |
| Connect times out | Dropped packets, host or route | Capture at both ends |
| Many `CLOSE-WAIT` | Application not closing | `ss -tanp state close-wait` |
| Cannot assign requested address | Local ports used up | Count `TIME-WAIT`, reuse connections |
| Low throughput over long distance | Loss or small window | `ss -ti`, retransmissions, buffer sizes |
| Idle connections die | NAT or firewall idle timeout | Keepalive settings |
| About 40 ms added per request | Nagle and delayed ACK | Write once, or `TCP_NODELAY` |
| Reset by peer | Peer closed with unread data, restarted, or a middlebox | Capture to see who sent the reset |

## At scale

### Connection reuse

Pooling and HTTP/2 multiplexing avoid repeated handshakes and slow starts. Pools need their own care: a maximum size, a maximum age so new backends get traffic, and an idle limit shorter than any device in the path.

A long-lived connection sticks to one backend. With a load balancer that works per connection, adding servers may not move any load until clients reconnect.

### Server limits

- Accept queue size, the smaller of the program's backlog and `net.core.somaxconn`.
- File descriptors, since each connection uses one.
- Memory for socket buffers.
- Local ports for outgoing connections from a proxy to one destination.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Larger buffers | Throughput on long paths | Memory per connection |
| Short timeouts | Fast failure and recovery | False failures and extra retries |
| Aggressive keepalive | Dead peers found quickly | More packets, connections dropped on brief outages |
| `TCP_NODELAY` | Lower latency for small messages | More small packets |
| BBR instead of CUBIC | Often better over lossy long paths | Different fairness to other traffic, test first |

### What a staff engineer watches

- Retransmission rate, per service and per network path.
- Connection failures split into refused, timed out and reset.
- Listen queue overflows and drops.
- Counts of sockets by state, with an alert on a rising `CLOSE-WAIT`.
- Connection pool usage and wait time.

Change kernel settings only after you can name the symptom and measure the effect.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. Walk me through the TCP handshake. Why three messages?
   - Follow-up: what is agreed during it besides sequence numbers?
2. What is the difference between connection refused and connection timed out?
   - Follow-up: name three causes of the second.

### Intermediate

3. Explain `TIME_WAIT` and `CLOSE_WAIT`.
   - Follow-up: you have 30,000 of each. Which worries you?
4. What is the difference between flow control and congestion control?
   - Follow-up: what do `Recv-Q` and `Send-Q` tell you?
5. How does TCP detect a lost packet?
   - Follow-up: why is a lost last packet harder?

### Senior and staff

6. A 10 Gbit/s link between regions gives one transfer only 50 Mbit/s. Why, and what do you do?
   - Follow-up: would parallel connections help?
7. Some requests take exactly 1 second longer. Investigate.
8. Connections through a NAT gateway hang after quiet periods. Why?
   - Follow-up: what settings would you change, and where?

### Live troubleshooting

9. "Our API is up, but clients report intermittent connection timeouts." Walk me through it.

## Answer outlines

### 1. Handshake

SYN, SYN and ACK, ACK. Each side must announce its starting sequence number and have it acknowledged, and the server's acknowledgement and announcement share one packet. Options such as segment size, SACK, timestamps and window scaling are agreed too.

### 2. Refused and timed out

Refused means a reset came back quickly. Timed out means silence: a dropping firewall, a dead host, a broken route or return route, or a full accept queue.

### 3. TIME_WAIT and CLOSE_WAIT

`TIME_WAIT` is on the side that closed first and expires by itself. `CLOSE_WAIT` is waiting for the local application to close. Thirty thousand `CLOSE_WAIT` sockets mean a leak. `TIME_WAIT` matters only if ports or resources run short.

### 4. Flow and congestion control

Flow control protects the receiver with an advertised window. Congestion control protects the network with a window the sender works out. For an established socket, `Recv-Q` is unread data and `Send-Q` unacknowledged data.

### 5. Loss detection

Duplicate ACKs and SACK information, timing-based detection, and the retransmission timeout as the last resort. Loss at the end of a burst produces no later packets to trigger duplicates, so it needs a probe or a timeout.

### 6. Slow long transfer

Measure RTT and loss. Check that window scaling and buffers cover the bandwidth-delay product, then look at retransmissions and the congestion window. Reduce loss, raise buffer limits, try another congestion control or move data closer. Parallel connections often help, because each has its own window, at the cost of fairness and complexity.

### 7. One second slow

One second matches the initial retransmission timeout, so suspect a lost SYN or a full accept queue. Capture for repeated SYNs, check listen drops on the server, and check connection tracking and NAT limits on the path.

### 8. NAT idle timeout

The device forgets an idle connection while both ends think it is open. Enable TCP keepalive or application heartbeats below the timeout, and set pool idle limits lower too.

### 9. Intermittent timeouts

Split by client, server instance and time. Check listen queue drops, CPU and whether the application accepts fast enough, file descriptor limits, `CLOSE_WAIT` counts, load balancer health and idle timeouts, and capture at both ends to see where the SYN or reply disappears.

## Quick recall

- SYN, SYN and ACK, ACK: one round trip.
- Refused is a reset. Timeout is silence.
- `TIME_WAIT`: closed first, normal. `CLOSE_WAIT`: your leak.
- Flow control protects the receiver, congestion control the network.
- Loss and delay limit throughput.
- Set timeouts, and use keepalive below the path's idle limit.
- Write once, or set `TCP_NODELAY`.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `ack 7` mean?
2. How long does Linux keep `TIME_WAIT`?
3. Which state shows an application that forgot to close?
4. What is the bandwidth-delay product?
5. What triggers fast retransmit?
6. When is the first keepalive probe sent by default?
7. Why can two small writes add 40 ms?
8. Why did a socket leak cause connect timeouts at Cloudflare?

## Wrapping up and further reading

When something is slow or stuck, ask which part of TCP is waiting: the handshake, an acknowledgement, a window, a close or a timer. Then `ss` and a packet capture will usually tell you. Run the lab, especially the 40 ms stall, and read the capture until you can explain every gap.

Further reading:

- [RFC 9293: Transmission Control Protocol](https://www.rfc-editor.org/rfc/rfc9293)
- [RFC 5681: TCP congestion control](https://www.rfc-editor.org/rfc/rfc5681)
- [RFC 9438: CUBIC](https://www.rfc-editor.org/rfc/rfc9438)
- [RFC 6298: the retransmission timer](https://www.rfc-editor.org/rfc/rfc6298)
- [RFC 896: the origin of Nagle's algorithm](https://www.rfc-editor.org/rfc/rfc896)
- [Linux kernel: IP and TCP settings](https://docs.kernel.org/networking/ip-sysctl.html)
- [Linux tcp manual page](https://man7.org/linux/man-pages/man7/tcp.7.html)
- [Cloudflare: This is strictly a violation of the TCP specification](https://blog.cloudflare.com/this-is-strictly-a-violation-of-the-tcp-specification/)
