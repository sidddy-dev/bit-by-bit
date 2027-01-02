---
title: "Too many connections for database, but the server has room"
date: 2027-01-02
tags: databases, postgresql, kubernetes, connection-pooling, troubleshooting, interview
---

You turn on worker pods for a service through its Helm chart. Soon after, backend pods fail with `FATAL: too many connections for database`, although the database server's overall limit is far from reached. What do you check, how do you work out the right numbers, and how do you fix it?

The short answer: PostgreSQL has more than one connection limit, and this message names the one on a single database. Every pod holds its own pool, so adding pods adds connections. Work out the most connections the service can open at its busiest moment, including during a rollout, then shrink the pools, raise the database limit, or both.

## Why it matters

This failure often appears after an ordinary change: more replicas, a new worker deployment, a bigger pool or autoscaling. Interviewers like it because the obvious answer, raise `max_connections`, does not touch the limit that was hit.

This builds on [capacity planning](../SRE/Capacity-Planning-and-Load-Testing.md), [managed databases on AWS](../AWS/Databases/RDS-Aurora-DynamoDB-and-ElastiCache.md) and [deployment strategies](../DevOps/CI-CD/Deployment-Strategies-and-Rollback.md).

## The pieces involved

```mermaid
flowchart LR
    B["Backend pods, each with pools"] --> D[("Database: its own limit")]
    W["Worker pods, each with pools"] --> D
    O["Migrations, admin tools, monitoring"] --> D
    D --- S["PostgreSQL server: max_connections"]
```

A connection pool is a set of open database connections that an application keeps and reuses. Each pod has its own, and some applications have more than one per pod. HikariCP is a common pool for Java services.

The database does not know about your pods or pools. It only counts connections, and refuses the next one when a limit is reached.

## How it works

### Which limit did you hit?

The error message tells you:

| Message | Limit | Set with |
|---|---|---|
| `too many connections for database "x"` | One database | `ALTER DATABASE ... CONNECTION LIMIT` |
| `too many connections for role "x"` | One user | `ALTER ROLE ... CONNECTION LIMIT` |
| `remaining connection slots are reserved ...` | Server, apart from reserved slots | `max_connections` |
| `sorry, too many clients already` | Server, completely full | `max_connections` |

The first limit reached wins. A database limit of `-1` means no limit of its own.

Superusers are not held to the database limit. So a test with an administrator account can succeed while your application is refused.

### Investigate

Connect to a different database, such as `postgres`, so that you are not blocked by the full one. These only read:

```sql
SELECT datname, datconnlimit FROM pg_database;
SELECT rolname, rolconnlimit FROM pg_roles WHERE rolconnlimit <> -1;
SHOW max_connections;
SHOW superuser_reserved_connections;

SELECT datname, usename, application_name, client_addr, state, count(*)
FROM pg_stat_activity
GROUP BY 1, 2, 3, 4, 5
ORDER BY 6 DESC;
```

Match `client_addr` to pod addresses to see who holds what. If there is a pooler or address translation in between, you see its address, so set `application_name` in each service's connection settings. A user without monitoring rights cannot see the state of other users' sessions.

On the Kubernetes side, find out what changed and how many pods there are:

```bash
kubectl -n <namespace> get deploy,hpa
kubectl -n <namespace> get pods -o wide
kubectl -n <namespace> logs -l <app-label> --since=1h --prefix --tail=-1 | grep 'too many connections'
helm -n <namespace> history <release>
helm -n <namespace> get values <release> --all
```

Selecting by label matters: `kubectl logs deploy/<name>` reads only one pod.

Do not be misled by many `idle` connections. HikariCP keeps its pool at the maximum size by default, even when nothing is happening, because `minimumIdle` equals `maximumPoolSize`. Look at how many connections are busy at peak, using the pool's active and pending metrics, to decide whether the pool is too large.

### Work out the numbers

For each deployment, multiply the most pods it can have at once by the connections each pod can open. Then add everything else.

```text
connections per pod  = the maximum size of all its pools, added together
most pods at once    = maximum replicas + surge pods
peak                 = sum over deployments of (most pods × per pod)
                       + migration jobs, admin tools and monitoring
```

Take a backend with at most 3 replicas and 2 workers, where every pod has a main pool of 20 and a background pool of 10. The default rolling update allows 25% extra pods, rounded up, so one extra for each deployment.

| Situation | Pods | At 30 per pod | At 15 per pod |
|---|---|---|---|
| Steady state | 5 | 150 | 75 |
| Both deployments rolling | 7 | 210 | 105 |
| Every old and new pod alive together | 10 | 300 | 150 |

