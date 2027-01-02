---
title: "CI jobs time out at git fetch: finding the broken hop in a WireGuard egress path"
date: 2026-12-31
tags: kubernetes, networking, wireguard, ci-cd, troubleshooting, interview
---

CI jobs on your platform start failing at `git fetch` with `Connection timed out` on port 443. Each runner pod has only one way out: a WireGuard tunnel to a gateway pod, which forwards traffic to the Git server on the internet. How do you narrow down where the fault is, what do you do yourself, and how do you get it to the right owner?

The short answer: test the path one hop at a time. Check whether the runner has ever completed a handshake with its gateway, whether that gateway can reach the Git server, and whether the gateway holds the runner's public key. Then hand the owner what you proved, and say plainly what you did not. A timeout can come from a key that was never written to the gateway, even though every pod shows as running.

## Why it matters

Sending all egress through a gateway gives you one place to control and watch outbound traffic. It also gives you one path that every job depends on. Interviewers like this question because the error names the Git server, while the fault can be several hops before it.

It uses ideas from [network debugging with curl and tcpdump](../../Networking/Network-Debugging-ping-mtr-ss-tcpdump-and-curl-Timing.md), [NAT and routing](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md), [Kubernetes networking](Services-DNS-kube-proxy-and-Network-Policy.md) and [incident response](../../SRE/Incident-Response.md).

## The pieces involved

```mermaid
flowchart LR
    subgraph C["Kubernetes cluster"]
        R["Runner pod"] -->|"WireGuard, encrypted UDP"| G["Gateway pod"]
        A["Per-node networking agent"] -.->|"writes runner public keys"| G
    end
    G -->|"NAT, then HTTPS on 443"| S["Git server on the internet"]
```

The solid lines are the **data path**, which carries job traffic. The dotted line is the **control path**, which configures it.

- **WireGuard** is a VPN built into the Linux kernel. Each end of a tunnel is a **peer**, identified by a public key.
- The **gateway** keeps a table of the peers it accepts and which tunnel addresses belong to each.
- A **networking agent**, running on every node as a DaemonSet, watches for new runners and adds their public keys to that table.
- The gateway uses **NAT**, replacing the runner's private source address with its own.

## How it works

### Why a missing key looks like a timeout

A **handshake** is the two-message exchange that creates the encryption keys. The runner sends an initiation and the gateway answers.

If the gateway does not know the sender's public key, it [drops the initiation and sends nothing back](https://github.com/torvalds/linux/blob/v6.12/drivers/net/wireguard/receive.c). There is no "access denied". The runner retries every 5 seconds, and your TCP connection waits inside the tunnel until it gives up. Git reports a timeout, which looks exactly like a slow or blocked server. Some versions say only `Could not connect to server`; `curl -v` shows the timeout underneath.

