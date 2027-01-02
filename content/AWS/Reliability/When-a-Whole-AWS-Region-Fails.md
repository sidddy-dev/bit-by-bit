---
title: "An AWS region is failing: is it you, and what can you still do?"
date: 2027-01-02
tags: aws, sre, disaster-recovery, kubernetes, troubleshooting, interview
---

Canaries report HTTP and DNS failures on several Kubernetes clusters in one AWS region. `kubectl` is slow or times out, and some customer sites are down. What do you do first, how do you decide whether the fault is yours or AWS's, and what can you still do for customers?

The short answer: treat it as one large incident, not many small ones. Compare the failing region with a healthy one, using your own evidence and AWS Health. If it is the region, stop automation that could delete or replace things, tell customers, and serve what you can from outside the region. You can move a service only if its data and everything else it needs already exist somewhere else.

## Why it matters

Most incidents are solved by fixing something. In a regional failure you often cannot fix anything, and what matters is what you prepared before. Interviewers use it to see whether you know the difference between high availability and disaster recovery, and whether you can make decisions with little information.

This builds on [high availability and disaster recovery](High-Availability-and-Disaster-Recovery.md), [multi-region active-active design](../../Software%20Engineering/System%20Design/Design-Multi-Region-Active-Active.md) and [incident response](../../SRE/Incident-Response.md).

## The pieces involved

```mermaid
flowchart LR
    U["Visitors"] --> E["DNS and CDN, outside the region"]
    E --> LB
    subgraph A["Failing region"]
        LB["Load balancers"] --> K["Kubernetes cluster"]
        K --> D[("Database and files")]
        D --> B1[("Local backups")]
        API["Regional AWS APIs"]
    end
    subgraph H["Healthy region"]
        B2[("Copies, if you made them")]
    end
    D -.-> B2
    T["Your deploy and support tools"] --> API
```

A region is a geographic area. It contains Availability Zones (AZs), which are separate groups of data centres. A Multi-AZ design survives the loss of part of a region. It does not help if the region as a whole cannot serve you.

AWS separates the control plane, the APIs that create and change things, from the data plane, which does the serving. This is not the same as the Kubernetes control plane, although a cluster's API server plays that role for the cluster.

The dotted line is the important one. If that copy does not exist, nothing on the right can bring your data back.

## How it works

### The first fifteen minutes

1. Declare an incident and name one person to lead it.
2. Find the scope: which regions, clusters, services and customers.
3. Freeze deployments to the region. Pause jobs that clean up, replace or scale resources, because they may act on wrong information.
4. Check AWS Health and open a support case.
5. Post a first update. Say what you know and when you will write again.

Avoid restarting, redeploying or deleting in the region to see whether it helps. A component that is running on old information may not be able to start again.

### Is it yours or AWS's?

Start with how widely it is failing:

```mermaid
flowchart TD
    A["Something is down"] --> B{"One pod or node, or many?"}
    B -- One --> C["Investigate that pod or node"]
    B -- Many --> D{"One cluster, or several?"}
    D -- One --> E["Check that cluster and its recent changes"]
    D -- Several --> F{"Same region, while other regions work?"}
    F -- No --> G["Suspect what they share: your change or a global service"]
    F -- Yes --> H["Check regional APIs and AWS Health, declare a regional incident"]
```

Then run the same read-only checks against the failing region and a healthy one. The healthy one is your control: if a command works there and hangs here, your laptop and permissions are unlikely to be the problem.

```bash
BAD=<failing-region>
GOOD=<healthy-region>

aws sts get-caller-identity --region "$BAD"
aws sts get-caller-identity --region "$GOOD"

aws ec2 describe-availability-zones --region "$BAD" \
  --query 'AvailabilityZones[].[ZoneName,State,Messages[0].Message]' --output table

aws eks describe-cluster --region "$BAD" --name <cluster> --query cluster.status

aws health describe-events --region us-east-1 \
  --filter "regions=$BAD,eventStatusCodes=open"

kubectl --context <context> --request-timeout=10s get --raw='/readyz?verbose'
kubectl --context <context> --request-timeout=10s get nodes -L topology.kubernetes.io/zone
```

The `aws health` command needs a paid support plan that includes the Health API. Without one, use the AWS Health Dashboard in a browser.

A public status page can lag behind what you see. If your own evidence is clear, act on it without waiting. The reverse also holds: a healthy status page does not prove the fault is yours.

Look honestly for your own cause as well. Did a change of yours go out to that region? Do the failing clusters share an image, a configuration or a certificate that the healthy ones do not?

### Why kubectl stops working

Reaching a cluster needs more than a healthy cluster:

