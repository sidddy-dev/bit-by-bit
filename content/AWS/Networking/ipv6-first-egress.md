---
title: IPv6-first Kubernetes egress when your dependencies are still IPv4
date: 2026-12-28
---

You built an IPv6 cluster, added an egress-only internet gateway, and the NAT gateway bill barely moved. The reason is usually that the things you download most (images, source code, packages) still travel over IPv4.

The short answer: measure which destinations use NAT, move AWS traffic onto VPC endpoints, cache third-party artifacts inside AWS, send whatever is dual-stack through the egress-only gateway, and keep a small, well-understood NAT path for the rest.

This post assumes Amazon EKS with `ipFamily: ipv6`, zonal NAT gateways and private subnets.

## The pieces

```mermaid
flowchart LR
  subgraph VPC
    P[Pods, IPv6] --> N[Node, dual-stack]
    N -->|AWS APIs, ECR| IE[Interface endpoints]
    N -->|image layers| S3E[S3 gateway endpoint]
    N -->|IPv6, ::/0| EIGW[Egress-only internet gateway]
    N -->|IPv4, 0.0.0.0/0| NAT[NAT gateway]
  end
  IE --> ECR[ECR with pull-through cache]
  S3E --> S3[S3]
  EIGW --> V6[Dual-stack destinations]
  NAT --> V4[IPv4-only destinations]
  ECR --> UP[Upstream registries]
```

One EKS detail matters here. Pods get only IPv6 addresses, but when a pod calls an IPv4-only host, the node translates the connection to its own IPv4 address. It then leaves through the NAT gateway. You don't need DNS64 or NAT64 for this, and AWS advises keeping DNS64 off on pod subnets, because it can push traffic through NAT that would otherwise stay inside the VPC.

It also means flow logs show the node's address for IPv4 traffic, not the pod's.

## Step 1: Turn on the logs before you change anything

You need two sources. VPC flow logs tell you how many bytes went where. Route 53 Resolver query logs tell you which names those addresses belonged to.

```bash
aws ec2 create-flow-logs \
  --resource-type VPC --resource-ids <VPC_ID> \
  --traffic-type ALL \
  --log-destination-type s3 \
  --log-destination arn:aws:s3:::<LOG_BUCKET>/flow/ \
  --max-aggregation-interval 60 \
  --log-format '${interface-id} ${srcaddr} ${dstaddr} ${pkt-srcaddr} ${pkt-dstaddr} ${dstport} ${protocol} ${bytes} ${start} ${action} ${flow-direction} ${traffic-path} ${pkt-src-aws-service} ${pkt-dst-aws-service}'

aws route53resolver create-resolver-query-log-config \
  --name egress-audit --creator-request-id egress-audit-1 \
  --destination-arn arn:aws:s3:::<LOG_BUCKET>/dns

aws route53resolver associate-resolver-query-log-config \
  --resolver-query-log-config-id <CONFIG_ID> --resource-id <VPC_ID>
```

Collect at least one full week so you catch nightly builds, scale-ups and node replacements.

## Step 2: Find out which destinations are dual-stack

A published AAAA record is not enough, so test the connection too. Run this from a dual-stack host in the same VPC. Put one hostname per line in `hosts.txt`, taken from your DNS logs, image references and CI configuration.

```bash
#!/usr/bin/env bash
# audit-hosts.sh
printf 'host,aaaa,ipv6_connect\n'
while read -r host; do
  [ -z "$host" ] && continue
  aaaa=no; v6=no
  if dig +short AAAA "$host" | grep -q ':'; then
    aaaa=yes
    if curl -6 -sS -o /dev/null --max-time 10 "https://$host/" 2>/dev/null; then
      v6=yes
    fi
  fi
  printf '%s,%s,%s\n' "$host" "$aaaa" "$v6"
done < hosts.txt
```

Check every host in the chain, not only the first. A registry often has one name for authentication, another for manifests and a third (usually a CDN) for layers. A Git host may use separate names for clone, the API, release downloads and LFS.

