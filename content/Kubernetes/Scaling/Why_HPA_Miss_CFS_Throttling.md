---
title: Why your HPA can miss CFS throttling
date: 2026-12-26
---

Your latency-sensitive service shows about 26% CPU throttling. Its Horizontal Pod Autoscaler (HPA) reports 0% CPU utilization against a 90% target. Each pod has a 1 core request and a 2 core limit. How can both be true?

They measure different things. The HPA looks at CPU used, averaged over a sampling window and divided by the request. Throttling counts the short scheduling periods in which a container ran out of its quota, which comes from the limit. Short bursts can hit the limit while barely moving the average.

## Who reads what

```mermaid
flowchart LR
    C[Container cgroup] -->|CPU time used| K[kubelet]
    K --> MS[metrics-server]
    MS --> H[HPA: usage / request]
    C -->|periods and throttled periods| CA[cAdvisor]
    CA --> P[Prometheus: throttled / periods]
    L[limit: 2 cores] --> C
```

The HPA never sees the throttling counters on this path, and the limit is not part of its calculation.

## How the two numbers diverge

A 2 core limit means 200 ms of CPU time in every 100 ms period, shared by all threads in the container. If eight threads wake together on eight free cores, they use the 200 ms in 25 ms and wait for the remaining 75 ms.

```mermaid
sequenceDiagram
    participant Q as Requests arrive
    participant C as Container
    participant H as HPA
    Q->>C: burst of work
    Note over C: 0 to 25 ms, quota used up
    Note over C: 25 to 100 ms, throttled
    Note over C: next period, work finishes
    Note over C: long quiet gap
    H->>C: average CPU usage?
    C-->>H: very little
```

The throttling ratio is normally calculated over periods in which the container had something to run. Quiet time adds nothing to the denominator, but it does pull down the average. For example, over one minute:

| Activity | CPU time |
|---|---|
| 10 throttled periods at 200 ms each | 2.0 s |
| 30 other active periods at 20 ms each | 0.6 s |
| Total, over 60 s | 2.6 s, or about 0.04 core |

That is 25% throttling and about 4% utilization of a 1 core request.

The HPA also checks only every 15 seconds by default, on metrics that are already averaged. By the time it could add a pod, a 100 ms burst is long over.

## Do not accept 0% without checking

A real 0% means the pods averaged less than 10 millicores each at that reading. In one minute that is under 0.6 seconds of CPU, enough for at most three periods at the full 2 core quota. So 0% and 26% are unlikely to describe the same busy moment.

```bash
kubectl describe hpa <hpa-name> -n <namespace>
kubectl top pods -n <namespace> --containers
```

Check these:

- The two numbers may cover different time ranges. Line up the throttling graph with the HPA reading.
- `scaleTargetRef` should point at the workload you are graphing.
- Throttling may come from a sidecar with its own small limit. Split the query by container.
- A `Resource` metric combines all containers in the pod, so idle sidecars dilute a busy application container.
- The HPA conditions and events should show no metric errors.

```promql
sum by (pod, container) (rate(container_cpu_cfs_throttled_periods_total{namespace="<namespace>", container!=""}[5m]))
  /
sum by (pod, container) (rate(container_cpu_cfs_periods_total{namespace="<namespace>", container!=""}[5m]))
```

Also remember that 26% is the share of periods that were throttled. It does not mean 26% of requests were slow or 26% of CPU was lost. Compare it with p99 latency, and with `container_cpu_cfs_throttled_seconds_total`.

## Reproduce it

This script wakes two processes every 2 seconds, and each does 40 ms of work.

```python
import os, time

def burn(cpu_seconds):
    end = time.process_time() + cpu_seconds
    while time.process_time() < end:
        pass

WORKERS, BURSTS, EVERY = 2, 15, 2.0
start = time.monotonic()
for _ in range(WORKERS):
    if os.fork() == 0:
        for i in range(BURSTS):
            time.sleep(max(0, start + i * EVERY - time.monotonic()))
            burn(0.04)
        os._exit(0)
for _ in range(WORKERS):
    os.wait()
time.sleep(max(0, start + BURSTS * EVERY - time.monotonic()))
```

