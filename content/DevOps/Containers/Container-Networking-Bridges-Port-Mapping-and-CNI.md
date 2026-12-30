---
title: "Container networking: bridges, port mapping and CNI"
date: 2026-12-29
tags: containers, networking, docker, cni, interview
---

Your web container listens on port 8000. From your laptop you cannot reach it until you add `-p 8944:8000`. Two containers cannot find each other by name until you create a network. What is actually happening underneath?

The short answer is that each container usually gets its own network namespace, connected to the host by a virtual cable into a virtual switch. Publishing a port adds a rule that rewrites the destination address. In Kubernetes, a plugin standard called CNI does the wiring.

## Why it matters

"Container A cannot reach container B" is a daily problem and a common interview scenario. The answer comes from knowing which namespace, which interface, which rule and which name server are involved.

This builds on [the Linux networking stack](../../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md), [namespaces](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md) and [network debugging](../../Networking/Network-Debugging-ping-mtr-ss-tcpdump-and-curl-Timing.md).

## The pieces involved

```mermaid
flowchart LR
    subgraph host["Host network namespace"]
        BR["bridge, a virtual switch"]
        NAT["NAT rules"]
        NIC["physical interface"]
    end
    A["container A: eth0"] ---|"veth pair"| BR
    B["container B: eth0"] ---|"veth pair"| BR
    BR --- NAT --- NIC
```

- A **veth pair** is two virtual interfaces joined like a cable. One end is `eth0` in the container, the other sits on the host.
- A **bridge** connects the host ends, like a switch.
- The bridge has an address, which is the containers' default gateway.
- Outgoing traffic is **masqueraded**: its source is rewritten to the host's address.

## Docker network modes

| Mode | What the container gets | Use |
|---|---|---|
| bridge (default) | Own namespace on the default bridge | Simple cases |
| User-defined bridge | Own namespace, plus name resolution between containers | Applications with several containers |
| host | The host's network namespace | Performance or host tools; no isolation, no port mapping |
| none | Only loopback | Jobs that need no network |
| overlay | A network spanning several hosts | Docker Swarm |
| `container:<name>` | Another container's namespace | Sidecars, debugging |

### Names

On a **user-defined** network, Docker runs a small DNS service at `127.0.0.11` that resolves container names. On the default bridge, names are not resolved. This is the most common reason two containers "cannot see each other".

### Ports

`EXPOSE` in a Dockerfile only documents a port. `-p` publishes it, by adding a NAT rule:

```text
-A DOCKER -d 127.0.0.1/32 -p tcp -m tcp --dport 8944 -j DNAT --to-destination 172.20.0.2:8000
```

Packets for port 8944 are redirected to the container's address. Containers on the same network reach each other on the **container** port directly and need no publishing.

`-p 8944:8000` publishes on **all** host addresses. Write `-p 127.0.0.1:8944:8000` when only your machine should reach it. Docker writes its own firewall rules, and Docker documents that published ports can bypass a host firewall such as `ufw`.

The program must listen on `0.0.0.0` inside the container. Listening on `127.0.0.1` there means only that container can connect.

On Docker Desktop, containers run inside a virtual machine, so the bridge and rules are in that machine, not on your laptop.

## CNI

The Container Network Interface is a small contract used by Kubernetes runtimes. A plugin is a program. The runtime runs it with environment variables saying what to do, `ADD` or `DEL`, and which namespace, and passes a JSON configuration on standard input. The plugin replies with the interfaces and addresses it created.

```mermaid
sequenceDiagram
    participant R as Runtime
    participant P as CNI plugin
    R->>P: ADD with namespace and config
    P->>P: create veth, attach, assign IP, add routes
    P->>R: result with the IP
    R->>P: DEL when the pod is removed
```

Plugins are chained: one creates the interface, an **IPAM** (IP address management) plugin picks the address and others add port mapping or limits.

## Networking across nodes

Kubernetes requires that every pod can reach every other pod without NAT. CNI implementations achieve this in different ways:

