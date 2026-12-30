---
title: "UDP and QUIC: datagrams, streams and connections that move"
date: 2026-12-29
tags: networking, udp, quic, http/3, interview
---

Video calls survive a lost packet without freezing for seconds. DNS answers in a single exchange with no handshake. Your browser may load a page over HTTP/3, and keep the download going when your phone leaves Wi-Fi for mobile data. None of these is plain TCP. What are they using?

The short answer is UDP, a very thin protocol that sends separate messages and promises nothing. That makes it quick and flexible, and leaves reliability to whoever needs it. QUIC is what you get when someone builds reliability, encryption and multiple streams on top of UDP, with the lessons of TCP in mind.

## Why it matters

DNS, metrics agents, voice, video, games and HTTP/3 all use UDP. Interviewers ask when you would choose it over TCP, and senior rounds ask what QUIC fixes. In operations, UDP brings its own faults: silent drops, firewalls that block it and services that attackers can abuse.

Read [TCP internals](TCP-Internals-Handshake-States-and-Congestion-Control.md) first, since QUIC is best understood as an answer to TCP's limits.

## The pieces involved

```mermaid
flowchart TD
    subgraph old["HTTP/2 stack"]
        H2["HTTP/2"] --> TLS["TLS"] --> TCP["TCP"] --> IP1["IP"]
    end
    subgraph new["HTTP/3 stack"]
        H3["HTTP/3"] --> QUIC["QUIC, with TLS 1.3 inside"] --> UDP["UDP"] --> IP2["IP"]
    end
```

In the older stack, reliability lives in the kernel's TCP and encryption sits above it. In the newer one, QUIC does both, usually inside the application or a library, and UDP only carries its packets.

| Term | Meaning |
|---|---|
| Datagram | One self-contained message |
| Stream | An ordered sequence of bytes inside a connection |
| Connection ID | A label in QUIC packets that names the connection |
| Head-of-line blocking | Later data waiting because earlier data is missing |
| Amplification | A small request causing a much larger response |

## UDP

UDP adds only 8 bytes to an IP packet: source port, destination port, length and a checksum.

What it does not do: no handshake, no acknowledgement, no retransmission, no ordering, no flow control and no congestion control. Think of TCP as a phone call and UDP as posting postcards.

```python
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.sendto(b"first", ("10.0.0.2", 8000))
```

There is no `connect` and no `accept` needed. Four behaviours follow from this, all reproduced in the lab.

### Message boundaries are kept

Each send is one datagram, and each receive returns one datagram. If your buffer is too small, the rest is thrown away, not saved for the next read. A 4 byte read of `truncated-message` returned `trun`.

### A successful send means little

`sendto` succeeds once the data leaves your program. If nothing listens at the destination, the host may answer with an ICMP "port unreachable". A connected UDP socket, one on which you called `connect`, reports that as `ConnectionRefusedError` on a later call. An unconnected socket just waits.

Calling `connect` on UDP sends nothing. It only fixes the peer address.

### Drops happen quietly

A datagram can be lost on the network, or arrive and be dropped because the receive buffer is full. In a test, an application that paused for 2 seconds with a small buffer received 18 of 1,000 datagrams. The kernel counted 982 in `UdpRcvbufErrors`. Nothing told the sender.

### Size matters

One UDP datagram over IPv4 can carry 65,507 bytes, but anything bigger than the path MTU is fragmented, and losing one fragment loses it all. Many protocols keep datagrams around 1,200 bytes to be safe.

DNS shows the pattern. Most lookups fit in one datagram each way. If an answer is too big, the server marks it as truncated and the client asks again over TCP.

## Building reliability on UDP

If you need answers, you must build what TCP gave you, choosing only the parts you want.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: request 7
    Note over S: reply is lost
    S--xC: reply 7
    Note over C: timeout, send again
    C->>S: request 7
    S-->>C: reply 7
```

1. Number every request, so you can match replies and ignore old ones.
2. Set a timeout, and retry a limited number of times.
3. Back off between retries, with some randomness, so clients do not retry together.
4. Make requests safe to repeat. The server may have done the work even though the reply was lost.
5. Limit your sending rate. UDP will not slow you down, and a fast sender can hurt everyone sharing the path.

Some applications should not retry at all. In a live call, a lost moment of audio is useless by the time it could be resent. It is better to carry on.

## QUIC

QUIC is a general transport protocol defined in RFC 9000. HTTP/3 is HTTP running on it.

### Faster setup

QUIC combines the transport and TLS 1.3 handshakes, so a new connection is usually ready after one round trip. TCP with TLS 1.3 takes two.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: Initial, TLS ClientHello, padded to 1200 bytes
    S-->>C: Initial and Handshake, certificate
    C->>S: Handshake finished, with the first request
    S-->>C: response
```

