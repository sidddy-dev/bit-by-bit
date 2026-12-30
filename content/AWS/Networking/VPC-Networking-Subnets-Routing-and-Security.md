---
title: "AWS VPC networking: subnets, routing and security"
date: 2026-12-29
tags: aws, networking, vpc, security, interview
---

A new service in a private subnet cannot reach a database, or the internet, or an AWS API. The security group looks fine. Where else can the packet be stopped?

The short answer: a VPC is your own private network in AWS. A packet needs a **route** to go somewhere and **permission** at each filter on the way, and the same is true for the reply.

## Why it matters

Network design and debugging come up in almost every cloud interview. The classic question is to make a three-tier application reachable, private where it should be and survivable.

This builds on [IP addressing and routing](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md).

## The pieces involved

```mermaid
flowchart TD
    I(["Internet"]) --- IGW["Internet gateway"]
    subgraph VPC["VPC 10.0.0.0/16"]
        subgraph Pub["Public subnets, one per zone"]
            LB["Load balancer"]
            NAT["NAT gateway"]
        end
        subgraph App["Private app subnets"]
            S["Services"]
        end
        subgraph Data["Private data subnets"]
            DB[("Database")]
        end
        EP["Endpoints"]
    end
    IGW --- LB
    LB --> S
    S --> DB
    S -->|outbound| NAT
    NAT --> IGW
    S -->|AWS APIs| EP
```

| Piece | Job |
|---|---|
| VPC | A private address range in one region |
| Subnet | A slice of it in **one** availability zone |
| Route table | Where packets from a subnet go |
| Internet gateway | Two-way path to the internet for public addresses |
| NAT gateway | Outbound only for private addresses |
| Security group | Firewall on a network interface |
| Network ACL | Firewall on a subnet boundary |

## Addresses and subnets

AWS reserves **five** addresses in every IPv4 subnet, so a `/24` gives 251 usable ones. Choose ranges that do not overlap other VPCs or offices, because overlapping networks are hard to connect later. Container platforms that give each pod a VPC address use them quickly.

A subnet is **public** because its route table sends `0.0.0.0/0` to an internet gateway, not because of its name. An instance there also needs a public address to use it.

## Routing

Every table has a `local` route covering the VPC. When several routes match, the **most specific** prefix wins.

```text
10.0.0.0/16      local
10.20.0.0/16     transit gateway
0.0.0.0/0        NAT gateway
```

A NAT gateway sits in one zone. For resilience use one per zone, with each private subnet routing to its own, or check AWS's current regional options.

## Security groups and network ACLs

| | Security group | Network ACL |
|---|---|---|
| Applies to | Network interface | Subnet |
| State | **Stateful**, replies are allowed | **Stateless**, replies need a rule |
| Rules | Allow only | Allow and deny |
| Evaluation | All rules together | By rule number, first match |
| Default for a custom one | No inbound, all outbound | Denies everything |

The VPC's default network ACL allows all traffic.

Let a security group allow another **group**, such as "database accepts 5432 from the app group", instead of listing addresses.

Because ACLs are stateless, a server subnet must allow replies out to the client's **ephemeral ports**, and a client subnet must allow them in.

## Reaching AWS services and other networks

| Option | Use | Note |
|---|---|---|
| Gateway endpoint | S3 and DynamoDB | A route table entry, no extra charge |
| Interface endpoint | Most other services | A private address in your subnet, charged by hour and data |
| PrivateLink | Offer one service to another VPC | Works with overlapping ranges |
| VPC peering | Two VPCs | **Not transitive**, ranges must not overlap |
| Transit gateway | Many VPCs and sites | A hub with its own route tables |
| VPN or Direct Connect | On premises | Encrypted over internet, or a dedicated link |

## Hands-on lab

Goal: see stateless and stateful filtering, and the most specific route winning.

You need Docker. This imitates the behaviour with Linux firewall rules; it does not use AWS.