| Approach | How | Trade-off |
|---|---|---|
| Overlay, such as VXLAN | Pod packets are wrapped in node packets | Works anywhere; extra bytes reduce the MTU |
| Routing | Nodes learn routes to each other's pod ranges, for example by BGP | No wrapping; the network must accept the routes |
| Cloud native addresses | Pods get addresses from the cloud network | Simple routing; limited by address supply |
| eBPF data path | Programs in the kernel replace much of iptables | Fast and observable; newer kernel needed |

Which plugin is used also decides whether NetworkPolicy is enforced.

## Common mistakes

### Using localhost between containers

Each has its own loopback. Use the container or service name. Containers in one pod are the exception: they share a namespace.

### Publishing to reach a sibling container

Use the shared network and the container port.

### Listening on 127.0.0.1

The published port connects and is then refused or reset.

### Assuming the firewall protects published ports

Bind to a specific address, and test from outside.

### Ignoring MTU on overlays

Small requests work and large ones hang.

## Hands-on lab

Goal: wire network namespaces with a real CNI plugin, then watch Docker do the same.

You need Docker. The privileged containers here change networking inside the Docker host, so use your own machine.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: drive a CNI plugin by hand

```bash
cat > cni.sh <<'EOF'
export DEBIAN_FRONTEND=noninteractive
apt-get update >/dev/null 2>&1 </dev/null
apt-get install -y containernetworking-plugins iproute2 iputils-ping >/dev/null 2>&1 </dev/null

cat > /tmp/net.json <<'JSON'
{"cniVersion": "1.0.0", "name": "labnet", "type": "bridge", "bridge": "cni-lab",
 "isGateway": true,
 "ipam": {"type": "host-local", "subnet": "10.22.0.0/24",
          "routes": [{"dst": "0.0.0.0/0"}]}}
JSON
export CNI_PATH=/usr/lib/cni CNI_IFNAME=eth0
for name in one two; do
  ip netns add $name
  CNI_COMMAND=ADD CNI_CONTAINERID=$name CNI_NETNS=/var/run/netns/$name /usr/lib/cni/bridge < /tmp/net.json
  echo
done
ip -br link show type veth
ip -br addr show cni-lab
ip -n one route
ip netns exec one ping -c 2 10.22.0.3
ls /var/lib/cni/networks/labnet/
CNI_COMMAND=DEL CNI_CONTAINERID=one CNI_NETNS=/var/run/netns/one /usr/lib/cni/bridge < /tmp/net.json
ls /var/lib/cni/networks/labnet/
EOF
docker run --rm --privileged -v "$LAB/cni.sh:/cni.sh:ro" ubuntu:24.04 bash /cni.sh
```

Expected: each `ADD` prints a JSON result with an address, `10.22.0.2` then `10.22.0.3`. The ping works. A file per allocated address appears, and `DEL` removes the first one. You will also see the lab container's own `eth0`.

### Step 2: names and published ports

```bash
docker network create labnet
docker run -d --name web --network labnet -p 127.0.0.1:8944:8000 python:3.12-slim python -m http.server 8000
sleep 2
docker run --rm --network labnet python:3.12-slim python -c 'import socket; print(socket.gethostbyname("web"))'
docker run --rm python:3.12-slim python -c 'import socket; socket.gethostbyname("web")' 2>&1 | tail -1
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8944
docker port web
```

Expected: the name resolves on `labnet`, fails on the default bridge with "Name or service not known", and the published port returns 200.

### Step 3: find the NAT rule

```bash
docker run --rm --privileged --network host ubuntu:24.04 bash -c 'apt-get update >/dev/null 2>&1; apt-get install -y iptables >/dev/null 2>&1; iptables -t nat -S | grep -E "8944|MASQUERADE"'
```

Expected: a `DNAT` rule to the web container's address, and `MASQUERADE` rules for outgoing traffic.

### Break it

- Start the server with `--bind 127.0.0.1` and explain what `curl` now reports.
- Run a second container with `--network container:web` and reach the server on `127.0.0.1`.
- In step 1, set the subnet to `/30` and add three namespaces.