A client returning to a known server can even send data in its first packet, called 0-RTT. The catch is that an attacker can capture and replay that data, so it should carry only requests that are safe to repeat.

### Protection against spoofing

A UDP source address is easy to forge. So until the server has confirmed the client's address, it may send at most three times as many bytes as it has received from it. This is why the client pads its first datagram to at least 1,200 bytes. In the lab, the first datagram was exactly 1,200.

### Encrypted and hard to inspect

Almost everything, including acknowledgements and most header fields, is encrypted. That stops middleboxes from depending on the details, which had made TCP very hard to change. It also means a packet capture shows you little. To debug, you rely on logs from the client and server, such as qlog files.

### Reliability

QUIC does its own acknowledgement, loss detection and congestion control, along the lines of TCP's. One improvement: a retransmitted chunk goes in a packet with a new number, so the sender can tell which transmission was acknowledged and measure round trip time cleanly.

## QUIC streams and head-of-line blocking

HTTP/2 sends many requests over one TCP connection. But TCP sees only one stream of bytes. If one packet is lost, everything after it waits, even data for unrelated requests.

QUIC knows about streams. Each is ordered on its own, so a loss holds back only the streams that had data in that packet.

```mermaid
flowchart LR
    subgraph tcp["HTTP/2 over TCP, one packet lost"]
        A1["Request A waits"] --- B1["Request B waits"] --- C1["Request C waits"]
    end
    subgraph quic["HTTP/3 over QUIC, one packet lost"]
        A2["Request A waits"] --- B2["Request B continues"] --- C2["Request C continues"]
    end
```

This does not remove waiting altogether. Data within one stream still arrives in order, and all streams share one congestion window, so a loss can still slow the whole connection. HTTP/3 also uses a header compression method, QPACK, designed so that compression does not bring the blocking back.

## Connection migration

A TCP connection is identified by the two addresses and ports. Change your IP address, by leaving Wi-Fi for mobile data, and the connection is dead.

A QUIC connection is identified by connection IDs inside the packets. When packets for a known ID arrive from a new address, the server checks that the new path works, by sending a challenge that must be echoed, and then carries on.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: data from 10.0.0.1
    Note over C: address changes
    C->>S: data from 10.0.0.3, same connection ID
    S->>C: PATH_CHALLENGE
    C->>S: PATH_RESPONSE
    S-->>C: data to 10.0.0.3
```

The same mechanism helps when a NAT device forgets a mapping and assigns a new port. It needs support along the way: a load balancer that chooses a server from addresses and ports alone will send a moved connection to the wrong one. It must route by connection ID.

## Choosing between TCP, UDP and QUIC

```mermaid
flowchart TD
    Q["Do you need every byte, in order?"] -->|No, late data is useless| U["UDP, with your own rate control"]
    Q -->|Yes| M{"Many independent streams, changing networks, or costly handshakes?"}
    M -->|No| T["TCP"]
    M -->|Yes| QU["QUIC or HTTP/3, with TCP as fallback"]
```

| | TCP | UDP | QUIC |
|---|---|---|---|
| Delivery and order | Guaranteed, one stream | None | Guaranteed per stream |
| Setup before data | One round trip, plus TLS | None | Usually one, sometimes none |
| Encryption | Added with TLS | Your job | Built in |
| Congestion control | In the kernel | Your job | In the library |
| Survives an address change | No | No connection to lose | Yes, if supported |
| Typical use | Web APIs, databases | DNS, metrics, media | HTTP/3, mobile clients |

Some networks block or slow UDP, so browsers keep TCP as a fallback. A server announces HTTP/3 with the `Alt-Svc` response header or a DNS HTTPS record.

## Common mistakes

### "UDP is faster"

Wrong: choosing UDP because it is quick, then rebuilding TCP badly. Right: choose it when you need something TCP will not give, such as dropping late data or controlling each message yourself.

### Waiting for a reply with no timeout

Wrong: `sock.recv(100)` with no timeout. One lost datagram hangs the program. Right: set a timeout and retry.

### Sending huge datagrams

Wrong: 30 KB messages that fragment. Right: keep each datagram below the path MTU, or use a protocol that handles splitting.

### Opening UDP services to the internet

Wrong: a cache or internal service listening on a public UDP port. Right: bind to private addresses, filter at the edge and disable UDP where it is not used.

### Forgetting UDP in firewalls and load balancers

Wrong: allowing TCP 443 only and wondering why HTTP/3 never happens. Right: allow UDP 443 and check that each hop supports it.

## Hands-on lab

Goal: see how UDP behaves, run a real QUIC connection and change the client's address while it is in use.

```mermaid
flowchart LR
    C["client 10.0.0.1"] --- S["server 10.0.0.2"]