Three [timers](https://www.wireguard.com/protocol/) help you read the state:

| Behaviour | Time |
|---|---|
| Retry an unanswered initiation | Every 5 seconds |
| Renew keys on a busy tunnel | About every 2 minutes |
| Reject old keys | After 3 minutes |

A tunnel with no traffic can have an old handshake and be perfectly healthy. With `persistent-keepalive` set, traffic never stops, so an old handshake means trouble.

### What the gateway forgets on restart

The peer table lives in the kernel, inside the gateway pod's network namespace. A new pod starts with an empty table, and something has to fill it again.

So if the agent has stopped doing its job:

1. Runners whose keys were already written keep working.
2. New runners never get a key, and fail.
3. A restarted gateway loses every key, and then everyone behind it fails.

The first two explain a failure that affects some jobs and not others. The third explains why "restart the gateway" can make things worse.

An agent can stop doing its job without crashing. The process is alive, the pod is `Running`, but its update loop no longer makes progress.

### Narrow it down

Start with the shape of the failure, because it points to a layer:

| What fails | Look first at |
|---|---|
| Only new runners | Whatever registers new peers |
| Runners behind one gateway, or on one node | That gateway and that node |
| Every runner | Gateway egress, the Git server, a recent change |

Then test hop by hop. The commands below need `wg`, `curl` or `tcpdump` in the pod and permission to use them. If the image lacks them, add a [debug container](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/#debugging-profiles) with `kubectl debug -it <pod> --image=<image-with-tools> --profile=netadmin -- sh`.

**1. Reproduce the real request from an affected runner.** Use the same protocol and port as the job.

```bash
kubectl exec -n <namespace> <runner-pod> -- \
  curl -sv --connect-timeout 10 -o /dev/null https://<git-server>/
```

Write `https://`. Without a scheme, `wget` and `curl` normally use plain HTTP on port 80, which tests something the job never does.

**2. Check the tunnel.**

```bash
kubectl exec -n <namespace> <runner-pod> -- wg show
```

No `latest handshake` line means this device has never completed one. `0 B received` next to a growing `sent` count means the runner is talking and nobody answers.

**3. Find the gateway this runner actually uses.** Do not assume it.

```bash
kubectl exec -n <namespace> <runner-pod> -- wg show wg0 endpoints
kubectl get pods -A -o wide --field-selector status.podIP=<endpoint-ip>
```

If the endpoint is a Service or node address, follow it to the pod behind it.

**4. Test the gateway's own way out.**

```bash
kubectl exec -n <namespace> <gateway-pod> -- \
  curl -sv --connect-timeout 10 -o /dev/null https://<git-server>/
```

A verified TLS connection and any HTTP response show that DNS, routing and TLS work from the gateway. It does not show that the gateway forwards and translates traffic for runners, which uses different firewall rules.

**5. Ask whether the gateway knows the runner.** This is often the most useful single check.

```bash
kubectl exec -n <namespace> <runner-pod> -- wg show wg0 public-key
kubectl exec -n <namespace> <gateway-pod> -- wg show wg0 peers
```

If the runner's key is not in the list, the gateway cannot accept it. Now the question is who should have added it.

**6. If the key is there, or you are not sure, watch the packets.**

```bash
kubectl exec -n <namespace> <gateway-pod> -- tcpdump -nni any udp port <listen-port>
```

A handshake initiation is a UDP packet of 148 bytes, and a response is 92 bytes.

| On the gateway you see | Meaning |
|---|---|
| Nothing | Packets are lost before the gateway: policy, firewall, route or wrong endpoint |
| 148 in, nothing out | The gateway received it and rejected it: unknown or wrong key |
| 148 in, 92 out, runner still has no handshake | The reply is lost on the way back |

On a node where you have root, WireGuard's [dynamic debug output](https://www.wireguard.com/quickstart/#debug-info) also logs `Invalid handshake initiation` for rejected ones.

Never paste `wg showconf` or `wg show wg0 dump` into a ticket. Both include the private key.

### Know what each result proves

| Result | It proves | It does not prove |
|---|---|---|
| Runner has no handshake | This runner has no working tunnel | Why, or that other runners are the same |
| Gateway reaches the Git server | The gateway's own outbound path works | Forwarding and NAT for runners |
| `wget` without `https://` fails | Port 80 fails from there | Anything about port 443 |
| Runner key missing on gateway | The gateway will reject this runner | Why the key is missing |

### Get it to the right owner

The owner is whoever runs the thing that should have written the key, not whoever runs the Git server named in the error. Declare the incident early, and do not wait to know the cause.

Send facts, limits and one clear request:

```
Impact: CI jobs fail at git fetch, connection timed out on 443, since <time>.
Scope: checked <runners>; all use gateway <pod> on <node>.
Tested: runner has never completed a handshake.
        Gateway to Git server: TLS verified, HTTP <status>.
        Runner public key is not in the gateway's peer list.
Not confirmed: why the key is missing. No packet capture yet.
Ask: please check the key-writing agent on <node> now.
Next update: <time>.
```

While the owner looks, keep checking the scope, note each change anyone makes and keep the timeline.

### Fix and verify

Before anything is restarted, save what the restart would destroy: the agent's logs, the peer lists, timestamps and, if the owner knows how, a dump of its threads.

```bash
kubectl get pods -n <namespace> -o wide --field-selector spec.nodeName=<gateway-node>
kubectl logs -n <namespace> <agent-pod> --since=3h > agent.log
```

Then the owner restarts the stalled agent. Restarting it on one affected node first limits the risk and leaves the others as evidence. A networking agent affects more than your jobs, so this is the owner's decision.

```bash
kubectl delete pod -n <namespace> <agent-pod>
```

The DaemonSet creates a replacement. Verify from the user's side: a **new** runner shows a handshake and a real `git fetch` succeeds. A healthy-looking pod is not enough.

If the restart works, you have a mitigation and a strong lead. You still do not know why the loop stopped.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Treat the timeout as a Git server problem | Test each hop | A broken tunnel gives the same error |
| Test with `wget host` | Test `https://host` | The job uses 443, not 80 |
| "The gateway can curl it, so the gateway is fine" | Also check peers, forwarding and NAT | Its own traffic takes another path |
| Restart the gateways first | Check what would refill their state | A new gateway starts with no peers |
| "All pods are Running" | Check the last successful update | A stalled loop does not crash |
| Dismiss a new error that appears after a restart | Check whether it depends on the same component | It may be a second view of one fault |
| State a likely cause as fact | Say what is proven and what is not | The owner may stop looking in the right place |

## Hands-on lab

Goal: reproduce the timeout with a stalled agent, find it hop by hop, see a gateway restart make it worse, then recover.

You need Docker on Linux kernel 5.6 or later, or Docker Desktop. The containers run on two private networks with no internet access. Only the image build downloads anything.

### Setup

```bash
LAB=$(mktemp -d) && cd "$LAB" && mkdir peers

cat > Dockerfile <<'EOF'
FROM alpine:3.24
RUN apk add --no-cache wireguard-tools iptables curl git openssl python3 tcpdump
EOF

cat > serve.py <<'EOF'
import functools, http.server, ssl, threading
site = functools.partial(http.server.SimpleHTTPRequestHandler, directory="/tmp/www")
plain = http.server.ThreadingHTTPServer(("", 80), site)
threading.Thread(target=plain.serve_forever, daemon=True).start()
secure = http.server.ThreadingHTTPServer(("", 443), site)
tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
tls.load_cert_chain("/lab/ca.pem", "/tmp/tls.key")
secure.socket = tls.wrap_socket(secure.socket, server_side=True)
secure.serve_forever()
EOF

cat > server.sh <<'EOF'
cd /tmp
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=git.lab \
  -addext subjectAltName=DNS:git.lab -keyout tls.key -out /lab/ca.pem 2>/dev/null
git init -q work
git -C work -c user.name=lab -c user.email=lab@example.com commit -q --allow-empty -m first
git clone -q --bare work www/repo.git
git -C www/repo.git update-server-info
exec python3 /lab/serve.py
EOF

cat > gateway.sh <<'EOF'
# Builds an empty WireGuard device, as a new gateway pod would have
umask 077
[ -f /tmp/key ] || wg genkey > /tmp/key
wg pubkey < /tmp/key > /lab/gateway.pub
ip link del wg0 2>/dev/null
ip link add wg0 type wireguard
wg set wg0 listen-port 51820 private-key /tmp/key
ip addr add 10.99.0.1/24 dev wg0
ip link set wg0 up
iptables -t nat -C POSTROUTING -s 10.99.0.0/24 ! -o wg0 -j MASQUERADE 2>/dev/null ||
  iptables -t nat -A POSTROUTING -s 10.99.0.0/24 ! -o wg0 -j MASQUERADE
EOF

cat > agent.sh <<'EOF'
# Stands in for the node agent: copies registered runner keys into the gateway
echo $$ > /tmp/agent.pid
while true; do
  for file in /lab/peers/*; do
    [ -f "$file" ] && read -r key ip < "$file" && wg set wg0 peer "$key" allowed-ips "$ip/32"
  done
  date +%s > /tmp/last-sync
  sleep 2
done
EOF

cat > runner.sh <<'EOF'
# usage: runner.sh <tunnel IP>
umask 077
wg genkey > /tmp/key
ip link add wg0 type wireguard
wg set wg0 private-key /tmp/key peer "$(cat /lab/gateway.pub)" \
  endpoint wg-gw:51820 allowed-ips 10.77.2.0/24 persistent-keepalive 5
ip addr add "$1/32" dev wg0
ip link set wg0 up
ip route add 10.77.2.0/24 dev wg0
echo "$(wg pubkey < /tmp/key) $1" > "/lab/peers/$(hostname)"
exec sleep infinity
EOF

docker build -q -t wglab .
docker network create --internal --subnet 10.77.1.0/24 wg-pods
docker network create --internal --subnet 10.77.2.0/24 wg-internet

docker run -d --name wg-git --network wg-internet --ip 10.77.2.10 \
  -v "$LAB:/lab" wglab sh /lab/server.sh
docker run -d --name wg-gw --network wg-pods --cap-add NET_ADMIN \
  --sysctl net.ipv4.ip_forward=1 --add-host git.lab:10.77.2.10 \
  -v "$LAB:/lab" wglab sleep infinity
docker network connect wg-internet wg-gw

runner() {  # usage: runner <name> <tunnel IP>
  docker run -d --name "$1" --hostname "$1" --network wg-pods --cap-add NET_ADMIN \
    --sysctl net.ipv4.tcp_syn_retries=2 --add-host git.lab:10.77.2.10 \
    -v "$LAB:/lab" wglab sh /lab/runner.sh "$2" >/dev/null
}
fetch() {  # usage: fetch <runner>
  echo "--- $1"
  docker exec "$1" sh -c 'rm -rf /tmp/job && git init -q /tmp/job &&
    GIT_SSL_CAINFO=/lab/ca.pem git -C /tmp/job fetch -q https://git.lab/repo.git &&
    echo "fetch ok"'
}
```

`tcp_syn_retries` is lowered only so that failures take seconds instead of minutes.

### Step 1: a healthy path

```bash
docker exec wg-gw sh /lab/gateway.sh
docker exec -d wg-gw sh /lab/agent.sh
runner wg-runner1 10.99.0.2
sleep 5
fetch wg-runner1
docker exec wg-runner1 wg show
```

Expected: `fetch ok`, and `wg show` lists a latest handshake.

### Step 2: stall the agent

`kill -STOP` freezes the process without ending it.

```bash
docker exec wg-gw sh -c 'kill -STOP $(cat /tmp/agent.pid)'
runner wg-runner2 10.99.0.3
sleep 5
fetch wg-runner1
fetch wg-runner2
```

Expected: the old runner still works. The new one fails after about 7 seconds with `Failed to connect to git.lab:443`. The exact wording depends on your Git and curl versions.

### Step 3: investigate

```bash
docker exec wg-runner2 wg show
docker exec wg-gw curl -s --cacert /lab/ca.pem -o /dev/null -w '%{http_code}\n' \
  https://git.lab/repo.git/info/refs
docker exec wg-runner2 wg show wg0 public-key
docker exec wg-gw wg show wg0 peers
docker exec wg-gw timeout 12 tcpdump -nni eth0 -c 2 udp port 51820 and host wg-runner2
docker exec wg-gw sh -c 'grep State /proc/$(cat /tmp/agent.pid)/status
  echo "seconds since last sync: $(($(date +%s) - $(cat /tmp/last-sync)))"'
```

Expected: no handshake on the new runner, `200` from the gateway, the new runner's key missing from the peer list, 148-byte packets with no reply, and an agent in state `T` (stopped) whose last sync is getting older.

### Step 4: restart the gateway

```bash
docker exec wg-gw sh /lab/gateway.sh
docker exec wg-gw wg show wg0 peers
fetch wg-runner1
docker exec wg-runner1 wg show wg0 latest-handshakes
```

Expected: the peer list is empty and the runner that used to work now fails. It still shows an old handshake time, not zero. "Never" and "not recently" are different clues.

### Step 5: fix

```bash
docker exec wg-gw sh -c 'kill -9 $(cat /tmp/agent.pid)'
docker exec -d wg-gw sh /lab/agent.sh
sleep 20
fetch wg-runner1
fetch wg-runner2
```

Expected: both print `fetch ok`, with no change to the runners.

### Break it

A gateway that can reach the server but does not translate runner traffic:

```bash
docker exec wg-gw iptables -t nat -D POSTROUTING -s 10.99.0.0/24 ! -o wg0 -j MASQUERADE
docker exec wg-gw curl -s --cacert /lab/ca.pem -o /dev/null -w '%{http_code}\n' \
  https://git.lab/repo.git/info/refs
fetch wg-runner1
docker exec wg-gw iptables -t nat -A POSTROUTING -s 10.99.0.0/24 ! -o wg0 -j MASQUERADE
```

The gateway prints `200` and the runner still fails, although its handshake is fine.

A test on the wrong port:

```bash
docker exec wg-gw iptables -A FORWARD -p tcp --dport 443 -j DROP
docker exec wg-runner1 wget -q -T 5 -O /dev/null git.lab/repo.git/info/refs && echo "wget ok"
fetch wg-runner1
docker exec wg-gw iptables -D FORWARD -p tcp --dport 443 -j DROP
```

`wget` succeeds on port 80 while the fetch on 443 fails.

### Clean up

```bash
docker rm -f wg-runner1 wg-runner2 wg-gw wg-git
docker network rm wg-pods wg-internet
docker image rm wglab
cd / && rm -rf "$LAB"
```

## A practice scenario

Jobs begin timing out at `git fetch`. An affected runner shows that it has never completed a handshake. Its gateway can reach the Git server over TLS, so the search narrows to the tunnel. Someone restarts the gateways. It does not help, and one replacement never becomes ready, with a networking error that is easy to set aside.

The clue is that the gateways depend on someone else to fill in their keys. The agent that does this is running but its update loop has stopped making progress. Restarting it lets the replacement gateway finish starting, writes the keys again and brings the runners back.

Why the loop stalled stays unknown, because nothing recorded it. The lesson: find the component that owns the state, watch whether it is making progress, and keep enough diagnostics to explain it afterwards.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Never a handshake, others fine | Runner's key not added | Gateway peer list, the agent |
| Never a handshake, all runners | Gateway unreachable or wrong key | Endpoint, network policy, tcpdump |
| Old handshake, was working | Gateway replaced or path changed | Gateway age and peer list |
| Handshake fine, everything times out | Forwarding, NAT or return route | `ip_forward`, firewall counters |
| Handshake fine, small requests work, large ones hang | MTU too large for the tunnel | `ping -M do -s <size>` through it |
| Handshake fine, name lookup fails | DNS not reachable through the tunnel | Resolver and allowed IPs |
| Gateway itself cannot reach the server | Egress or provider problem | DNS, route, cloud firewall |

`allowed-ips` also matters. It decides which destinations go into the tunnel and which source addresses the other side accepts, so a wrong range drops traffic on a working tunnel.

## At scale

**Detect it from the user's side.** A scheduled check should start a **new** runner and fetch over HTTPS. A long-lived test pod keeps its old key and stays green while every new job fails.

**Alert on handshake age, with care.** The [WireGuard exporter](https://github.com/MindFlavor/prometheus_wireguard_exporter) gives the time of the last handshake, so an age alert looks like this (not run here):

```promql
time() - wireguard_latest_handshake_seconds > 300
```

- It needs `persistent-keepalive`, or idle tunnels will alert.
- A peer that was never added has no series on the gateway. Measure from the runner side, or compare the number of expected peers with the number configured.
- Peers that never completed a handshake report zero, so give new ones a few minutes before alerting.
- Remove peers for finished runners, or their ages alert for ever.

**Watch progress, not just the process.** Have the agent export the time of its last successful update. A liveness probe can restart a loop that has not turned for several minutes. Base it on the loop turning, not on a remote service answering, or an outage elsewhere restarts every agent at once.

**Be able to explain a stall.** Keep low-volume logs of each update cycle, and a way to raise the log level without restarting.

**Page on the first failures.** Job errors and canary results should reach on-call without waiting for users to report them.

**Question the design.** A WireGuard gateway gives you control and isolation, but you own the key distribution. A cloud NAT gateway has no keys to program and less to operate. It costs money per gigabyte, has [its own limits](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md) and may not give you the isolation or policy you built the gateway for.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What does the latest handshake in `wg show` tell you, and what does it not tell you?
2. Why does a runner with an unknown key see a timeout and not an error?

### Deeper

3. CI jobs fail at `git fetch` with a connection timeout on 443. Runners reach the internet only through a WireGuard gateway. How do you narrow down the fault, what do you do yourself and how do you get it to the right owner?
4. `curl` from the gateway works. What have you proved?
5. You restart the gateway pods and more jobs fail. Why might that be?

### Senior and staff

6. You do not know the root cause and users are blocked. How do you escalate?
7. How would you detect this before users do?
8. Would you keep the WireGuard gateway or move to a managed NAT gateway?

## Answer outlines

### 1. Latest handshake

When the two ends last agreed keys. None means never on this device. It does not prove that forwarding, NAT, DNS or the application work.

### 2. Silence

WireGuard does not answer a peer it does not know. The TCP connection waits for a tunnel that never forms.

### 3. The timeout

Establish the scope: new or all runners, one gateway or all, any recent change. Reproduce with the same protocol and port. Check the runner's handshake, identify its gateway, test that gateway's way out, then compare the runner's key with the gateway's peers. Capture packets if still unsure. Send the owner of the key-writing component the evidence, the gaps and a clear request. Save state before restarts and confirm recovery with a real fetch from a new runner.

- Follow-up: what if the key is present? Capture on both ends and check the key and endpoint on each side.
- Follow-up: what did your tests not cover? Forwarding and NAT, other gateways and why the state was wrong.

### 4. What `curl` proves

The gateway's own traffic can resolve, connect, verify TLS and get a response. Forwarded traffic takes other firewall and NAT rules, so it is untested.

### 5. Restart made it worse

The peer table is runtime state. The new pod started empty and whatever should refill it was not working, so runners that had keys lost them.

### 6. Escalating without a cause

Declare the incident, name the failing hop, list tests and results, say what is unconfirmed, make one request and give a time for the next update. Do not wait for certainty, and do not present a guess as fact.

### 7. Early detection

An HTTPS fetch from a fresh runner, the job failure rate by error, the agent's last successful update, expected against configured peers and handshake age with keepalives.

### 8. Gateway or NAT

Start from why the gateway exists. If you only need outbound access from known addresses, a managed NAT gateway removes moving parts. If you need per-workload isolation or policy, check what would replace it. Compare cost, limits, failure modes and migration risk.

## Quick recall

- Test each hop with the real protocol and port.
- An unknown key gets silence, so it looks like a timeout.
- A new gateway pod has no peers until something adds them.
- Running is not the same as making progress.
- Report what is proven, what is not and what you need.

Review these after 1, 3, 7, 21 and 60 days:

1. Which single check shows that the gateway will reject a runner?
2. Why can old runners work while new ones fail?
3. What does `curl` from the gateway leave untested?
4. What do 148 bytes in and nothing out mean?
5. Why can a handshake age alert miss a missing peer?

## Wrapping up and further reading

An error names the destination, not the broken hop. Run the lab up to step 4 and watch a harmless-looking restart widen the failure.

Further reading:

- [WireGuard: protocol and timers](https://www.wireguard.com/protocol/)
- [WireGuard: quick start, keepalives and debug output](https://www.wireguard.com/quickstart/)
- [Linux source: how WireGuard handles received handshakes](https://github.com/torvalds/linux/blob/v6.12/drivers/net/wireguard/receive.c)
- [Kubernetes: debugging profiles](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/#debugging-profiles)
- [Prometheus WireGuard exporter](https://github.com/MindFlavor/prometheus_wireguard_exporter)
