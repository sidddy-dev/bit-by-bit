---
title: NAT Gateway Simplified
date: 2026-12-24
---

# How private servers reach the internet through a NAT Gateway

Your app server sits in a private subnet. It needs to call the Stripe API or run `apt-get update`, but you don't want to give it a public IP. How does it get out?

The usual answer on AWS is a NAT Gateway. It lets resources in a private subnet start connections to the internet, while the internet can't start connections to them.

NAT stands for Network Address Translation. On the way out, the gateway replaces the server's private IP with its own address. When the response comes back, it sends it to the right server.

## Where it sits

This is the classic setup, using a zonal public NAT Gateway.

```mermaid
flowchart LR
    subgraph vpc["VPC"]
        subgraph private["Private subnet"]
            APP["App server<br/>10.0.2.15"]
        end
        subgraph public["Public subnet"]
            NAT["NAT Gateway<br/>Elastic IP 203.0.113.20"]
        end
        IGW["Internet Gateway"]
    end
    NET["Stripe, package repos,<br/>other services"]

    APP -->|"0.0.0.0/0 to NAT"| NAT
    NAT -->|"0.0.0.0/0 to IGW"| IGW
    IGW --> NET
```

Two route table entries make this work:

| Route table | Destination | Target |
|---|---|---|
| Private subnet | `0.0.0.0/0` | NAT Gateway |
| Public subnet | `0.0.0.0/0` | Internet Gateway |

## Following one request

```mermaid
sequenceDiagram
    autonumber
    participant A as App server (10.0.2.15)
    participant N as NAT Gateway (203.0.113.20)
    participant S as Stripe API

    A->>N: Request from 10.0.2.15
    N->>N: Swap source IP and port, remember the mapping
    N->>S: Request from 203.0.113.20
    S-->>N: Response to 203.0.113.20
    N-->>A: Response to 10.0.2.15
```

The Internet Gateway is on the path too. I've left it out here to keep the translation easy to see.

Because the gateway only has mappings for connections started from inside, nobody outside can use it to reach your server. If you need inbound traffic, put a load balancer in front.

## One fixed IP for allowlists

Some banks, payment providers and partner APIs only accept requests from IP addresses they've approved in advance. That approved list is an allowlist.

An Elastic IP is a public IP on AWS that stays the same until you release it. When your private servers go out through one NAT Gateway, the outside service sees only that address.

```mermaid
flowchart LR
    A["Server A<br/>10.0.2.15"] --> N["NAT Gateway<br/>203.0.113.20"]
    B["Server B<br/>10.0.2.16"] --> N
    C["Server C<br/>10.0.3.40"] --> N
    N --> P["Partner API<br/>allows 203.0.113.20"]
```

You can add, remove or replace servers without asking the partner to change anything. If you run more than one NAT Gateway, give the partner every Elastic IP.

## Availability Zones

A zonal NAT Gateway lives in one Availability Zone. Production setups usually have one per zone, with each private subnet routing to the gateway in its own zone.

```mermaid
flowchart LR
    subgraph a["Availability Zone A"]
        PA["Private subnet A"] --> NA["NAT Gateway A"]
    end
    subgraph b["Availability Zone B"]
        PB["Private subnet B"] --> NB["NAT Gateway B"]
    end
    NA --> I["Internet Gateway"]
    NB --> I
```

AWS also offers a regional mode. You create one gateway for the VPC, it spans zones, and it doesn't need a public subnet. It has its own route table with a route to the Internet Gateway. It supports public NAT only.

## Set one up and test it

You need a VPC with an Internet Gateway, a public subnet, a private subnet and an EC2 instance in the private subnet. Replace the IDs below with yours.

```bash
export AWS_REGION=ap-south-1
PUBLIC_SUBNET=subnet-PUBLIC
PRIVATE_RT=rtb-PRIVATE
```

Allocate an Elastic IP and create the gateway:

```bash
ALLOC_ID=$(aws ec2 allocate-address --domain vpc \
  --query AllocationId --output text)

NAT_ID=$(aws ec2 create-nat-gateway --subnet-id "$PUBLIC_SUBNET" \
  --allocation-id "$ALLOC_ID" --query NatGateway.NatGatewayId --output text)

aws ec2 wait nat-gateway-available --nat-gateway-ids "$NAT_ID"
```

Point the private subnet at it. If that route table already has a default route, use `replace-route` instead.

```bash
aws ec2 create-route --route-table-id "$PRIVATE_RT" \
  --destination-cidr-block 0.0.0.0/0 --nat-gateway-id "$NAT_ID"
```

Now open a shell on the private instance, for example with Session Manager, and run:

```bash
curl https://checkip.amazonaws.com
```

You should see the Elastic IP of the NAT Gateway, not the server's `10.x` address.

When you're done testing, clean up so you stop paying for it:

```bash
aws ec2 delete-route --route-table-id "$PRIVATE_RT" --destination-cidr-block 0.0.0.0/0
aws ec2 delete-nat-gateway --nat-gateway-id "$NAT_ID"
aws ec2 wait nat-gateway-deleted --nat-gateway-ids "$NAT_ID"
aws ec2 release-address --allocation-id "$ALLOC_ID"
```

## Keeping the bill down

You pay for each hour the gateway runs and for each GB it processes. Public IPv4 addresses and traffic between zones can add to that.

Heavy traffic to S3 or DynamoDB can get expensive through NAT. Gateway VPC endpoints send it directly, at no extra charge.

```mermaid
flowchart LR
    APP["App server"] -->|"S3 and DynamoDB"| EP["Gateway VPC endpoint"]
    APP -->|"everything else"| NAT["NAT Gateway"]
```

For S3, it's one command:

```bash
aws ec2 create-vpc-endpoint --vpc-id vpc-YOURVPC \
  --service-name com.amazonaws.ap-south-1.s3 \
  --route-table-ids "$PRIVATE_RT"
```

## When it doesn't work

| Problem | Likely cause | What to check |
|---|---|---|
| `curl` times out | Missing or wrong route | Private route table points to the NAT Gateway |
| Still times out | NAT Gateway has no way out | Public subnet routes to the Internet Gateway |
| Routes look right, still blocked | Firewall rules | Instance security group outbound rules and subnet network ACLs |
| Partner rejects some requests | Another gateway's IP isn't allowlisted | Elastic IPs of all your NAT Gateways |
| Failures under heavy load | Too many connections to one destination | `ErrorPortAllocation` metric in CloudWatch |
| Idle connections drop | NAT idle timeout of 350 seconds | TCP keepalive in your application |

So the path is short: private server, NAT Gateway, Internet Gateway, internet. When something breaks, follow it in that order and check the route at each step.