- The cluster's API endpoint must answer.
- Your login must work. On EKS, the token is a signed request to AWS STS `GetCallerIdentity`, which the cluster checks with STS.
- Commands such as `aws eks update-kubeconfig` call the regional EKS API.

So break-glass access, meaning your emergency way in, can fail for the same reason as normal access if it relies on the failing region. Find that out in a drill, and keep kubeconfig entries ready before you need them.

### Why pods do not just move

Kubernetes moves pods between the nodes of one cluster. It never moves them to another region.

Inside the cluster it may not move them either. The node controller is the part that reacts to unhealthy nodes. If every zone is completely unhealthy, it assumes the connection between control plane and nodes is broken and evicts nothing. If one zone is still healthy, evicted pods need spare room there, and adding nodes needs AWS APIs that may be failing. An EBS volume stays in its own zone.

For a single impaired zone, EKS offers zonal shift, which moves traffic away from it. That does not help with a whole region.

### Why Multi-AZ may not save you

Many AWS services are designed to survive the loss of one zone, not two. S3 Standard is designed to keep data when one zone is lost. Aurora keeps six copies of data across three zones, and needs four of them to write and three to read. Lose two zones and only two copies are reachable.

Backups and snapshots in the same region may be unreachable too, even if they are safe.

### What you can still do for customers

Sort customers or services by what already exists outside the region:

| What exists elsewhere | What you can do |
|---|---|
| Replicated data and a standby | Fail over, after checking how far behind it is |
| Copied backups and infrastructure code | Rebuild and restore, and say how much recent data is missing |
| Infrastructure code only | Offer a new, empty environment, if the customer wants it |
| Nothing | Protect what is there, serve what you can, keep them informed and wait |

Be careful with the third row. If the customer starts writing new data elsewhere, you will have two diverging copies when the region returns. Agree beforehand which one wins and how to merge.

Some help works from outside the region:

- A CDN can keep serving pages it has already cached. CloudFront serves an expired copy when the origin returns a 5xx error, and the `stale-if-error` directive controls for how long, up to the maximum TTL.
- A maintenance page and your status page, hosted somewhere else, tell visitors what is happening.
- DNS can point traffic elsewhere. Records served by Route 53 keep resolving from its global data plane, but changing records uses a control plane in `us-east-1`. Health-check failover that you set up earlier does not need that change.
- Your own tools should skip the failed region, so one region cannot block releases or updates everywhere else.

### Fail over when you have copies

For Aurora Global Database, use failover, not switchover. Switchover expects both sides to be healthy. Check the replication lag first, because `--allow-data-loss` means what it says.

```bash
aws rds failover-global-cluster --region "$GOOD" \
  --global-cluster-identifier <global-cluster-id> \
  --target-db-cluster-identifier <secondary-cluster-arn> \
  --allow-data-loss
```

For EFS replication, deleting the replication configuration makes the destination file system writable, which can take several minutes. Amazon says the replication keeps a 15 minute RPO for most file systems. RPO, or recovery point objective, is how much recent data you can afford to lose.

Data is not enough on its own. The other region also needs container images, secrets, encryption keys, certificates, service quotas and anything your jobs normally push to servers, such as access keys.

### When the region comes back

Do not switch back in a hurry. Check the data, reconcile anything written elsewhere, look for half-finished jobs and only then let automation run again. Move back as a planned change.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Debugging each node separately | Check the scope first | One regional cause looks like many faults |
| Waiting for the status page | Act on your own evidence | It can lag |
| Restarting things in the region | Leave running things alone | They may not come back |
| Leaving cleanup jobs running | Pause them | Errors can be read as "safe to delete" |
| Calling Multi-AZ disaster recovery | Plan for losing the region | Zones share the region |
| Treating a replica as a backup | Keep point-in-time backups too | Replication copies deletions and corruption |
| Promising a recovery time you never tested | Say what you know | Trust is harder to restore than service |

## Hands-on lab

Goal: lose a pretend region, keep serving a cached page, then restore in another place and count what you lost.

You need Docker and port 18080 free. Region A is a database, a web server and a backup volume. Region B is a second backup volume. The edge is a caching nginx that sits outside both. It is a model, not AWS. Use bash, and keep the same shell for every step.

### Set up

