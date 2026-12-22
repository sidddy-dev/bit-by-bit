---
title: SLI, SLO, Error Budgets and Burn-Rate Alerting
date: 2026-12-20
---

# SLI, SLO, Error Budgets and Burn-Rate Alerting

**Why this matters:** This is the core of the SRE round. It answers the question behind most incident scenarios: *"How do you decide when to page someone?"*

**The big idea in one line:** Don't aim for 100% reliability. Pick a realistic target, measure against it, and use the leftover room (the error budget) to decide how fast you can ship and when you must slow down.

---

## 1. The Three Terms

| Term | Plain meaning | Example |
|------|---------------|---------|
| **SLI** (Service Level *Indicator*) | A measurement: what fraction of events were good? | % of HTTP requests that return non-5xx in under 300 ms |
| **SLO** (Service Level *Objective*) | Your internal target for that measurement over a time window | 99.9% over a rolling 30 days |
| **SLA** (Service Level *Agreement*) | A contract with customers, with penalties if broken | Service credits if availability drops below 99.5% |

**How they connect:** SLI is the **thermometer reading**, SLO is the **temperature you want**, SLA is the **promise you made to the customer** (with a refund if you miss).

### Good events vs valid events

```
SLI = good events / valid events
```

- **Good event:** a request that met your definition of success (e.g. returned 200 in under 300 ms).
- **Valid event:** a request that counts in the calculation. Requests that are the client's fault (e.g. 4xx caused by bad input) are **excluded** from the denominator, because you can't be blamed for them.

**Example:** In one hour you get 10,000 requests. 500 are 4xx client mistakes (excluded). Of the remaining 9,500 valid requests, 9,450 succeeded fast enough.

```
SLI = 9,450 / 9,500 = 99.47%
```

### Rule: SLO must be stricter than SLA

| | Target |
|---|---|
| SLA (promised to customer) | 99.5% |
| SLO (internal goal) | 99.9% |

The gap gives you time to **notice and fix problems before you owe customers money**. If the SLO equals the SLA, the first time you miss your goal you are already paying penalties.

---

## 2. Choosing Good SLIs

**Principle:** Measure what the **user experiences**, not what your servers report. A server can say "I'm healthy" while the load balancer is dropping traffic.

| SLI type | Formula | Example |
|----------|---------|---------|
| **Availability** | Successful requests / Valid requests | Checkout API returns non-5xx |
| **Latency** | Requests faster than threshold / Valid requests | 95% of searches finish in under 300 ms |
| **Correctness / Freshness** | Correct (or fresh) outputs / Total outputs | Dashboard data is less than 5 minutes old |
| **Throughput / Durability** | Jobs completed (or data preserved) / Jobs submitted (or stored) | Nightly batch finishes on time; no stored object is lost |

**Tips:**
- Measure as close to the user as practical: load balancer logs or client-side metrics.
- For latency, use **percentiles or threshold ratios, never averages**. An average of 200 ms can hide the fact that 5% of users wait 5 seconds.
- Exclude invalid requests (client-caused 4xx) from the denominator.

---

## 3. Error Budget

```
Error budget = 1 - SLO
```

It is the amount of failure you are **allowed** while still meeting your SLO.

### Time-based view (30-day window = 43,200 minutes)

| SLO | Error budget | Allowed full downtime per 30 days |
|-----|--------------|-----------------------------------|
| 99% | 1% | about 7.2 hours |
| 99.9% | 0.1% | about 43.2 minutes |
| 99.99% | 0.01% | about 4.3 minutes |

Each extra "9" cuts the allowed downtime by 10x, and costs far more effort and money to achieve.

### Request-based view

With 100 million requests per month and a 99.9% SLO:

```
Budget = 0.1% x 100,000,000 = 100,000 failed requests allowed per month
```

### What the budget is *for*

It turns the dev-vs-ops argument into a data-driven decision:

| Budget state | What the team does |
|--------------|--------------------|
| **Budget remaining** | Ship features, run experiments, take risks |
| **Budget exhausted** | Freeze risky launches; spend effort on reliability work |

**Example error-budget policy:**
- Over 50% of budget left: normal release pace.
- Under 25% left: only low-risk releases, extra review.
- Budget at 0%: feature freeze until reliability improves or the window resets.

---

## 4. Burn Rate

**Burn rate** = how fast you are consuming the budget compared with the "exactly on target" pace.

```
burn rate = observed error rate / (1 - SLO)
```

| Burn rate | Meaning (30-day window) |
|-----------|-------------------------|
| **1** | You will use exactly 100% of the budget by the end of the window. Sustainable. |
| **2** | Budget gone in 15 days |
| **6** | Budget gone in 5 days |
| **14.4** | Budget gone in about 2 days (30 / 14.4 = 2.08) |
| **720** | Budget gone in about 1 hour (full outage) |

