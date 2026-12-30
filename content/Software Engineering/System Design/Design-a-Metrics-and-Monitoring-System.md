---
title: "Design a metrics and monitoring system"
date: 2026-12-29
tags: system-design, observability, prometheus, time-series, interview
---

Ten thousand servers each report a thousand numbers every ten seconds. You must graph any of them within seconds and wake someone when something breaks, including when the monitoring itself breaks. How would you build that?

The short answer: collect samples, store them as time series in a database built for appending, run queries and alert rules over them and keep the whole path simpler and more independent than what it watches.

## Why it matters

It is a popular design question for infrastructure and reliability roles. Interviewers look for estimation, the cardinality problem and reliable alerting.

This builds on [scalability building blocks](Scalability-Building-Blocks.md), [estimation](Back-of-the-Envelope-Estimation.md) and [SLIs and error budgets](../../Observability/SLI_SLO_And_Error_Budgets.md).

## Requirements

- Collect metrics from services and machines.
- Query and graph over recent and old data.
- Evaluate alert rules and notify people.
- Stay available during incidents; losing a few samples is acceptable.
- Keep raw data for two weeks and summaries for a year.

Logs and traces are separate systems. Say so.

### Estimate

10,000 hosts × 1,000 series = 10 million active series. At one sample every 10 seconds that is **1 million samples a second**. At about 2 bytes per compressed sample, it is about 170 GB a day, or 2.4 TB for two weeks, before replication. Memory for active series is often the tighter limit.

## The data model

A **time series** is a metric name plus a set of labels, with timestamped values:

`http_requests_total{service="cart", status="500"}`

**Cardinality** is the number of distinct series. Each label multiplies it. A label holding user IDs, request IDs or raw URLs creates millions of series and can take the system down.

| Type | Meaning | Query with |
|---|---|---|
| Counter | Only goes up, resets on restart | `rate` |
| Gauge | Goes up and down | Value, average |
| Histogram | Counts in buckets | Percentiles |

Averaging percentiles from many servers is wrong. Sum the histogram buckets, then compute the percentile.

## The high-level design

```mermaid
flowchart LR
    T["Targets"] --> C["Collectors (sharded)"]
    D["Service discovery"] --> C
    C --> I["Ingest"]
    I --> S[("Recent data: memory and disk")]
    S --> O[("Object storage: old data")]
    Q["Query layer"] --> S
    Q --> O
    R["Rule evaluator"] --> Q
    R --> A["Alert manager"]
    A --> N["Pager, chat, email"]
```

### Pull or push

| | Pull | Push |
|---|---|---|
| Knows a target is down | Yes, the scrape fails | Silence is ambiguous |
| Short lived jobs | Awkward | Natural |
| Behind firewalls | Harder | Easier |
| Overload | Collector sets the pace | Clients can flood |

## The deep parts

### Storage

Samples arrive in time order and are rarely changed. Recent data sits in memory, protected by a write-ahead log, and is written out as immutable blocks that are compacted later. Timestamps and values compress very well because neighbours are similar. Old data is **downsampled** and moved to object storage.

### Scaling out

Shard by a hash of the series, replicate each shard and have the query layer fan out and remove duplicates. Limit series per tenant so that one team cannot harm the others.

### Alerting

The evaluator runs queries on a schedule. A condition must hold **for** a while before firing, which avoids noise. The alert manager groups related alerts, removes duplicates, silences planned work and routes by owner.

Page on what users feel, such as errors and latency against an objective. Send causes, such as a full disk soon, to tickets unless urgent.

### Watching the watcher

- A constantly firing "heartbeat" alert, checked by a separate service that complains when it stops.
- Monitoring in a different failure domain from what it watches.
- Limits and timeouts on expensive queries.

## Hands-on lab

Goal: scrape a service, fire an alert, detect a dead target and cause a cardinality jump.

You need Docker.