Save it as `burst_demo.py`. It needs at least 2 CPUs. On a test machine with cgroup v1, run as root:

```bash
G=/sys/fs/cgroup/cpu/burst-demo; A=/sys/fs/cgroup/cpuacct/burst-demo
mkdir $G $A
echo 100000 > $G/cpu.cfs_period_us
echo 50000  > $G/cpu.cfs_quota_us
sh -c "echo \$\$ > $G/cgroup.procs; echo \$\$ > $A/cgroup.procs; exec python3 burst_demo.py"
cat $G/cpu.stat
cat $A/cpuacct.usage
rmdir $G $A
```

A 30 second run on a 2 CPU machine gave:

```text
nr_periods 45
nr_throttled 15
throttled_time 595766195
usage (ns) 1222625226
```

A third of the periods were throttled, while average usage was 0.04 core. Against a 0.25 core request, an HPA would see about 16%.

## Sizing requests and limits

Start from measurements covering at least one full traffic cycle, per container:

```promql
quantile_over_time(0.95,
  rate(container_cpu_usage_seconds_total{namespace="<namespace>", container="<app>"}[1m])[7d:1m])
```

- CPU request: around the p90 to p95 of per-pod usage under normal peak load. If usage is far below 1 core, the current request reserves capacity nobody uses and makes the HPA slow to react.
- HPA target: for a latency-sensitive service, start around 60 to 70% instead of 90%. You need headroom while new pods start, and with the default 10% tolerance a 90% target does not scale up until usage passes 99%.
- Replicas: set `minReplicas` high enough to absorb a normal burst without waiting for scaling.
- Memory: set the request from observed peak use plus headroom, with the limit equal to it.

Change the request and the target together, and load test. Lowering the request alone raises the utilization percentage and changes how many pods you get.

To stop sidecars from hiding the application's usage, scale on one container:

```yaml
metrics:
  - type: ContainerResource
    containerResource:
      name: cpu
      container: <app>
      target:
        type: Utilization
        averageUtilization: 65
```

## Should you remove the CPU limit?

For this service, I would remove it, provided the request is sized from data. The request still gives the container its share when the node is contended, and without a quota there is no CFS throttling from the pod's own limit.

```yaml
resources:
  requests:
    cpu: "<measured>"
    memory: "<measured>"
  limits:
    memory: "<same as request>"
```

```mermaid
flowchart TD
    A[Bursts are being throttled] --> B{Policy or quota requires CPU limits?}
    B -->|Yes| C[Raise the limit, for example to 3 or 4 cores, and measure]
    B -->|No| D{Do all neighbours have sensible requests?}
    D -->|No| E[Fix requests first]
    D -->|Yes| F[Remove the CPU limit on a canary]
    F --> G{p99 better and node healthy?}
    G -->|Yes| H[Roll out]
    G -->|No| I[Restore a higher limit and investigate]
```

Before you do it:

- Check for a `LimitRange` that adds a default limit back.
- Set runtime parallelism deliberately. Without a limit, some runtimes size themselves from the node's CPU count.
- Accept that performance may vary with how much idle CPU the node has.
- A check that all containers have limits, or a need for Guaranteed QoS, can rule this out.

Find out why it bursts, too. Hitting 2 cores within a period needs at least three threads running at once. Thread pools, garbage collection and fan-out are good places to look.

## Troubleshooting

| What you see | Likely cause | What to check |
|---|---|---|
| Throttling high, HPA low | Short bursts | Throttling against p99 latency |
| HPA shows `<unknown>` | Missing metrics or requests | metrics-server and the pod spec |
| One container throttled, pod usage low | Per-container limit | Query grouped by container |
| Still throttled after scaling out | Each request is itself parallel | Threads per request, the limit |
| Latency high without throttling | Something other than quota | Node CPU pressure, I/O, dependencies |

## Wrapping up

The HPA answers whether you need more pods on average. Throttling tells you whether a container was stopped within a short period. For a latency-sensitive service you need to watch both, along with p99 latency.