### Worked example

SLO = 99.9%, so budget = 0.1% (0.001). Suddenly 1.44% of requests start failing.

```
burn rate = 0.0144 / 0.001 = 14.4
```

At this speed, the entire monthly budget is gone in about 2 days. That is serious, so someone should be paged.

**How much budget does 1 hour at 14.4 burn?**

```
Budget consumed = burn rate x (alert window / SLO window)
                = 14.4 x (1 h / 720 h)
                = 0.02 = 2%
```

(A 30-day window is 720 hours.)

### Another example (a slower leak)

Error rate is 0.5%, so burn rate = 0.005 / 0.001 = **5**. Budget runs out in 6 days. That is bad but not a 3 AM emergency, so it is a ticket or a next-morning issue.

---

## 5. Why Naive Alerting Fails

| Approach | Problem |
|----------|---------|
| Alert when error rate > X% over a **short** window | **Noisy.** Pages for tiny blips that barely cost any budget. |
| Alert on a **long** window only | **Slow.** Detects problems late, and stays red long after recovery. |
| **Cause-based** alerts (CPU high, pod restarts) | Often do not affect users, so they cause **alert fatigue**. |

**Better idea:** Alert on **symptoms users feel** (budget burning), not on internal causes.

---

## 6. Multi-Window, Multi-Burn-Rate Alerts

*(From the Google SRE Workbook, the recommended approach.)*

**Rule:** Each alert fires only if **both** a long window and a short window exceed the burn-rate threshold.

- **Long window:** proves the problem is significant (not a blip).
- **Short window:** confirms it is **still happening right now**, so the alert clears quickly after recovery.

| Severity | Burn rate | Long window | Short window | Budget consumed | Action |
|----------|-----------|-------------|--------------|-----------------|--------|
| Page | 14.4 | 1 h | 5 min | 2% | Wake someone up |
| Page | 6 | 6 h | 30 min | 5% | Wake someone up |
| Ticket | 1 | 3 days | 6 h | 10% | Handle in working hours |

**Reading the table:**
- **Fast, severe burn** (14.4): caught within an hour, pages immediately.
- **Medium burn** (6): a slower problem that still threatens the budget within days, so it still pages.
- **Slow burn** (1): a quiet leak that would drain the budget by month end. It needs a fix, but not at 3 AM, so it creates a ticket.

### Why two windows? (Example)

An outage starts at 10:00 and is fixed at 10:20.

- **Only the 1 h window:** it stays above the threshold until about 11:00, so the alert keeps firing long after the fix, which is annoying and misleading.
- **1 h and 5 min together:** at 10:25 the 5-minute window is clean again, so the alert **resets within minutes** of recovery.

### Example alert logic (pseudo-rule)

```
ALERT (page) if:
    burn_rate over last 1 hour   > 14.4
    AND
    burn_rate over last 5 minutes > 14.4
```

---

## 7. Quick Revision Cheat Sheet

- **SLI** = measurement (good / valid events)
- **SLO** = target for the SLI (always stricter than the SLA)
- **SLA** = contract with penalties
- **Error budget** = `1 - SLO`
- **Burn rate** = `error rate / (1 - SLO)`
- 99.9% over 30 days gives about 43 minutes of downtime
- **Page** on fast burn (14.4 over 1 h/5 min, 6 over 6 h/30 min); **ticket** on slow burn (1 over 3 d/6 h)
- Use **two windows** so alerts are significant **and** reset quickly
- Alert on **symptoms (budget burn)**, not causes (CPU, restarts)

---

## 8. Likely Interview Questions

**Q: What's the difference between SLI, SLO and SLA?**
SLI is the measurement, SLO is the internal target for it, and SLA is the customer-facing contract with penalties. The SLO is set stricter than the SLA.

**Q: What is an error budget and why use it?**
It is `1 - SLO`, the amount of unreliability you can afford. It lets teams trade reliability against feature velocity using data: budget left means ship faster, budget gone means focus on stability.

**Q: Why not target 100%?**
It is extremely expensive, users cannot tell the difference beyond a point (their own network is less reliable), and it blocks all change, since every release carries risk.

**Q: What is burn rate?**
How fast you consume the budget relative to the sustainable pace. A burn rate of 1 means you finish the window exactly at 0% budget; 14.4 means the monthly budget is gone in about 2 days.

**Q: Why use multi-window burn-rate alerts?**
The long window avoids paging on blips, and the short window makes the alert stop quickly once the issue is fixed. Different burn rates separate "wake someone up" from "fix it tomorrow".

**Q: Your 99.9% SLO had a 30-minute outage this month. What now?**
30 minutes is about 69% of the 43.2-minute budget. Check the remaining budget, apply the error-budget policy (slow or freeze risky releases if it is low), and run a postmortem.