```bash
LAB=$(mktemp -d)
chmod 755 "$LAB"
cd "$LAB"
cat > app.py <<'EOF'
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

scrapes = 0

class Metrics(BaseHTTPRequestHandler):
    def do_GET(self):
        global scrapes
        scrapes += 1
        users = int(open("/tmp/users").read()) if os.path.exists("/tmp/users") else 0
        lines = [
            f'demo_requests_total{{status="200"}} {scrapes * 90}',
            f'demo_requests_total{{status="500"}} {scrapes * 10}',
        ]
        lines += [f'demo_by_user_total{{user="{i}"}} 1' for i in range(users)]
        body = ("\n".join(lines) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

HTTPServer(("", 8000), Metrics).serve_forever()
EOF
cat > prometheus.yml <<'EOF'
global:
  scrape_interval: 2s
  evaluation_interval: 2s
rule_files: ["rules.yml"]
scrape_configs:
  - job_name: demo
    static_configs:
      - targets: ["mon-app:8000"]
  - job_name: prometheus
    static_configs:
      - targets: ["localhost:9090"]
EOF
cat > rules.yml <<'EOF'
groups:
  - name: demo
    rules:
      - alert: HighErrorRatio
        expr: sum(rate(demo_requests_total{status="500"}[20s])) / sum(rate(demo_requests_total[20s])) > 0.05
        for: 10s
EOF

docker network create mon-lab-net >/dev/null
docker run -d --name mon-app --network mon-lab-net -v "$LAB/app.py:/app.py:ro" python:3.13-alpine python /app.py >/dev/null
docker run -d --name mon-prom --network mon-lab-net -v "$LAB/prometheus.yml:/etc/prometheus/prometheus.yml:ro" -v "$LAB/rules.yml:/etc/prometheus/rules.yml:ro" prom/prometheus:v3.5.0 >/dev/null

q() { docker exec mon-prom promtool query instant http://localhost:9090 "$1"; }
sleep 30

echo "--- error ratio"
q 'sum(rate(demo_requests_total{status="500"}[20s])) / sum(rate(demo_requests_total[20s]))'
echo "--- alert"
q 'ALERTS'
echo "--- series from the target"
q 'scrape_samples_scraped{job="demo"}'

echo "--- add a user label"
docker exec mon-app sh -c 'echo 20000 > /tmp/users'
sleep 8
q 'scrape_samples_scraped{job="demo"}'
q 'prometheus_tsdb_head_series'

echo "--- kill the target"
docker stop -t 1 mon-app >/dev/null
sleep 8
q 'up'
```

Expected: the error ratio is 0.1 and the alert is `firing`. The target exposes 2 samples at first and 20,002 after one small change, and the database's series count jumps with it. After stopping the target, `up` is 0, which you can alert on.

### Break it

- Remove `for: 10s` and think about what a single bad scrape would do.
- Add `sample_limit: 1000` to the scrape job and see what happens to `up`.
- Restart the app and check that `rate` copes with the counter reset.

### Clean up

```bash
docker rm -f -v mon-app mon-prom
docker network rm mon-lab-net
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Design answer |
|---|---|---|
| Collector dies | Gap in data | Two collectors per target |
| Ingest overload | Delay or loss | Limits, a buffer such as a log |
| Query of everything | Storage starved | Query limits, precomputed rules |
| Network partition | Alerts missed | Evaluate near the data |
| Cardinality explosion | Out of memory | Per-tenant series limits |

## Interview questions

### Basic

1. Counter or gauge?
2. Pull or push?

### Intermediate

3. What is high cardinality?
4. Why is `rate` used on counters?

### Senior and staff

5. Design it for many regions and a global view.
6. How would you cut the cost of metrics by half?

### Scenario

7. An outage happened and no alert fired. How do you investigate?

## Answer outlines

### 1. Types

Counters accumulate; gauges are current values.

### 2. Pull or push

Trade target health and pacing against firewalls and short jobs.

### 3. Cardinality

Many distinct label combinations, each costing memory and index space.

### 4. Rate

The raw total is rarely useful, and `rate` handles restarts.

### 5. Regions

Collect and alert per region, send aggregates to a global layer, query across when needed and survive the loss of any region.

### 6. Cost

Find unused metrics and costly labels, scrape less often where safe, downsample, shorten retention and set team budgets.

### 7. No alert

Was the data there, did the rule match, did it hold long enough, was it silenced or routed wrongly and was monitoring itself healthy? Add a test for the gap.

## Quick recall

- Series = name plus labels.
- Cardinality is the main cost.
- Percentiles from summed buckets.
- Alert on symptoms.
- Watch the watcher.

Review these after 1, 3, 7, 21 and 60 days:

1. Samples per second for 10 million series at 10 seconds?
2. Which labels are dangerous?
3. What does `for` do?
4. How is old data kept cheaply?
5. How do you know monitoring is down?

## Wrapping up and further reading

Start with estimation, raise cardinality yourself and spend time on alerting. A design that graphs well but pages badly has missed the point.

Further reading:

- [Prometheus: overview](https://prometheus.io/docs/introduction/overview/)
- [Prometheus: instrumentation practices](https://prometheus.io/docs/practices/instrumentation/)
- [Facebook's Gorilla time series database (VLDB paper)](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf)
- [Google SRE book: monitoring distributed systems](https://sre.google/sre-book/monitoring-distributed-systems/)
