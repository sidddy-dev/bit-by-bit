---
title: "Alerting that people trust"
date: 2026-12-29
tags: observability, alerting, sre, on-call, interview
---

An engineer is woken three times a night. Two of the pages clear by themselves and one is a full disk on a machine nobody uses. On the fourth night, a real outage page is ignored for twenty minutes. How should alerting be designed?

The short answer: **page only when a person must act now** because users are affected or soon will be. Send everything else to a ticket or a dashboard, group related alerts, and review and delete rules regularly.

## Why it matters

Alert design shows operational maturity. Interviewers ask what you would page on, and how you would fix a noisy rotation.

This builds on [SLIs, error budgets and burn rates](../SLI_SLO_And_Error_Budgets.md), which explains the thresholds, and [metrics](../Metrics/Metrics-Prometheus-and-PromQL.md).

## The pieces involved

```mermaid
flowchart LR
    R["Alert rules"] --> F["Firing alerts"]
    F --> M["Alert manager: group, silence, inhibit"]
    M --> P["Page"]
    M --> T["Ticket or chat"]
```

| | Symptom alert | Cause alert |
|---|---|---|
| Example | Checkout errors above budget burn | CPU at 90% |
| Means | Users are hurting | Something might be |
| Good for | Paging | Diagnosis, tickets |

Page on causes only when failure is certain and close, such as a disk that will be full in hours.

## A good alert

- **Actionable:** there is something to do.
- **Urgent:** it cannot wait until morning.
- **Owned:** one team receives it.
- **Explained:** what is wrong, how bad, a dashboard and a runbook.

## Reducing noise

| Technique | Effect |
|---|---|
| Duration or two windows | Ignores short blips |
| Grouping | One notification for many instances |
| Inhibition | Suppresses effects when the cause already fired |
| Silences | Planned work, with an expiry |
| Deletion | The most effective one |

Review each page: did someone need to act? Track pages per shift, share that needed no action and repeats.

Also alert when **data is missing**, and check that the alerting system itself is alive.

## Hands-on lab

Goal: unit test a two-window burn rate alert against a blip and a real outage.

You need Docker. `promtool` tests alert rules against made-up series.

```bash
LAB=$(mktemp -d)
chmod 755 "$LAB"
cd "$LAB"
cat > rules.yml <<'EOF'
groups:
  - name: slo
    rules:
      - alert: FastBurn
        expr: >
          sum(rate(requests_total{code="500"}[1h])) / sum(rate(requests_total[1h])) > 14.4 * 0.001
          and
          sum(rate(requests_total{code="500"}[5m])) / sum(rate(requests_total[5m])) > 14.4 * 0.001
        labels:
          severity: page
EOF
cat > test.yml <<'EOF'
rule_files: [rules.yml]
evaluation_interval: 1m
tests:
  - name: a one minute blip does not page
    interval: 1m
    input_series:
      - series: 'requests_total{code="200"}'
        values: '0+1000x120'
      - series: 'requests_total{code="500"}'
        values: '0+0x60 500+0x60'
    alert_rule_test:
      - eval_time: 62m
        alertname: FastBurn
        exp_alerts: []

  - name: a 30 minute outage pages, then clears soon after recovery
    interval: 1m
    input_series:
      - series: 'requests_total{code="200"}'
        values: '0+950x200'
      - series: 'requests_total{code="500"}'
        values: '0+0x60 50+50x29 1500+0x60'
    alert_rule_test:
      - eval_time: 70m
        alertname: FastBurn
        exp_alerts: []
      - eval_time: 80m
        alertname: FastBurn
        exp_alerts:
          - exp_labels:
              severity: page
      - eval_time: 100m
        alertname: FastBurn
        exp_alerts: []
EOF
docker run --rm --entrypoint promtool -v "$LAB:/work:ro" -w /work prom/prometheus:v3.5.0 test rules test.yml
```

Expected: `SUCCESS`. The blip never pages. The outage, at 5% errors against a 99.9% objective, pages once enough of the hour is affected and stops a few minutes after recovery, although the one hour ratio is still high.

The delay before paging is the price of ignoring blips. A far worse outage crosses the threshold much sooner.

### Break it

- Remove the five minute condition and rerun: which expectation fails?
- Change the outage to 50% errors and find when it pages now.
- Add a test with no traffic at all and decide what should happen.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Flapping | Threshold near normal values | Longer window, hold the alert |
| Storm of pages | No grouping or inhibition | Configure both |
| No page during outage | Data missing, silenced or misrouted | Test routes, alert on absence |
| Low traffic noise | One failure is a large share | Minimum request count |
| Alert nobody understands | No context | Annotations and runbook |

## Production notes

- Keep rules in version control with tests.
- Give every silence an owner and end time.
- Test the paging path regularly.
- Let whoever is paged change or delete the rule.

## Interview questions

### Basic

1. Symptom or cause alert?
2. What should a page contain?

### Intermediate

3. Why two windows?
4. What is inhibition?

### Senior and staff

5. A team gets 100 pages a week. Fix it.
6. How do you alert for a batch job?

### Scenario

7. An outage was reported by a customer before any alert. What do you do?

## Answer outlines

### 1. Difference

What users experience against what may lead to it.

### 2. Content

Impact, scope, severity, links and first steps.

### 3. Windows

Long for significance, short to confirm it is still happening.

### 4. Inhibition

Muting dependent alerts while their cause is firing.

### 5. Noise

Measure by rule, delete or demote the unactionable, fix top causes, move to objective based alerts and review weekly.

### 6. Batch

Alert on the age of the last success and on results being wrong or late, not on process metrics.

### 7. Customer first

Find which signal would have shown it, add and test an alert on user experience, and check coverage for similar paths.

## Quick recall

- Page for action now.
- Symptoms first.
- Group and inhibit.
- Test the rules.
- Delete noise.

Review these after 1, 3, 7, 21 and 60 days:

1. Four properties of a good alert?
2. When may a cause page?
3. Why did the blip not page?
4. What clears an alert quickly?
5. Which numbers describe a noisy rotation?

## Wrapping up and further reading

Every page spends a little of someone's trust. Make sure it is worth it.

Further reading:

- [Google SRE workbook: alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus: alerting practices](https://prometheus.io/docs/practices/alerting/)
- [Prometheus: unit testing rules](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Prometheus: Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/)