```

You need Docker. The lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM. QUIC comes from [aioquic](https://github.com/aiortc/aioquic), a Python library. This lab was tested with version 0.9.25.

### Setup

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y iproute2 tcpdump python3 python3-aioquic openssl
```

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

### Step 1: message boundaries

```bash
cat > receive.py <<'PY'
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("10.0.0.2", 8000))
for size in (100, 100, 4):
    data, peer = sock.recvfrom(size)
    print("received", data)
PY
cat > send.py <<'PY'
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for message in (b"first", b"second", b"truncated-message"):
    sock.sendto(message, ("10.0.0.2", 8000))
PY

ip netns exec server python3 receive.py &
RECEIVER=$!
sleep 1
ip netns exec client tcpdump -i c0 -n 'udp port 8000' >boundaries.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 send.py
wait $RECEIVER
sleep 1
kill $CAPTURE; wait $CAPTURE
cat boundaries.txt
```

Expected: `first`, `second` and `trun`. The capture shows exactly three packets: no handshake and no acknowledgements.

### Step 2: a closed port

```bash
cat > closed.py <<'PY'
import socket

for connected in (False, True):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2)
    if connected:
        sock.connect(("10.0.0.2", 7999))
        sock.send(b"anyone there?")
    else:
        sock.sendto(b"anyone there?", ("10.0.0.2", 7999))
    try:
        sock.recv(100)
    except OSError as error:
        print(f"connected={connected}: send worked, then {type(error).__name__}")
PY

ip netns exec client tcpdump -i c0 -n 'icmp' >icmp.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 closed.py
sleep 1
kill $CAPTURE; wait $CAPTURE
cat icmp.txt
```

Expected: the unconnected socket ends with `TimeoutError` and the connected one with `ConnectionRefusedError`. Both caused an ICMP "port unreachable".

### Step 3: silent drops

```bash
cat > count.py <<'PY'
import socket
import sys
import time

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
if "slow" in sys.argv:
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 20_000)
sock.bind(("10.0.0.2", 8002))
sock.settimeout(10)
received = 0
try:
    while True:
        sock.recv(2000)
        received += 1
        sock.settimeout(2)
        if "slow" in sys.argv and received == 1:
            time.sleep(2)  # a busy application
except TimeoutError:
    print("received", received)
PY
cat > flood.py <<'PY'
import socket
import sys
import time

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for number in range(int(sys.argv[1])):
    sock.sendto(b"x" * 1000, ("10.0.0.2", 8002))
    if number % 10 == 9:
        time.sleep(0.001)
print("sent", sys.argv[1])
PY
```

First lose packets on the network, with `netem`:

```bash
ip netns exec client tc qdisc add dev c0 root netem loss 10%
ip netns exec server python3 count.py &
RECEIVER=$!
sleep 1
ip netns exec client python3 flood.py 1000
wait $RECEIVER
ip netns exec client tc qdisc del dev c0 root
```

Then lose them inside the receiving host, with a slow application:

```bash
ip netns exec server nstat -n >/dev/null
ip netns exec server python3 count.py slow &
RECEIVER=$!
sleep 1
ip netns exec client python3 flood.py 1000
wait $RECEIVER
ip netns exec server nstat -z UdpRcvbufErrors
```

Expected: about 900 received in the first run. In the second, only a handful, with the rest counted in `UdpRcvbufErrors`. The same symptom has two different causes, and the counter tells them apart.

### Step 4: a QUIC connection

Make a certificate for the lab, then a server and a client that trust only that certificate:

```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
  -keyout key.pem -out cert.pem -subj /CN=lab.test -addext subjectAltName=DNS:lab.test 2>/dev/null

cat > quic_server.py <<'PY'
import asyncio

from aioquic.asyncio import serve
from aioquic.quic.configuration import QuicConfiguration

tasks = set()

async def echo(reader, writer):
    while line := await reader.readline():
        writer.write(b"quic echo " + line)

def handle(reader, writer):
    tasks.add(asyncio.ensure_future(echo(reader, writer)))

async def main():
    config = QuicConfiguration(is_client=False, alpn_protocols=["lab"])
    config.load_cert_chain("cert.pem", "key.pem")
    await serve("10.0.0.2", 4433, configuration=config, stream_handler=handle)
    await asyncio.Future()

asyncio.run(main())
PY
cat > quic_client.py <<'PY'
import asyncio

from aioquic.asyncio import connect
from aioquic.quic.configuration import QuicConfiguration

async def main():
    config = QuicConfiguration(is_client=True, alpn_protocols=["lab"], server_name="lab.test")
    config.load_verify_locations("cert.pem")  # trust only our lab certificate
    async with connect("10.0.0.2", 4433, configuration=config) as connection:
        reader, writer = await connection.create_stream()
        for number in range(8):
            writer.write(f"message {number}\n".encode())
            reply = await asyncio.wait_for(reader.readline(), 5)
            print(reply.decode().strip(), flush=True)
            await asyncio.sleep(1)

asyncio.run(main())
PY

ip netns exec server python3 quic_server.py &
QUIC=$!
sleep 1
ip netns exec client tcpdump -i c0 -n 'udp port 4433' >quic.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 quic_client.py
sleep 1
kill $CAPTURE; wait $CAPTURE
head -6 quic.txt
```

Expected: eight echoes. The first captured datagram is 1,200 bytes, and you can see sizes and addresses but none of the content.

With this library version on Python 3.12, you may see `Exception ignored in: StreamWriter.__del__` when a program ends. It is noise from the cleanup of the stream and does not affect the results.

### Step 5: change the address mid-connection

Run a QUIC client and a TCP client side by side, then swap the client's IP address under them:

```bash
cat > tcp_pair.py <<'PY'
import socket
import sys
import time

if sys.argv[1] == "server":
    listener = socket.create_server(("10.0.0.2", 4434))
    conn, _ = listener.accept()
    while data := conn.recv(100):
        conn.sendall(b"tcp echo " + data)
else:
    conn = socket.create_connection(("10.0.0.2", 4434), timeout=5)
    try:
        for number in range(8):
            conn.sendall(f"message {number}".encode())
            print(conn.recv(100).decode(), flush=True)
            time.sleep(1)
    except OSError as error:
        print("tcp failed:", error)
PY

ip netns exec server python3 tcp_pair.py server &
TCP=$!
sleep 1
ip netns exec server tcpdump -i s0 -n 'udp port 4433' >migrate.txt 2>/dev/null &
CAPTURE=$!
sleep 1
ip netns exec client python3 quic_client.py &
FIRST=$!
ip netns exec client python3 tcp_pair.py client &
SECOND=$!
sleep 3
echo "--- changing the client address"
ip netns exec client sysctl -qw net.ipv4.conf.c0.promote_secondaries=1
ip -n client addr add 10.0.0.3/24 dev c0
ip -n client addr del 10.0.0.1/24 dev c0
wait $FIRST $SECOND
sleep 1
kill $CAPTURE; wait $CAPTURE
awk '{print $3}' migrate.txt | grep '^10.0.0.[13]' | uniq -c
kill $QUIC $TCP 2>/dev/null
ip -n client addr add 10.0.0.1/24 dev c0
ip -n client addr del 10.0.0.3/24 dev c0
```

Expected: QUIC prints all eight echoes. TCP stops after about three and reports `tcp failed: timed out`. The server's capture shows QUIC packets first from `10.0.0.1` and then from `10.0.0.3`, on the same port.

The `promote_secondaries` setting keeps the new address when the old one is removed. The last two commands restore the original address.

### Break it

This client works on a perfect network:

```bash
cat > udp_echo.py <<'PY'
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("10.0.0.2", 8001))
while True:
    data, peer = sock.recvfrom(100)
    sock.sendto(data, peer)
PY
cat > naive.py <<'PY'
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.connect(("10.0.0.2", 8001))
for number in range(50):
    sock.send(str(number).encode())
    sock.recv(100)
    print(number, end=" ", flush=True)
print("done")
PY

ip netns exec client tc qdisc add dev c0 root netem loss 20%
ip netns exec server python3 udp_echo.py &
ECHO=$!
sleep 1
ip netns exec client timeout 5 python3 naive.py; echo " exit $?"
```

