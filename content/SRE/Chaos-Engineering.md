---
title: "Chaos engineering"
date: 2026-12-29
tags: sre, chaos-engineering, resilience, interview
---

The design says the service survives the loss of a server. Has anyone ever taken one away? The first real test is usually a real failure, at the worst time. How do you find out earlier, safely?

The short answer: **chaos engineering** runs controlled experiments. State how the system should behave, **inject** a realistic failure with a **limited blast radius**, compare with that expectation and fix what you learn.

## Why it matters

It shows that you verify resilience instead of assuming it. Interviewers look for safety and method, not enthusiasm for breaking things.

This builds on [reliability patterns](Reliability-Patterns.md) and [incident response](Incident-Response.md).

## The pieces involved

```mermaid
flowchart LR
    S["Steady state"] --> H["Hypothesis"]
    H --> I["Inject fault, small scope"]
    I --> O["Observe"]
    O -->|differs| F["Fix"]
    O -->|matches| W["Widen scope"]
    F --> H
```

1. **Steady state:** a user-facing measure, such as successful checkouts.
2. **Hypothesis:** "losing one instance will not move it beyond 1%".
3. **Fault:** process kill, instance loss, added latency, dependency errors, full disk, zone loss.
4. **Limits:** who and how much may be affected, and an **abort** condition.
5. **Learn:** record, fix and repeat.

## Doing it safely

- Start in a test environment, then small slices of production.
- Do not experiment on a weakness you already know: fix it.
- Make sure monitoring can show the effect and that you can stop at once.
- Get agreement from owners and announce it.
- Run in working hours with people ready.

### Game days

A planned exercise where a team injects or simulates a failure and practises the response. It tests alerts, runbooks and people as well as software.

Tools include Chaos Mesh, LitmusChaos, AWS Fault Injection Service and Gremlin. A shell command is enough to begin.

## Hands-on lab

Goal: test the hypothesis "the client survives losing one of three servers".

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > chaos.py <<'EOF'
import threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Ok(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass

def start():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def request(urls, i, attempts):
    for n in range(attempts):
        try:
            direct.open(urls[(i + n) % len(urls)], timeout=1)
            return True
        except OSError:
            pass
    return False

def experiment(attempts):
    servers = [start() for _ in range(3)]
    urls = [f"http://127.0.0.1:{s.server_port}" for s in servers]
    ok = 0
    for i in range(300):
        if i == 100:
            servers[0].shutdown()
            servers[0].server_close()
        ok += request(urls, i, attempts)
    for s in servers[1:]:
        s.shutdown()
        s.server_close()
    verdict = "holds" if ok / 300 >= 0.99 else "FAILS"
    print(f"attempts={attempts}: {ok / 300:.1%} succeeded, hypothesis {verdict}")

experiment(1)
experiment(2)
EOF
python3 chaos.py
```

Expected: with one attempt, a third of the requests after the loss fail, so the hypothesis fails. Allowing a second server restores success to 100%.

### Break it

- Make a server slow instead of dead. Does the retry still help, and at what cost?
- Kill two servers.
- Add an abort: stop the experiment if success drops below 90% over 20 requests.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| No visible effect | Fault not applied, or weak signal | Verify the injection, better measure |
| Effect bigger than planned | Hidden dependency | Abort, smaller scope |
| Findings not fixed | No owner | Track as incident actions |
| Teams resist | Fear | Start small, share results |

## Production notes

- Automate safe, repeatable experiments once understood.
- Stop experiments during incidents and freezes.
- Keep an audit of what was injected.
- Test the abort itself.

## Interview questions

### Basic

1. What is chaos engineering?
2. What is blast radius?

### Intermediate

3. What makes a good hypothesis?
4. Which faults would you inject first?

### Senior and staff

5. How do you introduce it in a cautious organisation?
6. How is it different from testing?

### Scenario

7. Design a game day for a database failover.

## Answer outlines

### 1. Definition

Controlled experiments to build confidence that a system withstands turbulence.

### 2. Blast radius

How much an experiment can affect.

### 3. Hypothesis

A measurable user outcome under a named fault.

### 4. First

Likely and well understood: instance loss, dependency latency and errors.

### 5. Introduce

Game days in test, visible wins, clear safety rules and volunteer teams.

### 6. Testing

Tests check known behaviour; experiments explore how the whole system behaves.

### 7. Game day

State expected recovery time and data loss, set up monitoring, agree abort and roles, fail over a non critical copy first, observe application reconnection and record actions.

## Quick recall

- Steady state, then hypothesis.
- Small blast radius.
- Abort condition.
- Fix what you find.
- Slow is worse than dead.

Review these after 1, 3, 7, 21 and 60 days:

1. The experiment steps?
2. When should you not experiment?
3. What does a game day test besides software?
4. Why measure user outcomes?
5. What did the retry change in the lab?

## Wrapping up and further reading

Confidence should come from evidence. Choose one claim your team makes about resilience and test it.

Further reading:

- [Principles of chaos engineering](https://principlesofchaos.org)
- [AWS: Fault Injection Service](https://docs.aws.amazon.com/fis/latest/userguide/what-is.html)
- [Chaos Mesh documentation](https://chaos-mesh.org/docs/)