```bash
docker network create drlab
docker volume create drlab-a-backups
docker volume create drlab-b-backups
LAB=$(mktemp -d)
echo '<h1>Shop is open</h1>' > "$LAB/index.html"
echo '<h1>We are working on it</h1>' > "$LAB/maintenance.html"
cat > "$LAB/edge.conf" <<'EOF'
proxy_cache_path /tmp/cache keys_zone=pages:1m;
server {
  listen 80;
  location / {
    proxy_pass http://drlab-web-a;
    proxy_connect_timeout 2s;
    proxy_cache pages;
    proxy_cache_valid 200 2s;
    proxy_cache_use_stale error timeout http_500 http_502 http_503 http_504;
    add_header X-Cache $upstream_cache_status always;
    error_page 502 504 =503 /maintenance.html;
  }
  location = /maintenance.html { internal; root /etc/nginx/static; }
}
EOF

docker run -d --name drlab-db-a --network drlab -e POSTGRES_PASSWORD=lab \
  -v drlab-a-backups:/backups postgres:16-alpine
docker run -d --name drlab-web-a --network drlab \
  -v "$LAB/index.html:/usr/share/nginx/html/index.html:ro" nginx:alpine
docker run -d --name drlab-edge --network drlab -p 127.0.0.1:18080:80 \
  -v "$LAB/edge.conf:/etc/nginx/conf.d/default.conf:ro" \
  -v "$LAB/maintenance.html:/etc/nginx/static/maintenance.html:ro" nginx:alpine

sql() { docker exec "drlab-db-$1" psql -U postgres -tAc "$2"; }
until docker exec drlab-db-a pg_isready -h 127.0.0.1 -U postgres >/dev/null; do sleep 1; done
```

### Steps

1. A normal day: take some orders, visit the site and back up in region A.

```bash
sql a 'CREATE TABLE orders (id serial PRIMARY KEY, placed_at timestamptz DEFAULT now())'
sql a 'INSERT INTO orders (placed_at) SELECT now() FROM generate_series(1,100)'
curl -si http://127.0.0.1:18080/ | grep -E 'HTTP|X-Cache|<h1>'
docker exec drlab-db-a pg_dump -U postgres -f /backups/shop.sql postgres
```

2. Copy the backup to region B.

```bash
docker run --rm -v drlab-a-backups:/from:ro -v drlab-b-backups:/to \
  postgres:16-alpine cp /from/shop.sql /to/
```

3. More orders arrive after the copy.

```bash
sql a 'INSERT INTO orders (placed_at) SELECT now() FROM generate_series(1,20)'
sql a 'SELECT count(*) FROM orders'
```

4. Lose region A, including its local backup.

```bash
docker rm -f -v drlab-db-a drlab-web-a
docker volume rm drlab-a-backups
sleep 3
```

5. Visit a page that was cached, then one that never was.

```bash
curl -si http://127.0.0.1:18080/ | grep -E 'HTTP|X-Cache|<h1>'
curl -si http://127.0.0.1:18080/never-visited | grep -E 'HTTP|X-Cache|<h1>'
```

Expected: the first returns 200 with `X-Cache: STALE`. The second returns 503 with the maintenance page.

### Fix

Restore in region B and count the orders:

```bash
start=$(date +%s)
docker run -d --name drlab-db-b --network drlab -e POSTGRES_PASSWORD=lab \
  -v drlab-b-backups:/backups postgres:16-alpine
until docker exec drlab-db-b pg_isready -h 127.0.0.1 -U postgres >/dev/null; do sleep 1; done
sql b '\i /backups/shop.sql' >/dev/null
echo "restored in $(( $(date +%s) - start )) seconds"
sql b 'SELECT count(*) FROM orders'
```

Expected: 100 orders, not 120. The missing 20 are your real recovery point, and the time taken is the database part of your recovery time. A real recovery also has to restore the application and move traffic.

### Break it

Restart the edge while the origin is gone:

```bash
docker restart drlab-edge
sleep 2
docker logs drlab-edge 2>&1 | grep -m1 'host not found'
curl -s -m 3 http://127.0.0.1:18080/ || echo 'edge is down'
```

Expected: nginx cannot resolve its origin at start-up and does not come back, so even the cached page is lost.

Then think about step 2. Without it, region B has an empty volume and there is nothing to restore.

### Clean up

```bash
docker rm -f -v drlab-db-b drlab-edge
docker volume rm drlab-b-backups
docker network rm drlab
rm -rf "$LAB"
```

## A practice scenario

This story is built for practice.

Pods are failing on one cluster and it looks like bad nodes. Then canaries fail for HTTP and DNS on other clusters, and `kubectl` begins to time out.

The clue is that everything failing is in one region while other regions are fine, and regional APIs are now erroring too. Someone stops replacing nodes and declares a regional incident.

Some services have a replica elsewhere and are failed over. Others have their database and backups only in the failing region. For them, the team serves cached pages and a maintenance page, offers an empty environment where the customer wants one, and waits.

