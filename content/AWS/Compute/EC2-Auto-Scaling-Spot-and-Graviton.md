---
title: "AWS compute: EC2, Auto Scaling, Spot and Graviton"
date: 2026-12-29
tags: aws, ec2, autoscaling, spot, interview
---

Your service runs on twenty identical servers that are idle at night and overloaded at noon. Spare capacity could cost a fraction of the price, if you accept that it can be taken away. How do you build a fleet that grows, shrinks and survives losing machines?

The short answer: describe each instance once in a **launch template**, let an **Auto Scaling group** keep the right number across zones and keep no state on the instances, so any of them can be replaced.

## Why it matters

Compute choices drive both cost and availability. Interviewers ask how you scale, deploy a new image safely and use Spot without causing outages.

This builds on [VPC networking](../Networking/VPC-Networking-Subnets-Routing-and-Security.md).

## The pieces involved

```mermaid
flowchart LR
    LB["Load balancer"] --> A1["Instance, zone A"]
    LB --> B1["Instance, zone B"]
    LB --> C1["Instance, zone C"]
    T["Launch template"] --> G["Auto Scaling group"]
    G --> A1
    G --> B1
    G --> C1
    M["Metrics"] --> P["Scaling policy"] --> G
```

| Piece | Job |
|---|---|
| AMI | The disk image an instance starts from |
| Launch template | Versioned settings: image, type, role, network, user data |
| Auto Scaling group | Keeps minimum, desired and maximum, replaces unhealthy ones |
| Scaling policy | Changes the desired number |

## Choosing an instance type

| Family | Shape | Typical use |
|---|---|---|
| T | Burstable | Small or spiky, light load |
| M | Balanced | General services |
| C | More CPU | Compute heavy work |
| R, X | More memory | Caches, databases |
| I, D | Local storage | High disk throughput |
| P, G and others | Accelerators | Machine learning, graphics |

In a name like `m7g.large`, `m` is the family, `7` the generation, `g` Graviton and `large` the size. T instances earn credits while idle. When they run out they slow to a baseline, or in unlimited mode keep going at extra cost.

**Graviton** is AWS's Arm processor, often better value. Your code, dependencies and container images must have `arm64` builds. Test performance with your own workload.

## Scaling

- **Target tracking:** keep a metric near a value, such as 50% CPU or requests per target. Start here.
- **Step scaling:** different amounts for different alarm levels.
- **Scheduled:** known peaks.
- **Predictive:** forecasts from history.

New instances take time. Use an image with software already installed, a warm pool if start-up is slow and an instance warm-up setting so half-started machines are not counted.

Turn on **load balancer health checks** for the group, or it only replaces machines that fail EC2 checks, not ones whose application is broken.

## Deploying a new image

Publish a new launch template version and start an **instance refresh**, which replaces instances in batches while keeping a minimum healthy share. Or create a second group and shift traffic, which makes rollback quick. Avoid patching running servers by hand.

## Paying for capacity

| Option | Trade | Use for |
|---|---|---|
| On-Demand | Full price, no commitment | Unpredictable work |
| Savings Plans, Reserved Instances | Commit for one or three years | Steady baseline |
| Spot | Large discount, can be interrupted | Fault tolerant work |

### Living with Spot

When AWS reclaims a Spot instance it normally gives a **two minute** notice, through the instance metadata service and EventBridge. That may not be enough for long jobs, so work must be safe to repeat.

- Allow **many instance types and zones**, so one shortage does not remove everything.
- Use an allocation strategy that weighs available capacity, not only price.
- On notice: stop taking work, drain from the load balancer, save progress, hand back the rest.
- Keep an On-Demand base for what must not stop.

## Hands-on lab

Goal: make a worker leave cleanly when an interruption notice arrives.

You need Python 3. A small local server imitates the metadata service; a real instance uses `http://169.254.169.254` with an IMDSv2 token.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > spot.py <<'EOF'
import json, threading, time, urllib.error, urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer

notice = threading.Event()

class FakeMetadata(BaseHTTPRequestHandler):
    def do_GET(self):
        if not notice.is_set():
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"action": "terminate"}).encode())

    def log_message(self, *args):
        pass

server = HTTPServer(("127.0.0.1", 0), FakeMetadata)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}/latest/meta-data/spot/instance-action"
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def interrupted():
    try:
        direct.open(URL, timeout=1)
        return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise

queue = deque(range(1, 11))
done = []
threading.Timer(1.0, notice.set).start()

while queue:
    if interrupted():
        print("notice received, taking no more jobs")
        break
    job = queue.popleft()
    time.sleep(0.3)
    done.append(job)

print("finished:", done)
print("left for another worker:", list(queue))
server.shutdown()
EOF
python3 spot.py
```

Expected: the worker completes a few jobs, sees the notice between two of them, stops and reports the rest as still queued. Exact numbers vary with timing.

### Break it

- Make one job take longer than the whole notice period and decide what you would change.
- Kill the process with `kill -9` mid-job and see what a plain in-memory queue loses.
- Check for the notice only at start-up and watch what happens.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Instances replaced in a loop | Health check fails before the app is ready | Grace period, health path |
| Group does not scale | At maximum, quota, or metric missing | Activity history |
| `InsufficientInstanceCapacity` | Type unavailable in that zone | More types and zones |
| New instances never healthy | User data failed, no route or role | Boot logs, security groups |
| Slow under burst | Out of CPU credits | Credit balance |

## Production notes

- Require IMDSv2 and give each role only what it needs.
- Size for losing one zone, not for the average day.
- Send logs and metrics away before an instance disappears.
- Watch service quotas.
- Right-size from measurements before buying commitments.

## Interview questions

### Basic

1. What is a launch template?
2. On-Demand or Spot?

### Intermediate

3. How does target tracking work?
4. How do you ship a new AMI without downtime?

### Senior and staff

5. Design a fleet for a spiky service at lowest cost.
6. How would you move 200 services to Graviton?

### Scenario

7. A group keeps terminating and launching instances. Why?

## Answer outlines

### 1. Template

Versioned definition of how to launch an instance.

### 2. Spot

Spare capacity at a discount that can be reclaimed with short notice.

### 3. Target tracking

The service adds or removes capacity to hold a metric near the target.

### 4. New image

Instance refresh or a second group, health checks, a minimum healthy share and a rollback plan.

### 5. Spiky

Commit to the baseline, mix On-Demand and Spot above it, many types and zones, fast start, scale on request load and test interruption.

### 6. Graviton

Inventory dependencies, build multi-architecture images, pilot on low risk services, compare cost per request and keep a way back.

### 7. Loop

Failing health checks, a grace period that is too short or a broken boot script. Suspend replacement if needed and read logs from one instance.

## Quick recall

- Template describes, group maintains.
- Stateless instances.
- Load balancer health checks.
- Spot: diversify and drain.
- Graviton needs `arm64`.

Review these after 1, 3, 7, 21 and 60 days:

1. What can a launch template hold?
2. How long is the Spot notice?
3. Why diversify instance types?
4. What causes replacement loops?
5. Which pricing for a steady baseline?

## Wrapping up and further reading

Design as though any instance can vanish in the next two minutes. If that is safe, scaling, deploying and saving money all become easier.

Further reading:

- [AWS: Amazon EC2 instance types](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-types.html)
- [AWS: Auto Scaling groups](https://docs.aws.amazon.com/autoscaling/ec2/userguide/auto-scaling-groups.html)
- [AWS: Spot interruption notices](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html)
- [AWS: instance refresh](https://docs.aws.amazon.com/autoscaling/ec2/userguide/asg-instance-refresh.html)
