---
title: "Structured logging, retention and cost"
date: 2026-12-29
tags: observability, logging, interview
---

A customer reports a failed payment at 14:05. You search the logs and find thousands of lines saying `Error processing request`, with nothing to say whose. What should the application have written?

The short answer: log **structured events** with a timestamp, level, service and **request ID**, record what happened and with which values, keep secrets out and decide how long each kind of log is worth keeping.

## Why it matters

Logs are where incidents are explained and also a common source of cost and data leaks. Interviewers ask what you log, what you do not and how you find one request.

This builds on [the logging pipeline design](../../Software%20Engineering/System%20Design/Design-a-Logging-Pipeline.md) and [metrics](../Metrics/Metrics-Prometheus-and-PromQL.md).

## The pieces involved

| Signal | Answers | Cost grows with |
|---|---|---|
| Metrics | Is something wrong, how much | Series |
| Logs | What exactly happened | Volume |
| Traces | Where the time went | Spans kept |

```mermaid
flowchart LR
    A["Service writes JSON to stdout"] --> B["Node agent"]
    B --> C["Processing and redaction"]
    C --> D["Search, short retention"]
    C --> E["Archive, long retention"]
```

## Writing useful logs

```json
{"time":"2026-12-29T14:05:02Z","level":"ERROR","service":"checkout","request_id":"r-81","event":"payment_declined","provider_code":"51","duration_ms":840}
```

- A stable **event name** you can count.
- Values as **fields**, not buried in sentences.
- A **request or trace ID** passed between services.
- Levels used consistently: `ERROR` needs attention, `WARN` is unexpected but handled, `INFO` records significant events, `DEBUG` is off by default.
- Log an error **once**, where it is handled, with its cause.

### What not to log

Passwords, tokens, full card numbers, session cookies, and personal data you do not need. Filtering afterwards is a safety net, not the plan. Also guard against **log injection**: user input containing new lines can fake entries, which structured encoding prevents.

## Retention and cost

Cost is roughly volume × retention × indexing.

- Keep recent logs searchable and archive the rest cheaply.
- Set retention by purpose: debugging, security, legal requirement.
- **Sample** repetitive success messages and keep all errors.
- Turn counts into metrics.
- Alert on sudden volume increases.

Audit logs need stronger protection: restricted access and no tampering.

## Hands-on lab

Goal: trace one request through structured logs, with secrets masked.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > app.py <<'EOF'
import json, logging, sys, contextvars

request_id = contextvars.ContextVar("request_id", default="-")
SECRET_FIELDS = {"password", "token", "card"}

class Json(logging.Formatter):
    def format(self, record):
        entry = {"time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"), "level": record.levelname,
                 "request_id": request_id.get(), "event": record.getMessage()}
        for key, value in getattr(record, "data", {}).items():
            entry[key] = "[redacted]" if key in SECRET_FIELDS else value
        return json.dumps(entry)

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(Json())
log = logging.getLogger("shop")
log.addHandler(handler)
log.setLevel(logging.INFO)

def handle(rid, user, amount):
    request_id.set(rid)
    log.info("request_received", extra={"data": {"user": user, "token": "abc123"}})
    if amount > 100:
        log.error("payment_declined", extra={"data": {"user": user, "amount": amount}})
    else:
        log.info("payment_ok", extra={"data": {"amount": amount}})

handle("r-1", "asha", 20)
handle("r-2", "ben", 500)
handle("r-3", "eve\n{\"level\": \"INFO\", \"event\": \"payment_ok\"}", 30)
EOF
python3 app.py > app.log
echo "--- errors"
grep '"ERROR"' app.log
echo "--- everything about r-2"
python3 -c 'import json; [print(e["event"]) for e in map(json.loads, open("app.log")) if e["request_id"] == "r-2"]'
echo "lines: $(wc -l < app.log | tr -d ' '), secrets leaked: $(grep -c abc123 app.log)"
```

Expected: one error line for `r-2`, its two events found by ID, six lines in total and no leaked token. The malicious user name stays inside one field and does not create a fake line.

### Break it

- Log with an f-string instead of fields and try the same queries.
- Add the token to the message text and see the redaction miss it.
- Add sampling that keeps every error and one in ten successes.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Cannot follow a request | No shared ID | Propagate one |
| Logs missing | Buffered output, agent, rotation | Flush, check agent |
| Multi line stack traces split | Line based collection | Encode as one record |
| Bill spike | Debug on, error loop | Levels, rate limits |
| Field searches fail | Types differ between services | Shared schema |

## Production notes

- Provide a shared logging library.
- Allow raising the level at run time for a short period.
- Restrict access and record who reads sensitive logs.
- Delete according to policy.

## Interview questions

### Basic

1. What is structured logging?
2. What are log levels for?

### Intermediate

3. What should never be logged?
4. How do you follow a request across services?

### Senior and staff

5. Cut logging cost by half without losing what matters.
6. Logs, metrics or traces?

### Scenario

7. A token appeared in logs. What do you do?

## Answer outlines

### 1. Structured

Events as named fields that machines can query.

### 2. Levels

To filter by importance and to control volume.

### 3. Never

Secrets, sensitive personal and payment data.

### 4. Across services

A trace or request ID passed in headers and messages and logged everywhere.

### 5. Cost

Find the biggest sources, drop and sample, shorten retention, tier storage and use metrics for counts.

### 6. Choice

Metrics to detect, traces to locate, logs to explain.

### 7. Leak

Revoke the token, restrict and purge the logs where possible, check for use and fix the logging with a test.

## Quick recall

- Fields, not sentences.
- One ID per request.
- Never secrets.
- Retention by purpose.
- Sample success, keep errors.

Review these after 1, 3, 7, 21 and 60 days:

1. Five fields every line needs?
2. When is `WARN` right?
3. What is log injection?
4. Three ways to lower cost?
5. What makes audit logs different?

## Wrapping up and further reading

Write each log line for the person reading it during an outage.

Further reading:

- [OWASP logging cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- [Python logging cookbook](https://docs.python.org/3/howto/logging-cookbook.html)
- [The Twelve-Factor App: logs](https://12factor.net/logs)