The lesson is that recovery is decided before the incident. During it, you only find out what you prepared.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Many nodes `NotReady` in one region | Zone or regional problem | Zones of the failing nodes, AWS Health |
| `kubectl` times out | API endpoint or network | `/readyz` with a timeout, other regions |
| `kubectl` says unauthorized | Login depends on a failing service | STS in that region |
| New environment will not build | Missing images, secrets, quotas | What the build pulls from the failed region |
| Releases fail in healthy regions | Shared tooling calls the failed region | Where the pipeline stops, skip lists |
| Cached pages disappear | Cache lifetime ended or edge restarted | `stale-if-error`, maximum TTL |

## At scale

Agree two targets for each service: the recovery point objective, and the recovery time objective (RTO), which is how long it may take to be back. Then choose the cheapest design that meets them.

| Strategy | Ready in the second region | Recovery, roughly | Cost |
|---|---|---|---|
| Backup and restore | Copied backups | Hours | Low |
| Pilot light | Live data copy, compute off | Tens of minutes | Medium |
| Warm standby | A small running copy | Minutes | High |
| Active-active | Full service in both | Close to zero | Highest |

- Copy backups to another region and another account, with keys that work there.
- Keep environments as code, and prove that they build without the first region.
- Alert from outside the region you are watching.
- Rehearse a full restore and time it.
- Tell customers plainly what is copied elsewhere and what is not.

The trade-off: a second region costs money and adds complexity, and replication usually lags a little. Not every service needs it. Someone should choose that on purpose, and the customer should know.

## Interview questions

### Core

1. What is the difference between an Availability Zone and a region?
2. What do RPO and RTO mean?

### Intermediate

3. Why is Multi-AZ not disaster recovery for a region?
4. Why might `kubectl` fail even though the cluster is running?

### Senior

5. Canaries fail across several clusters in one region and `kubectl` times out. What do you do first, how do you decide whose fault it is, and what can you still do for customers?
6. There is no copy of the data outside the region. What do you tell the customer, and what do you do?
7. How would you design recovery for a platform with many customers who pay for different levels of protection?

Follow-ups: What if AWS Health shows nothing? What could go wrong if you build empty environments elsewhere? How would you switch back?

## Answer outlines

### 1. Zone and region

A region contains several zones. Zones are separate from each other but belong to one region.

### 2. RPO and RTO

How much data you can lose, and how long recovery may take.

### 3. Multi-AZ

It covers losing part of a region. Backups, APIs and replicas in that region share its fate.

### 4. kubectl

The endpoint, the token check through STS, or the EKS API used to set up access may be failing.

### 5. The incident

Declare, scope, freeze risky automation, compare with a healthy region, check AWS Health, open a case and communicate. Then group customers by what exists elsewhere: fail over, restore, offer an empty environment or wait.

### 6. No copy

Say so plainly, protect what exists, serve cached and maintenance pages, avoid destructive actions and agree how to merge if they start again elsewhere.

### 7. Tiers

Define RPO and RTO per tier, automate copies and environment builds, prioritise the order of recovery, check capacity and quotas and rehearse.

## Quick recall

- Scope first, then cause.
- Compare with a healthy region.
- Freeze anything that can delete.
- No copy elsewhere, no recovery elsewhere.
- Rehearsed restores are the only proven ones.

Review after 1, 3, 7, 21 and 60 days:

1. What do you do before debugging in a regional incident?
2. What three things does `kubectl` on EKS depend on?
3. Why can losing two zones stop Aurora?
4. Why is switchover the wrong choice in an outage?
5. What is the risk of building an empty environment elsewhere?

## Wrapping up and further reading

In a regional failure your calm first steps protect what survives, and your earlier preparation decides what comes back. Ask of every service: if this region vanished today, what would I restore, from where and how long would it take?

Further reading:

- [AWS: disaster recovery options in the cloud](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html)
- [AWS: global services and fault isolation](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/global-services.html)
- [AWS: Aurora Global Database switchover and failover](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database-disaster-recovery.html)
- [AWS: the Aurora storage engine](https://aws.amazon.com/blogs/database/introducing-the-aurora-storage-engine/)
- [AWS: EFS replication](https://docs.aws.amazon.com/efs/latest/ug/efs-replication.html)
- [AWS: deleting EFS replication configurations](https://docs.aws.amazon.com/efs/latest/ug/delete-replications.html)
- [AWS: S3 data protection across zones](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DataDurability.html)
- [AWS: CloudFront and error responses from your origin](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/HTTPStatusCodes.html)
- [AWS: EKS zonal shift](https://docs.aws.amazon.com/eks/latest/userguide/zone-shift.html)
- [AWS: Health API](https://docs.aws.amazon.com/health/latest/ug/health-api.html)
- [AWS IAM Authenticator: how cluster login works](https://github.com/kubernetes-sigs/aws-iam-authenticator)
- [Kubernetes: nodes and eviction during zone failures](https://kubernetes.io/docs/concepts/architecture/nodes/)