```bash
docker run --rm -i --privileged ubuntu:24.04 sh <<'EOF'
apt-get update -qq >/dev/null </dev/null
apt-get install -qq -y iproute2 iptables python3 wget >/dev/null 2>&1 </dev/null || { echo "package install failed"; exit 1; }
ip netns add server
ip link add veth0 type veth peer name veth1
ip link set veth1 netns server
ip addr add 10.0.0.1/24 dev veth0
ip link set veth0 up
ip netns exec server ip addr add 10.0.0.2/24 dev veth1
ip netns exec server ip link set veth1 up
ip netns exec server python3 -m http.server 80 >/dev/null 2>&1 &
sleep 2

fetch() { wget -q -T 3 -O /dev/null http://10.0.0.2/ && echo works || echo blocked; }
fw() { ip netns exec server iptables "$@"; }

fw -P INPUT DROP
fw -P OUTPUT DROP
fw -A INPUT -p tcp --dport 80 -j ACCEPT
echo "stateless, inbound rule only:  $(fetch)"
fw -A OUTPUT -p tcp --sport 80 --dport 1024:65535 -j ACCEPT
echo "stateless, with return rule:   $(fetch)"

fw -F
fw -A INPUT -p tcp --dport 80 -j ACCEPT
fw -A OUTPUT -m conntrack --ctstate ESTABLISHED -j ACCEPT
echo "stateful:                      $(fetch)"

ip route add 10.20.0.0/16 via 10.0.0.2
ip route add 10.20.5.0/24 via 10.0.0.3
ip route get 10.20.5.9 | head -1
ip route get 10.20.9.9 | head -1
EOF
```

Expected: with only an inbound rule the request is blocked, because the reply cannot leave. Adding a return rule fixes it, and connection tracking does the same without naming ports. The `/24` route wins for `10.20.5.9` and the `/16` handles the other address.

### Break it

- Narrow the return rule to ports 1024 to 2000 and explain the result.
- Add a `DROP` rule before the `ACCEPT` for port 80, then after it, and compare.
- Delete the `/24` route and run the lookups again.

### Clean up

The container removes itself when the script ends.

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Timeout to internet from private subnet | No NAT route, NAT in a failed zone | Route table |
| Public instance unreachable | No public address, security group, route | All three |
| Timeout only one way | Network ACL missing ephemeral ports | ACL rules |
| AWS API slow or costly | Going through NAT | Add an endpoint |
| Endpoint name resolves to public address | Private DNS disabled | VPC DNS settings |
| Peered VPC unreachable | Missing route on either side | Both route tables |

A **timeout** suggests a route or filter; **connection refused** means the packet arrived and nothing was listening. VPC Flow Logs record accepted and rejected traffic, and Reachability Analyzer explains a path.

## Production notes

- Spread across at least two, usually three, zones.
- Plan addresses for the whole organisation before the first VPC.
- Watch data charges: NAT processing and traffic between zones add up.
- Manage networking as code and keep flow logs.
- Do not open administrative ports to the internet; use Session Manager.

## Interview questions

### Basic

1. What makes a subnet public?
2. Security group or network ACL?

### Intermediate

3. How does a private instance download updates?
4. Why use a gateway endpoint for S3?

### Senior and staff

5. Design networking for 50 accounts.
6. How would you reduce a large data transfer bill?

### Scenario

7. An instance cannot connect to a database in another subnet. Walk me through it.

## Answer outlines

### 1. Public

A route to an internet gateway, plus a public address on the resource.

### 2. Difference

Stateful and per interface against stateless and per subnet with deny rules.

### 3. Updates

Route to a NAT gateway in a public subnet, or use endpoints and mirrors.

### 4. S3 endpoint

Traffic stays off the NAT gateway, which saves cost and adds policy control.

### 5. Fifty accounts

Central address planning, a transit gateway with separate route tables for environments, shared egress and inspection where needed, private DNS and automation.

### 6. Bill

Measure by flow, add endpoints, keep chatty services in the same zone without losing resilience, cache and compress.

### 7. Database

Name resolution, route, source egress rules, destination security group, ACLs both ways, then whether the database listens. Use flow logs and Reachability Analyzer.

## Quick recall

- Route and permission, both directions.
- Public means a route to the internet gateway.
- Groups remember; ACLs do not.
- Most specific route wins.
- Peering is not transitive.

Review these after 1, 3, 7, 21 and 60 days:

1. Usable addresses in a `/24`?
2. Why do ACLs need ephemeral ports?
3. Gateway or interface endpoint?
4. What does a timeout suggest?
5. Why one NAT gateway per zone?

## Wrapping up and further reading

Debug in a fixed order: name, route, outbound filter, inbound filter, return path, listener.

Further reading:

- [AWS: how Amazon VPC works](https://docs.aws.amazon.com/vpc/latest/userguide/how-it-works.html)
- [AWS: security groups](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html)
- [AWS: network ACLs](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html)
- [AWS: VPC endpoints](https://docs.aws.amazon.com/vpc/latest/privatelink/concepts.html)