Expected: it prints some numbers, then hangs until `timeout` kills it with exit code 124. Explain why, then write your own fix before looking at this one:

```bash
cat > retry.py <<'PY'
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.connect(("10.0.0.2", 8001))
sock.settimeout(0.2)
retries = 0
for number in range(50):
    request = str(number).encode()
    for attempt in range(10):
        sock.send(request)
        try:
            while sock.recv(100) != request:
                pass  # a late reply to an earlier request
            break
        except TimeoutError:
            retries += 1
    else:
        raise SystemExit(f"gave up on request {number}")
print("all 50 answered, retries:", retries)
PY

ip netns exec client timeout 30 python3 retry.py
ip netns exec client tc qdisc del dev c0 root
kill $ECHO
```

Expected: all 50 answered, after some retries.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: the memcached attack on GitHub

On 28 February 2018, GitHub.com was unavailable from 17:21 to 17:26 UTC and intermittently until 17:30, because of a distributed denial-of-service attack. GitHub and Cloudflare both wrote about it.

The weakness: memcached, a cache server, supported UDP. Some instances were reachable from the public internet. Attackers could send them requests with a forged source address, so the large replies went to the victim. GitHub reported an amplification factor of up to 51,000.

```mermaid
flowchart LR
    A["Attacker, forging the victim's address"] -- "small request" --> M["Exposed memcached servers"]
    M -- "very large replies" --> V["Victim"]
```

Scale: the attack peaked at 1.35 Tbit/s and 126.9 million packets a second, from over a thousand autonomous systems.

Detection: monitoring noticed an unusual ratio of incoming to outgoing traffic at 17:21 and alerted the on-call engineer.

Response: at 17:26 GitHub changed its BGP announcements to send traffic through Akamai, which had more edge capacity and filtered the attack. Full recovery was at 17:30.

Prevention: memcached 1.5.6, released the day before, turned UDP off by default. GitHub said it would look at automating the call to its mitigation provider.

Lessons:

- A protocol with no handshake cannot tell that a source address is forged.
- An exposed internal service can become a weapon against someone else.
- QUIC's three times limit exists to stop it being used this way.
- Detection and a rehearsed rerouting plan turned this into minutes. [BGP](IP-Addressing-Subnets-NAT-and-Routing.md) was the lever.

