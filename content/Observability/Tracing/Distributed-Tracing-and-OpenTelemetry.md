---
title: "Distributed tracing and OpenTelemetry"
date: 2026-12-29
tags: observability, tracing, opentelemetry, interview
---

A request passes through eight services and takes three seconds. Every team's dashboard looks healthy. Where did the time go?

The short answer: **tracing** records each step of one request as a **span**, links spans with a **trace ID** that travels with the request and shows them as a tree on a timeline. **OpenTelemetry** is the common standard for producing this data.

## Why it matters

Latency debugging in microservices is a standard interview scenario. Interviewers ask how context propagates and how you keep tracing affordable.

This builds on [structured logging](../Logging/Structured-Logging-Retention-and-Cost.md) and [metrics](../Metrics/Metrics-Prometheus-and-PromQL.md).

## The pieces involved

```mermaid
flowchart LR
    A["Service A"] -->|traceparent header| B["Service B"]
    B -->|traceparent header| C["Service C"]
    A --> Col["Collector"]
    B --> Col
    C --> Col
    Col --> S[("Trace store")]
```

| Term | Meaning |
|---|---|
| Trace | The whole journey of one request |
| Span | One operation with start, duration and attributes |
| Parent ID | Which span caused this one |
| Context propagation | Passing the IDs to the next service |
| Collector | Receives, processes and exports telemetry |

### The W3C trace context header

```text
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
             version - trace id (32 hex) - parent span id (16 hex) - flags
```

If one service does not pass it on, the trace breaks there. Queues need the context in the message.

## Instrumentation

**Automatic** instrumentation covers common libraries with little code. **Manual** spans add business meaning, such as "reserve stock". Add attributes that help filtering, and never secrets.

## Sampling

Keeping every span is costly.

| | Head sampling | Tail sampling |
|---|---|---|
| Decides | At the start | After the trace ends |
| Cost | Cheap | Needs buffering all spans |
| Keeps errors and slow ones | Only by luck | On purpose |

All services must follow the same decision, carried in the flags.

## Reading a trace

- The **critical path**: the chain that determines total time.
- Sequential calls that could be parallel.
- The same call repeated many times (N+1 queries).
- Gaps with no span: time not instrumented, or waiting for a thread or connection.

## Hands-on lab

Goal: propagate context across calls and find the slow part.

You need Python 3. Functions stand in for services; real code would use an OpenTelemetry SDK.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > trace.py <<'EOF'
import secrets, time
from contextlib import contextmanager

spans = []

@contextmanager
def span(name, header=None):
    trace_id, parent = header.split("-")[1:3] if header else (secrets.token_hex(16), None)
    span_id = secrets.token_hex(8)
    start = time.perf_counter()
    try:
        yield f"00-{trace_id}-{span_id}-01"
    finally:
        spans.append((trace_id, span_id, parent, name, start, time.perf_counter() - start))

def inventory(header):
    with span("inventory: check", header) as ctx:
        for item in range(5):
            with span(f"db: select item {item}", ctx):
                time.sleep(0.02)

def payment(header):
    with span("payment: charge", header):
        time.sleep(0.03)

with span("checkout: POST /order") as ctx:
    inventory(ctx)
    payment(ctx)

def show(parent=None, depth=0):
    for _, span_id, p, name, _, seconds in sorted(spans, key=lambda s: s[4]):
        if p == parent:
            print(f"{'  ' * depth}{name:<{34 - 2 * depth}} {seconds * 1000:4.0f} ms")
            show(span_id, depth + 1)

show()
print("traces:", len({s[0] for s in spans}), " spans:", len(spans))
EOF
python3 trace.py
```

Expected: one trace with eight spans in a tree. Five small database calls run one after another and account for most of the time, although each looks harmless.

### Break it

- Call `payment` without the header and see a second trace appear.
- Run the five selects in threads and compare the total.
- Keep only traces longer than 100 ms, which is tail sampling in miniature.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Broken traces | Header not forwarded | Instrument clients, proxies and queues |
| No traces | Exporter or collector | Collector logs and health |
| Child longer than parent | Asynchronous work or clock differences | Check timing model |
| Errors missing | Head sampling | Tail sampling |
| High cost | Too many spans or attributes | Sample, trim |

## Production notes

- Put the trace ID in log lines to move between signals.
- Run collectors close to services.
- Set span limits.
- Remove sensitive attributes in the collector.

## Interview questions

### Basic

1. Trace or span?
2. What is context propagation?

### Intermediate

3. Head or tail sampling?
4. When do you add manual spans?

### Senior and staff

5. Roll out tracing across 200 services.
6. How do metrics, logs and traces work together?

### Scenario

7. p99 is high but averages are fine. How do you investigate?

## Answer outlines

### 1. Difference

The whole request against one operation in it.

### 2. Propagation

Carrying trace and span identifiers across process boundaries.

### 3. Sampling

Cheap and random against informed and costly.

### 4. Manual

For business operations and slow internal work.

### 5. Rollout

Standard library and collector, start at the edge and most critical paths, automatic first, measure coverage and show value with real debugging.

### 6. Together

A metric alerts, a trace locates, logs explain, linked by common labels and IDs.

### 7. p99

Filter slow traces, compare with normal ones, look at the critical path, then check the resource involved.

## Quick recall

- One trace ID everywhere.
- Parent links make the tree.
- Propagate through queues too.
- Tail sampling keeps the interesting ones.
- Find the critical path.

Review these after 1, 3, 7, 21 and 60 days:

1. Parts of `traceparent`?
2. Why do traces break?
3. What does a collector do?
4. What pattern is N+1?
5. How do you link logs to traces?

## Wrapping up and further reading

Instrument one important path end to end before trying to cover everything.

Further reading:

- [OpenTelemetry: traces](https://opentelemetry.io/docs/concepts/signals/traces/)
- [OpenTelemetry: sampling](https://opentelemetry.io/docs/concepts/sampling/)
- [W3C Trace Context](https://www.w3.org/TR/trace-context/)
- [Google's Dapper paper](https://research.google/pubs/dapper-a-large-scale-distributed-systems-tracing-infrastructure/)
