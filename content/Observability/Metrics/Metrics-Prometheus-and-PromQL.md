---
title: "Metrics, Prometheus and PromQL"
date: 2026-12-29
tags: observability, prometheus, promql, metrics, interview
---

A dashboard says the 99th percentile latency is 550 ms. Users say the service is fast. The number was made by averaging the percentiles of two servers, and it is wrong by a factor of five. How should metrics be collected and queried?

The short answer: record **counters**, **gauges** and **histograms** with a few well chosen labels, let Prometheus scrape them, turn counters into **rates** and compute percentiles from **summed buckets**.

## Why it matters

PromQL questions are common in reliability interviews, and wrong queries lead to wrong decisions during incidents.

This builds on [the metrics system design](../../Software%20Engineering/System%20Design/Design-a-Metrics-and-Monitoring-System.md) and [SLIs and error budgets](../SLI_SLO_And_Error_Budgets.md).

## The pieces involved

```mermaid
flowchart LR
    A["Application /metrics"] -->|scrape| P["Prometheus"]
    P --> Q["PromQL"]
    Q --> D["Dashboards"]
    Q --> R["Alert and recording rules"]
```

| Type | Behaviour | Example | Query |
|---|---|---|---|
| Counter | Only increases, resets on restart | Requests served | `rate(x[5m])` |
| Gauge | Up and down | Memory in use | Value, `max_over_time` |
| Histogram | Counts per bucket, plus sum and count | Request duration | `histogram_quantile` |
| Summary | Percentiles computed in the application | Request duration | Cannot be combined |

### What to measure

- **RED** for services: rate, errors, duration.
- **USE** for resources: utilisation, saturation, errors.
- The four golden signals: latency, traffic, errors, saturation.

## PromQL essentials

```promql
rate(http_requests_total[5m])

sum by (status) (rate(http_requests_total[5m]))

sum(rate(http_requests_total{status=~"5.."}[5m]))
  / sum(rate(http_requests_total[5m]))

histogram_quantile(0.99, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))
```

- An **instant vector** is one value per series; a **range vector** (`[5m]`) is many samples.
- Apply `rate` **before** `sum`, so that resets are handled per series.
- Use a range of at least a few scrape intervals.
- Histogram percentiles are **estimates**, interpolated within a bucket. Choose bucket edges near your targets.

**Recording rules** precompute expensive queries. Native histograms, in newer Prometheus versions, give finer resolution without fixed buckets.

### Labels

Every distinct label value creates a series. Never label with user IDs, request IDs or raw paths.

## Hands-on lab

Goal: query counters and histograms, and compare two ways of combining percentiles.

You need Docker.

```bash
LAB=$(mktemp -d)
chmod 755 "$LAB"
cd "$LAB"
cat > app.py <<'EOF'
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

fast, slow = int(os.environ["FAST"]), int(os.environ["SLOW"])
scrapes = 0

class Metrics(BaseHTTPRequestHandler):
    def do_GET(self):
        global scrapes
        scrapes += 1
        f, s = fast * scrapes, slow * scrapes
        body = f"""# TYPE demo_seconds histogram
demo_seconds_bucket{{le="0.1"}} {f}
demo_seconds_bucket{{le="0.5"}} {f}
demo_seconds_bucket{{le="1"}} {f + s}
demo_seconds_bucket{{le="+Inf"}} {f + s}
demo_seconds_sum {f * 0.05 + s * 0.8}
demo_seconds_count {f + s}
""".encode()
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
scrape_configs:
  - job_name: demo
    static_configs:
      - targets: ["mon-busy:8000", "mon-quiet:8000"]
EOF

docker network create mon-lab-net >/dev/null
start() { docker run -d --name "$1" --network mon-lab-net -e FAST="$2" -e SLOW="$3" -v "$LAB/app.py:/app.py:ro" python:3.13-alpine python /app.py >/dev/null; }
start mon-busy 1000 0
start mon-quiet 0 5
docker run -d --name mon-prom --network mon-lab-net -v "$LAB/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.5.0 >/dev/null

q() { docker exec mon-prom promtool query instant http://localhost:9090 "$1" | sed 's/ @.*//'; }
sleep 30

echo "--- requests per second by instance"
q 'sum by (instance) (rate(demo_seconds_count[20s]))'
echo "--- p99 per instance"
q 'histogram_quantile(0.99, sum by (instance, le) (rate(demo_seconds_bucket[20s])))'
echo "--- average of those percentiles (wrong)"
q 'avg(histogram_quantile(0.99, sum by (instance, le) (rate(demo_seconds_bucket[20s]))))'
echo "--- percentile of summed buckets (right)"
q 'histogram_quantile(0.99, sum by (le) (rate(demo_seconds_bucket[20s])))'
echo "--- share of requests within 100 ms"
q 'sum(rate(demo_seconds_bucket{le="0.1"}[20s])) / sum(rate(demo_seconds_count[20s]))'
```

Expected: one instance serves about 500 requests a second and the other 2.5. Their p99 values are near 0.1 s and 1 s. The average is about 0.55 s, while the correct overall p99 is about 0.1 s. Over 99% of requests are within 100 ms.

### Break it

- Raise the quiet instance to `SLOW=100` and see when the overall p99 moves.
- Query `demo_seconds_count` directly, restart an instance and compare it with `rate`.
- Use a `[2s]` range and explain the empty result.

### Clean up

```bash
docker rm -f -v mon-busy mon-quiet mon-prom
docker network rm mon-lab-net
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Empty result | Range too short or wrong label | Widen, check the series |
| Negative or spiky values | `rate` on a gauge, or `sum` before `rate` | Order and type |
| Percentile stuck at a bucket edge | Coarse buckets | Add buckets near the target |
| Slow queries | Many series, long range | Recording rules, fewer labels |
| Target down | Network, port or path | Targets page |

## Production notes

- Follow naming conventions with base units, such as seconds and bytes.
- Set series limits per target.
- Alert on symptoms and on missing data.
- Plan long term storage if you need more than local retention.

## Interview questions

### Basic

1. Counter or gauge?
2. What does `rate` do?

### Intermediate

3. Histogram or summary?
4. Why `rate` before `sum`?

### Senior and staff

5. How would you choose buckets for a latency SLO?
6. How do you find and fix a cardinality problem?

### Scenario

7. The p99 graph is flat at exactly 1 second. Why?

## Answer outlines

### 1. Types

Cumulative against current value.

### 2. Rate

Per second increase over a range, allowing for resets.

### 3. Difference

Histograms can be aggregated on the server; summaries cannot.

### 4. Order

Summing first hides resets and produces false jumps.

### 5. Buckets

Put an edge exactly at the target and several around it.

### 6. Cardinality

Count series by metric and label, drop or bucket the offending label and set limits.

### 7. Flat

Values fall in the highest finite bucket or beyond, so the estimate is capped at its edge. Add larger buckets.

## Quick recall

- Rate counters.
- Sum buckets, then quantile.
- Never average percentiles.
- Few label values.
- Edges at targets.

Review these after 1, 3, 7, 21 and 60 days:

1. The error ratio query?
2. What is `le`?
3. Why can summaries not be merged?
4. What is a recording rule?
5. RED stands for?

## Wrapping up and further reading

Before trusting a graph, read its query and say what each function does to the data.

Further reading:

- [Prometheus: querying basics](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Prometheus: histograms and summaries](https://prometheus.io/docs/practices/histograms/)
- [Prometheus: metric and label naming](https://prometheus.io/docs/practices/naming/)