The last row matters because Kubernetes does not count terminating pods against the surge limit. While they shut down, they may still hold connections. Multiplying the replicas by two is a simple, cautious estimate.

Use the autoscaler's maximum, not today's replica count. If different deployments have different pool sizes, calculate each one separately.

Then set the database limit above the peak, with room to spare, for example so that the peak is about 80% of it. Check that the limits of all databases on the server, plus reserved slots, still fit within `max_connections`.

### Fix it

Start with the side that costs nothing on the database. Smaller pools often serve the same traffic, because a database can only work on so many queries at once. Change the pool size in the Helm values, not by hand in a running pod, or the next deploy undoes it.

If the peak still does not fit, raise the database limit:

```sql
ALTER DATABASE <name> CONNECTION LIMIT <number>;
```

This needs ownership or suitable admin rights, applies to new connections at once and needs no restart. Changing `max_connections` does need a restart. Each connection is a server process that uses memory, so do not raise limits without checking the server can take it.

If pod numbers will keep growing, consider a pooler such as PgBouncer between the pods and the database. In transaction mode, many clients share a few server connections, but features tied to a session, such as session advisory locks and `LISTEN`, do not work. Test the application with it first.

### Verify

Run a full rolling deploy and watch: no connection errors, peak connections well below both limits, and no rise in requests waiting for a connection from the pool.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Raising `max_connections` | Read which limit the error names | The database limit stays the same |
| Counting only steady-state pods | Include rollouts and autoscaling | The peak is what fails |
| Forgetting a second pool | Add every pool in the pod | They all count |
| Testing with a superuser | Test with the application's user | Superusers skip the database limit |
| Treating idle connections as a leak | Check the pool's settings | A fixed-size pool holds them |
| Only raising the limit | Right-size the pools too | The next scale-up hits it again |

## Hands-on lab

Goal: hit the database limit the way a growing service does, then fix it and meet the other limits.

You need Docker. `psql` sessions that sleep stand in for pooled connections, three to a pod. Use bash, and keep the same shell for every step.

### Set up

The server allows 20 connections and the database 10.

```bash
docker run -d --name drconn -e POSTGRES_PASSWORD=lab postgres:16-alpine -c max_connections=20
until docker exec drconn pg_isready -h 127.0.0.1 -U postgres >/dev/null; do sleep 1; done

admin() { docker exec drconn psql -U postgres -d postgres -tAc "$1"; }
app() { docker exec drconn psql -U app -d shop -tAc 'SELECT 1' 2>&1; }
count() { echo "shop connections: $(admin "SELECT count(*) FROM pg_stat_activity WHERE datname='shop'")"; }
pod() {
  for i in $(seq 1 "$2"); do
    docker exec -d -e PGAPPNAME="$1" drconn sh -c \
      'psql -U app -d shop -qc "SELECT pg_sleep(900)" >/dev/null 2>>/tmp/errors.log'
    sleep 0.3
  done
  sleep 1
}
drain() { admin "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname='shop'" >/dev/null; sleep 1; }
errors() { docker exec drconn sh -c 'grep -o "FATAL:.*" /tmp/errors.log | grep -v "administrator command" | sort | uniq -c; : > /tmp/errors.log'; }

admin "CREATE ROLE app LOGIN"
admin "CREATE DATABASE shop OWNER app CONNECTION LIMIT 10"
```

### Steps

1. Run two backend pods, then enable a worker.

```bash
pod web-1 3; pod web-2 3; count
pod worker-1 3; count
```

Expected: 6, then 9. Everything works.

2. Start a rolling deploy: one new pod appears before an old one leaves.

```bash
pod web-3 3; count
errors
```

Expected: the count stops at 10, and two sessions fail with `too many connections for database "shop"`.

3. Investigate while the database is full.

```bash
app
admin "SELECT datname, datconnlimit FROM pg_database WHERE datname='shop'"
admin "SHOW max_connections"
admin "SELECT application_name, count(*) FROM pg_stat_activity WHERE datname='shop' GROUP BY 1 ORDER BY 1"
docker exec drconn psql -U postgres -d shop -tAc "SELECT 'superuser still gets in'"
```

Expected: the application is refused, the limit is 10 while the server allows 20, and the superuser connects anyway.

### Fix

Raise the limit without restarting anything:

```bash
admin "ALTER DATABASE shop CONNECTION LIMIT 14"
pod web-3 2; count
```

Expected: 12 connections. Now try the other fix, smaller pools with the old limit. Four pods with two connections each is the same rollout:

```bash
drain; errors >/dev/null
admin "ALTER DATABASE shop CONNECTION LIMIT 10"
pod web-1 2; pod web-2 2; pod worker-1 2; pod web-3 2; count
errors
```