Sources: [GitHub: February 28th DDoS incident report](https://github.blog/news-insights/company-news/ddos-incident-report/), [Cloudflare: Memcrashed](https://blog.cloudflare.com/memcrashed-major-amplification-attacks-from-port-11211/) and the [memcached 1.5.6 release notes](https://github.com/memcached/memcached/wiki/ReleaseNotes156).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Data missing, no errors | Network loss or full buffer | `nstat -az UdpRcvbufErrors`, captures at both ends |
| Messages cut short | Receive buffer smaller than the datagram | Size passed to `recv` |
| Connection refused on a later call | Nothing listening | `ss -lun` on the server |
| Silence, no error | Firewall dropping UDP | Capture at the server |
| Small messages work, large ones vanish | Fragmentation | Datagram size against path MTU |
| Browser never uses HTTP/3 | UDP 443 blocked or not announced | `Alt-Svc` header, firewall rules |
| QUIC breaks when clients change network | Load balancer routes by address | Connection ID based routing |
| UDP sessions drop after quiet periods | NAT or connection tracking timeout | Send keepalives more often |

## At scale

### Load balancing

UDP has no connection for a balancer to track, so it groups packets by addresses and ports for a while. For QUIC, route by connection ID, so that migration and port changes keep working, and check that health checks actually exercise the UDP path.

### Cost of running QUIC

TCP processing has had decades of kernel and hardware help. QUIC runs mostly in user space and encrypts each packet, so it can use more CPU for the same bytes. Batching sends and receives helps. Measure before and after.

### Observability

You cannot read QUIC on the wire. Collect from the endpoints: handshake failures, loss, round trip time, fallback to TCP and migrations. Keep structured transport logs available for sampling.

### Rolling out HTTP/3

| Step | Why |
|---|---|
| Enable at the edge or CDN first | Clients on poor networks gain most there |
| Keep HTTP/2 over TCP | Some networks block UDP |
| Compare by client group | Averages hide gains and losses |
| Treat 0-RTT carefully | Replay is possible |

### Protecting UDP services

Do not expose what need not be public. Rate limit, keep replies no larger than requests until the client is verified, and have a plan for volumetric attacks with a provider that can absorb them.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What does UDP provide, and what does it leave out?
   - Follow-up: what happens if your read buffer is too small?
2. Name three uses of UDP and why each chose it.

### Intermediate

3. How would you make a request and reply protocol over UDP reliable?
   - Follow-up: what if the server did the work but the reply was lost?
4. A service loses UDP datagrams under load. How do you find where?
5. What does QUIC give you over TCP with TLS?
   - Follow-up: what does it cost?

### Senior and staff

6. Explain head-of-line blocking in HTTP/1.1, HTTP/2 and HTTP/3.
7. How does QUIC keep a connection when the client's address changes?
   - Follow-up: what must the load balancer do?
8. Why are some UDP services useful to attackers, and how do protocols defend against it?

### Live troubleshooting

9. "After enabling HTTP/3, some users report slow first loads." Investigate.

## Answer outlines

### 1. UDP

Ports, length and a checksum on separate messages. No handshake, reliability, ordering, flow or congestion control. A short read discards the rest of the datagram.

### 2. Uses

DNS, to avoid a handshake for one small exchange. Voice and video, because late data is useless. QUIC, to build a new transport that the network will carry without kernel changes. Metrics are another, where losing a sample matters less than blocking the application.

### 3. Reliability

Request IDs, timeouts, limited retries with backoff and jitter, safe repeats or server-side de-duplication by ID, and rate control. If much of this is needed, consider TCP or QUIC.

### 4. Finding the loss

Count at the sender and receiver, capture at both ends, then check kernel counters such as `UdpRcvbufErrors` and interface drops. Loss before the capture is the network. Loss after it is the host or application.

### 5. QUIC

Fewer handshake round trips, independent streams, migration, built-in encryption and faster evolution in user space. It costs CPU, gives less visibility and can be blocked, so fallback is needed.

### 6. Head-of-line blocking

HTTP/1.1 handles one response at a time on a connection, so browsers open several. HTTP/2 multiplexes, but one lost TCP packet stalls every stream. HTTP/3 limits the stall to the streams that lost data.

### 7. Migration

Connection IDs identify the connection. The server validates the new path with a challenge and limits what it sends until then. The balancer must route by connection ID.

### 8. Amplification

No handshake means forged source addresses are accepted, and a large reply goes to the victim. Defences: require address validation, cap replies to unverified clients, keep requests at least comparable in size, disable or filter unused UDP and block spoofed traffic at the source network.

### 9. Slow first loads

Check whether those users' networks block or drop UDP 443, so the client waits before falling back. Compare by network and browser, look at handshake failures and MTU, test with HTTP/3 disabled and confirm the firewall and balancer paths.

## Quick recall

- UDP: messages, ports, checksum and nothing else.
- A successful send proves almost nothing.
- Short reads lose the rest.
- Reliability means IDs, timeouts, retries and safe repeats.
- QUIC: one round trip, separate streams, migration, encryption.
- Until an address is verified, send at most three times what arrived.

Review these after 1, 3, 7, 21 and 60 days:

1. How many bytes is the UDP header?
2. What does `connect` do on a UDP socket?
3. Which counter shows a full UDP receive buffer?
4. Why is a QUIC client's first datagram padded?
5. What is the risk of 0-RTT?
6. Which kind of blocking does QUIC not remove?
7. What identifies a QUIC connection?
8. What made the 2018 memcached attack so large?

## Wrapping up and further reading

UDP gives you a blank page, and QUIC is one carefully written answer on it. When you choose, say what you need: order, every byte, fast setup, or the freshest data. Then run the address change exercise, which is a memorable way to see what "connection" really means.

Further reading:

- [RFC 768: User Datagram Protocol](https://www.rfc-editor.org/rfc/rfc768)
- [RFC 8085: UDP usage guidelines](https://www.rfc-editor.org/rfc/rfc8085)
- [RFC 9000: QUIC](https://www.rfc-editor.org/rfc/rfc9000)
- [RFC 9001: using TLS to secure QUIC](https://www.rfc-editor.org/rfc/rfc9001)
- [RFC 9002: QUIC loss detection and congestion control](https://www.rfc-editor.org/rfc/rfc9002)
- [RFC 9114: HTTP/3](https://www.rfc-editor.org/rfc/rfc9114)
- [aioquic](https://github.com/aiortc/aioquic)