GitHub is the common surprise. As of December 2026, users [report that github.com still cannot be reached over IPv6](https://github.com/orgs/community/discussions/10539), although some of its other hostnames can. Plan on clones using NAT, and rerun the script every month or so.

```mermaid
flowchart TD
  A[Destination] --> B{AWS service with a VPC endpoint?}
  B -->|yes| C[Use the endpoint]
  B -->|no| D{Can it be cached or mirrored inside AWS?}
  D -->|yes| E[Pull-through cache or package mirror]
  D -->|no| F{Works over IPv6?}
  F -->|yes| G[Egress-only internet gateway]
  F -->|no| H{Provider offers PrivateLink?}
  H -->|yes| I[PrivateLink, if the volume or risk justifies it]
  H -->|no| J[NAT gateway]
```

## Step 3: See which pulls and flows hit NAT

Load the flow logs into Athena.

```sql
CREATE EXTERNAL TABLE flow_logs (
  interface_id string, srcaddr string, dstaddr string,
  pkt_srcaddr string, pkt_dstaddr string, dstport int, protocol int,
  bytes bigint, start_time bigint, action string, flow_direction string,
  traffic_path string, pkt_src_aws_service string, pkt_dst_aws_service string
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ' '
LOCATION 's3://<LOG_BUCKET>/flow/AWSLogs/<ACCOUNT_ID>/vpcflowlogs/<REGION>/'
TBLPROPERTIES ('skip.header.line.count'='1');
```

Then look only at traffic arriving on the NAT gateway's network interfaces. That covers both directions once: requests from your nodes, and responses from the internet, which is where image and clone bytes are. Replace `10.%` with your VPC's IPv4 range.

```sql
SELECT
  IF(srcaddr LIKE '10.%', pkt_dstaddr, pkt_srcaddr) AS remote_ip,
  IF(srcaddr LIKE '10.%', pkt_dst_aws_service, pkt_src_aws_service) AS aws_service,
  SUM(bytes) / 1e9 AS gb
FROM flow_logs
WHERE interface_id IN ('<NAT_ENI_A>', '<NAT_ENI_B>')
  AND flow_direction = 'ingress'
  AND action = 'ACCEPT'
GROUP BY 1, 2
ORDER BY gb DESC
LIMIT 50;
```

Match `remote_ip` against the answers in your DNS query logs to get names. CDN addresses are shared, so treat that match as a strong hint rather than proof.

For image pulls specifically, list what is actually running and group it by registry:

```bash
kubectl get pods -A -o jsonpath='{range .items[*]}{range .spec.initContainers[*]}{.image}{"\n"}{end}{range .spec.containers[*]}{.image}{"\n"}{end}{end}' | sort | uniq -c | sort -rn
```

An image name with no registry host comes from Docker Hub. Remember CI jobs, Helm hooks and scaled-to-zero workloads, which this list can miss.

## Step 4: Add VPC endpoints

Start with the S3 gateway endpoint. It has no hourly or processing charge, and ECR stores image layers in S3, so it usually removes the most bytes.

```hcl
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = var.vpc_id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = var.private_route_table_ids
  ip_address_type   = "dualstack"

  dns_options {
    dns_record_ip_type = "dualstack"
  }
}

resource "aws_vpc_endpoint" "ecr" {
  for_each            = toset(["ecr.api", "ecr.dkr"])
  vpc_id              = var.vpc_id
  service_name        = "com.amazonaws.${var.region}.${each.key}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = var.endpoint_subnet_ids
  security_group_ids  = [var.endpoint_sg_id]
  private_dns_enabled = true
  ip_address_type     = "dualstack"

  dns_options {
    dns_record_ip_type = "dualstack"
  }
}
```

Things to watch:

- The S3 endpoint must be dual-stack. An IPv4-only one leaves IPv6 S3 traffic outside the endpoint.
- Changing the routes of an existing S3 endpoint drops open connections, so do it in a quiet window.
- The endpoint security group needs port 443 from your node addresses, over both IPv4 and IPv6.
- Over IPv6, ECR uses different names: `<ACCOUNT_ID>.dkr-ecr.<REGION>.on.aws`. Run `dig` from a node to confirm each name you use resolves to the endpoint. Don't assume private DNS covers it.
- Check that any custom kubelet credential provider configuration matches `*.dkr-ecr.*.on.aws` as well as the older name.
- Bucket and IAM policies that filter by source IP need your IPv6 ranges added.

Interface endpoints cost money, so check the break-even. In us-east-1, [NAT processing is $0.045 per GB](https://aws.amazon.com/vpc/pricing/) and [interface endpoints are $0.01 per GB](https://aws.amazon.com/privatelink/pricing/) plus about $0.01 per hour in each Availability Zone. On those figures, one endpoint in one zone needs roughly 210 GB a month to pay for itself. Below that, you may still want it for reliability or security, but not for savings. Check the rates for your own region.

## Step 5: Cache third-party images in ECR

A pull-through cache lets your nodes pull from ECR while ECR fetches from the upstream registry. It supports ECR Public, `registry.k8s.io`, Quay, Docker Hub, Azure Container Registry, GitHub Container Registry, GitLab.com, Chainguard and other ECR registries. See the [current list and authentication rules](https://docs.aws.amazon.com/AmazonECR/latest/userguide/pull-through-cache.html).

```bash
aws ecr create-pull-through-cache-rule \
  --ecr-repository-prefix k8s \
  --upstream-registry-url registry.k8s.io

# Docker Hub needs credentials in a secret whose name starts with ecr-pullthroughcache/
aws ecr create-pull-through-cache-rule \
  --ecr-repository-prefix dockerhub \
  --upstream-registry-url registry-1.docker.io \
  --credential-arn <SECRET_ARN>
```

Then change the image reference:

```yaml
# before
image: registry.k8s.io/pause:3.10
# after
image: <ACCOUNT_ID>.dkr-ecr.<REGION>.on.aws/k8s/pause:3.10
```

```mermaid
sequenceDiagram
  participant N as Node
  participant E as ECR
  participant U as Upstream
  N->>E: Request image
  alt Not cached yet
    E->>U: Fetch image
    U-->>E: Manifest and layers
  end
  E-->>N: Image (layers served from S3)
```

The first pull of an image through an interface endpoint may need a route to the internet, so keep NAT while you warm the cache. Pre-pull your critical images before a release, add lifecycle policies so storage doesn't grow forever, and pin by digest where you need exact versions.

## Step 6: Handle Git, packages and everything else

For Git, a pull-through cache won't help. Your options, from least to most work:

1. Make clones smaller with `--depth=1` or `--filter=blob:none`, and reuse a workspace cache in CI.
2. Run a read-only mirror inside the VPC. It still fetches through NAT, but once instead of once per job.
3. Use PrivateLink if your Git provider offers it, or if you host the server yourself in another VPC.

For language packages, a repository manager or AWS CodeArtifact inside AWS serves the same purpose as the image cache.

PrivateLink only works when the provider publishes an endpoint service. You cannot create one for an arbitrary public host.

Dual-stack load balancers are often listed as an egress fix, but they don't make a third-party IPv4 host reachable over IPv6. They help when you own the destination: put the internal service behind a dual-stack load balancer, ideally private and reached through PrivateLink or VPC peering, so clients never cross NAT to get to it.

## Step 7: Route the rest, and limit the damage

Each private subnet needs both default routes. Use one NAT gateway per Availability Zone and point each subnet at the one in its own zone, so a zone failure doesn't take out IPv4 egress everywhere.

```hcl
resource "aws_route" "v6" {
  for_each                    = var.private_route_table_by_az
  route_table_id              = each.value
  destination_ipv6_cidr_block = "::/0"
  egress_only_gateway_id      = var.eigw_id
}

resource "aws_route" "v4" {
  for_each               = var.private_route_table_by_az
  route_table_id         = each.value
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = var.nat_gateway_by_az[each.key]
}
```

The egress-only gateway has no hourly or processing charge, though normal data transfer charges still apply.

To lower failure risk, also:

- Add retries with backoff to clones and package installs.
- Alarm on the NAT gateway's `ErrorPortAllocation` and `PacketsDropCount` metrics.
- Check that security groups and network policies allow IPv6 egress as well as IPv4.

## Walkthrough: validate the change

1. Record a baseline week: the NAT query above, plus the CloudWatch metrics `BytesOutToDestination` and `BytesInFromDestination` for each NAT gateway.
2. Apply the endpoints, then the cache rules, then move image references for one namespace.
3. Start a fresh node, so nothing is already cached on disk, and deploy a test workload to it.
4. From a debug pod, run `curl -v https://<a-dual-stack-host>/` and confirm it connects to an IPv6 address.
5. Confirm the node's S3 traffic uses the gateway endpoint:

```sql
SELECT pkt_dst_aws_service, traffic_path, SUM(bytes) / 1e9 AS gb
FROM flow_logs
WHERE flow_direction = 'egress' AND pkt_dst_aws_service IN ('S3', 'AMAZON')
GROUP BY 1, 2
ORDER BY gb DESC;
```

On Nitro instances, `traffic_path` 7 means a gateway VPC endpoint and 8 means an internet gateway.

6. After another full week, rerun the NAT query for the same weekdays.

The result you want:

| Check | Expected after the change |
|---|---|
| Image registry addresses in the NAT query | Gone, or close to zero |
| S3 through NAT | Zero for buckets in the same region |
| NAT gateway bytes | Down by about what you moved |
| Git hosts without IPv6 | Still on NAT, lower if mirrored |
| Rejected flows and pull errors | No increase |

Compare like with like. Divide NAT bytes by the number of node launches or CI jobs, so a quiet week doesn't look like a saving. Then confirm the money moved in Cost Explorer, counting endpoint and ECR storage costs against the NAT reduction.

## Troubleshooting

| Error | Likely cause | What to check |
|---|---|---|
| `ImagePullBackOff` with a 401 or 403 | Node role or credential provider mismatch | ECR permissions, the `on.aws` image pattern |
| First cached pull fails | No route or upstream credentials | NAT route, secret name and region, service-linked role |
| Pull times out after adding an endpoint | Security group blocks 443 | Endpoint security group, IPv4 and IPv6 rules |
| Image layers still go through NAT | S3 endpoint missing from a route table | Route tables for every node subnet |
| IPv6 traffic bypasses the S3 endpoint | Endpoint is IPv4 only | Endpoint IP address type and DNS record type |
| Unexpected NAT traffic to `64:ff9b::` addresses | DNS64 enabled | Subnet DNS64 setting |
| Slow connections, then success over IPv4 | AAAA record with a broken IPv6 path | `curl -6` to the host, egress rules |

## Closing

IPv6-first does not mean IPv4-free. A good result is a NAT gateway that carries a short list of destinations you can name, each with a reason for being there. Review that list every quarter, because providers add IPv6 support without much notice.

If you have your own before and after numbers, this is the place to add them.