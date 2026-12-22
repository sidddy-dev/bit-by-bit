---
title: Fundamental of Distributed System.md
date: 2026-12-20
---

A distributed system is a collection of independent computers that work together and appear to the user as a single system. The machines (called nodes) communicate over a network, coordinating by passing messages rather than sharing memory.

A good analogy is a restaurant. One person doing everything (cooking, serving, billing) is a single computer. A restaurant with a kitchen team, waiters, and a cashier who coordinate by passing orders to each other is a distributed system.

### Why it is needed
1. **One machine has a limit**. Even the most powerful server can only handle so many users, so at some point you must use many machines. Buying a bigger machine is expensive and eventually impossible. Adding more ordinary machines (horizontal scaling) is cheaper and has no hard ceiling.
2. **One machine can fail**. If your whole app runs on one server, a crash or power cut takes it all down. With many machines holding copies of the data, the system keeps working when one fails. That is why WhatsApp or Netflix almost never go fully down.
3. **Users are spread across the world**. A server in the US feels slow to someone in Mumbai. Placing servers in several regions reduces the delay (latency).
4. **Data is too big for one machine**. Billions of photos, videos, or transactions can't fit on a single disk or be processed by a single CPU, so data is split across machines (sharding).