Expected: 8 connections and no errors.

### Break it

Lift the database limit above what the server allows, and see a different error:

```bash
drain
admin "ALTER DATABASE shop CONNECTION LIMIT -1"
pod big 22; count
errors
```

Expected: the application stops short of 20 with `remaining connection slots are reserved`.

Then limit the user instead:

```bash
drain
admin "ALTER ROLE app CONNECTION LIMIT 2"
pod web-1 3; count
errors
```

Expected: `too many connections for role "app"`.

### Clean up

```bash
docker rm -f -v drconn
```

## A practice scenario

This story is built for practice.

A team enables background workers in a Helm chart. Soon backend pods log `too many connections for database`. Someone points out that the server allows far more connections than are in use.

The clue is the word `database` in the message. That database has its own, lower limit. The workers added pools, and a rollout briefly adds more pods on top.

The team reduces an oversized pool in the Helm values, works out the peak for a rollout, raises the database limit to leave headroom and runs a full deploy to check. They add an alert so that the next scale-up is not a surprise.

The lesson is that connections are a shared budget. Every new pod spends some of it.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Error only during deploys | Old and new pods overlap | Surge, terminating pods, peak sum |
| New pods crash at start, old ones work | The pool cannot open its connections | Pod logs, current count against limits |
| Error after autoscaling | Budget based on fewer replicas | Autoscaler maximum |
| Admin connects, application cannot | Superusers skip the database limit | `datconnlimit` |
| Requests slow, few busy connections in the database | Pool too small or connections leaked | Pool pending count and leak detection |
| Limit raised, error remains | Wrong database or another limit | Database name in the error, role limit |

A new pod that cannot fill its pool fails fast in HikariCP by default. The rollout then stalls while the old pods keep their connections.

## At scale

- Treat connections as a budget: record who may use how many.
- Check the calculation in CI when replicas, autoscaling limits or pool sizes change.
- Alert at about 80% of the database limit and of `max_connections`.
- Watch requests waiting for a pool connection, not only the server's count.
- Load test a rolling deploy in staging at maximum replicas.

The trade-off: large pools absorb bursts but waste the database's memory and leave less room to scale. Small pools protect the database but make requests wait when it slows. A pooler eases both at the cost of another component and some session features.

## Interview questions

### Core

1. What is a connection pool, and why use one?
2. What does `max_connections` limit?

### Intermediate

3. How can you get `too many connections` while the server has room?
4. Why can a deploy fail when steady state is fine?

### Senior

5. After enabling worker pods, backend pods fail with `too many connections for database`, but the server limit is far from reached. What do you check, how do you work out the numbers and how do you fix it?
6. How would you choose a pool size?
7. When would you add PgBouncer, and what can it break?

Follow-ups: You cannot connect to investigate. Now what? The autoscaler can reach 20 replicas. What changes?

## Answer outlines

### 1. Pool

Reused open connections, which avoids the cost of opening one per request and caps how many an application opens.

### 2. max_connections

All connections to the server at once, including reserved slots.

### 3. Other limits

A database or role can have its own limit, lower than the server's.

### 4. Deploys

New pods start before old ones stop, and terminating pods can still hold connections.

### 5. The incident

Read which limit the error names, check database, role and server limits, count sessions by client, add up pools across the most pods possible, reduce oversized pools, raise the database limit within server capacity and verify with a rollout.

### 6. Pool size

Start small, measure busy and waiting connections under load, and keep the total across pods within what the database can work on.

### 7. PgBouncer

When many clients need few server connections. Transaction mode breaks session-level features.

## Quick recall

- The message names the limit.
- Total connections are pods times pools.
- Include rollouts and autoscaling.
- Superusers skip the database limit.
- Idle connections can be normal.

Review after 1, 3, 7, 21 and 60 days:

1. Name four connection limit messages.
2. How do you calculate the peak?
3. Why can pods exceed replicas plus surge?
4. Why connect to another database to investigate?
5. Which change needs a restart?

## Wrapping up and further reading

Read the exact words of the error, count what can be open at the busiest moment, and make the numbers fit on purpose.

Further reading:

- [PostgreSQL: CREATE DATABASE and connection limits](https://www.postgresql.org/docs/current/sql-createdatabase.html)
- [PostgreSQL: connection settings](https://www.postgresql.org/docs/current/runtime-config-connection.html)
- [HikariCP: configuration](https://github.com/brettwooldridge/HikariCP)
- [HikariCP: about pool sizing](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing)
- [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [PgBouncer: features by pooling mode](https://www.pgbouncer.org/features.html)