### Clean up

```bash
docker rm -f web
docker network rm labnet
cd /
rm -rf "$LAB"
```

## A lab scenario: the exposed database

This is hypothetical. A developer runs a database with `-p 5432:5432` on a cloud host whose firewall is managed with `ufw`, which blocks that port. A scanner finds the database anyway, because Docker's rules accept the traffic before the `ufw` rules apply.

The fix is to publish on `127.0.0.1` or not at all, use a private network between containers, and enforce filtering outside the host, for example with a cloud security group. Always check reachability from another machine. Docker's [packet filtering documentation](https://docs.docker.com/engine/network/packet-filtering-firewalls/) describes the behaviour.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Name not resolved | Default bridge, or different networks | `docker network inspect` |
| Connection refused on published port | Program bound to loopback, or not listening | `ss -lnt` inside the namespace |
| Timeout between nodes | Overlay port blocked, or routes missing | Node firewall and CNI status |
| Large transfers hang | MTU | Interface MTUs and a full size ping |
| No outbound access | Missing masquerade or forwarding | NAT rules and `ip_forward` |
| New pods get no address | IP range used up | IPAM state and subnet size |
| Intermittent DNS failures | Name server overload or conntrack | DNS metrics and table size |

A minimal container may have no network tools. Join its namespace with a debug container or `nsenter`.

## At scale

- Plan address space: pods consume addresses quickly, and ranges are hard to change.
- Watch connection tracking table use and DNS latency.
- Large iptables rule sets update slowly; IPVS or eBPF data paths help.
- Default to deny with NetworkPolicy, and check that your plugin enforces it.
- Encrypt traffic between nodes if the network is not trusted.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is a veth pair?
2. How does port publishing work?
3. Why can containers on the default bridge not resolve names?

### Deeper

4. What does a CNI plugin do?
5. How do pods on different nodes communicate?
6. Why might large requests fail while small ones succeed?

### Senior and staff

7. You are running out of pod IP addresses. What are the options?
8. How would you choose a CNI plugin?

### Live

9. "Service in container A cannot connect to container B."

## Answer outlines

### 1. veth

Two linked interfaces, one in the container's namespace and one on the host.

### 2. Publishing

A destination NAT rule from a host address and port to the container's address and port.

### 3. Default bridge

It has no embedded name service. User-defined networks do.

### 4. CNI

Creates and removes a sandbox's network on request: interface, address, routes.

### 5. Across nodes

Overlay, routed or cloud native addressing, all presenting a flat pod network without NAT.

### 6. Large requests

The path MTU is smaller than the interface assumes, often because of overlay headers, and the error messages are blocked.

### 7. Address exhaustion

Measure use, shrink waste, add secondary ranges, use prefix allocation, overlay or IPv6, or split clusters.

### 8. Choosing

Needs for policy, encryption, performance, observability, cloud integration, operations skill and upgrade path.

### 9. A to B

Confirm names and networks, resolve from inside A, connect to B's address and container port, check B is listening on the right address, then rules, then capture on both interfaces.

## Quick recall

- Namespace, veth, bridge.
- NAT out, DNAT in.
- Names need a user-defined network.
- Listen on `0.0.0.0`.
- CNI: `ADD` and `DEL`.
- Flat pod network, no NAT.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw two containers on a bridge.
2. What does `EXPOSE` do?
3. Where does `127.0.0.11` come from?
4. What does IPAM do?
5. Name two ways to connect pods across nodes.

## Wrapping up and further reading

Container networking is ordinary Linux networking arranged automatically. When something fails, ask in order: which namespace, which address, which name, which rule. Run step 1 once and CNI stops being a black box.

Further reading:

- [Docker: networking overview](https://docs.docker.com/engine/network/)
- [Docker: packet filtering and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [CNI specification](https://github.com/containernetworking/cni/blob/main/SPEC.md)
- [Kubernetes: cluster networking](https://kubernetes.io/docs/concepts/cluster-administration/networking/)
