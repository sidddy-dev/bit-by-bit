---
title: "High availability and disaster recovery on AWS"
date: 2026-12-29
tags: aws, reliability, disaster-recovery, availability, interview
---

A service runs in three availability zones. Then a bad script deletes a table, and every zone faithfully has the same empty table. The design was highly available and had no answer. What was missing?

The short answer: **high availability** keeps a service running when parts fail; **disaster recovery** gets it back after something high availability cannot absorb. Set two targets first: how much data you may lose (**RPO**) and how long you may be down (**RTO**).

## Why it matters

Senior design interviews almost always reach "what if the region fails?" A strong answer is shaped by targets and cost, not by adding copies of everything.

This builds on [VPC networking](../Networking/VPC-Networking-Subnets-Routing-and-Security.md), [databases](../Databases/RDS-Aurora-DynamoDB-and-ElastiCache.md) and [storage](../Storage/S3-EBS-EFS-and-Lifecycle.md).

## The pieces involved

```mermaid
flowchart LR
    B["Last good copy"] -->|"RPO: data lost"| F["Failure"]
    F -->|"RTO: time down"| R["Service restored"]
```

| Term | Meaning |
|---|---|
| Region | A geographic area with several zones |
| Availability zone | One or more data centres, isolated from the others |
| RPO | Maximum acceptable data loss, as time |
| RTO | Maximum acceptable time to recover |

## Availability arithmetic

| Availability | Downtime in 30 days |
|---|---|
| 99% | 7.2 hours |
| 99.9% | 43 minutes |
| 99.99% | 4.3 minutes |

- Parts you **all** need multiply: two dependencies at 99.9% give about 99.8%.
- **Independent** copies, where any one is enough, fail together far less often.

Copies are rarely fully independent: they share code, configuration, deployments and control planes.

## Within one region

- Run in at least two or three zones behind a load balancer.
- Use Multi-AZ databases.
- Keep servers stateless.
- Size so the remaining zones carry the load **without** having to launch anything. This is **static stability**.
- Roll out changes gradually, because change causes many outages.

## Across regions

| Strategy | What waits in the second region | Recovery | Cost |
|---|---|---|---|
| Backup and restore | Backups only | Hours | Low |
| Pilot light | Data replicated, services off | Tens of minutes | Modest |
| Warm standby | A small running copy | Minutes | Higher |
| Active-active | Full service in both | Near zero | Highest, most complex |

The times are rough and depend on your system.

Questions that decide whether it works:

- Is data copied asynchronously? Then recent writes can be lost.
- Who decides to fail over, and can they, if the primary region's tools are down?
- Are quotas, images, keys and secrets present in the other region?
- How do you return afterwards?

With two writable regions you must handle **conflicting writes**.

## Backups

Replication copies mistakes and deletions immediately. You also need **backups** with history, in another account, protected from deletion. A backup that has never been restored is a hope.

## Hands-on lab

Goal: run a restore drill and measure what you lose.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > drill.py <<'EOF'
import os, sqlite3, shutil, time

db = sqlite3.connect("live.db")
db.execute("create table orders (id integer primary key)")

def add(n):
    for _ in range(n):
        db.execute("insert into orders default values")
    db.commit()

def count(conn):
    return conn.execute("select count(*) from orders").fetchone()[0]

add(100)
with sqlite3.connect("backup.db") as backup:
    db.backup(backup)
print("backup taken at", count(db), "orders")

add(30)
shutil.copy("live.db", "replica.db")
db.execute("delete from orders")
db.commit()
shutil.copy("live.db", "replica.db")
print("after bad delete: live", count(db), "| replica", count(sqlite3.connect("replica.db")))

db.close()
start = time.perf_counter()
os.remove("live.db")
shutil.copy("backup.db", "live.db")
restored = sqlite3.connect("live.db")
print("restored", count(restored), "orders; lost", 130 - count(restored))
print(f"restore step took {time.perf_counter() - start:.3f} s")

a = 0.999
print(f"two dependencies in series: {a * a:.4%}")
print(f"two independent copies:     {1 - (1 - a) ** 2:.4%}")
EOF
python3 drill.py
```

Expected: the replica follows the live database to zero. Restoring the backup recovers 100 orders and loses the 30 written after it: that gap is your real RPO. The restore itself is instant here; in real systems, noticing, deciding and copying dominate the RTO.

### Break it

- Back up after every ten orders and see how the loss changes.
- Overwrite the backup after the delete and try to recover.
- Time the whole drill including your own decisions.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Failover did not work | Never rehearsed | Regular game days |
| Standby cannot take the load | Not scaled, quotas | Pre-provision and test |
| Traffic still goes to failed region | DNS caching or health check | Check TTL and checks |
| Restore too slow | Data size | Measure, tier by importance |
| Data differs between regions | Replication lag, conflicts | Monitor lag, define resolution |

## Production notes

- Give each service a tier with its own RPO and RTO.
- Keep a written, tested runbook.
- Inject failures deliberately, starting small.
- Monitor replication lag as a proxy for your RPO.
- Review dependencies that exist in only one region.

## Interview questions

### Basic

1. High availability or disaster recovery?
2. RPO or RTO?

### Intermediate

3. Why is replication not a backup?
4. What is static stability?

### Senior and staff

5. Design a payment service that survives a region failure.
6. How do you justify the cost of a second region?

### Scenario

7. A zone is impaired and your service is degraded although it runs in three zones. Why?

## Answer outlines

### 1. Difference

Surviving expected failures without stopping, against recovering from large ones.

### 2. Targets

Data you may lose against time you may be down.

### 3. Replication

It copies corruption and deletion at once.

### 4. Static stability

The system keeps working during a failure without needing to change anything.

### 5. Payments

Ask targets, keep a single writer per account, replicate with known lag or pay the latency of synchronous agreement, use idempotency keys, reconcile and rehearse.

### 6. Cost

Compare expected loss and obligations with the running and complexity cost, and offer cheaper strategies per tier.

### 7. Degraded

Too little spare capacity, a single zonal dependency, clients still using the bad zone, or cross zone calls timing out. Shift traffic away.

## Quick recall

- RPO is data, RTO is time.
- Series multiply.
- Replicas copy mistakes.
- Rehearse.
- Spare capacity before the failure.

Review these after 1, 3, 7, 21 and 60 days:

1. Downtime allowed at 99.9%?
2. The four DR strategies?
3. Why keep backups in another account?
4. What makes copies not independent?
5. Who decides to fail over?

## Wrapping up and further reading

Ask "what failure?" and "what target?" before proposing anything. Different answers lead to very different designs.

Further reading:

- [AWS: disaster recovery options in the cloud](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html)
- [AWS Well-Architected: reliability pillar](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html)
- [AWS Builders' Library: static stability using availability zones](https://aws.amazon.com/builders-library/static-stability-using-availability-zones/)
