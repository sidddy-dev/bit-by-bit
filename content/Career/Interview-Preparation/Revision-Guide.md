---
title: "Revision guide: the whole curriculum"
date: 2026-12-29
tags: interview, revision, preparation
---

Two weeks before the loop there is no time to reread everything. What should you carry in your head, and where do you go when something is shaky?

Each section below gives the few ideas to hold for that track, then links to every note. Try to say the ideas aloud first. Open a note only for what you cannot explain.

## How to use it

No weak areas are recorded yet. When you find one, add it to the progress file and revise it first. Until then, weight your time by your target role using [interview loops and levels](MAANG-Interview-Loops-and-Levels.md).

```mermaid
flowchart LR
    R["Recall aloud"] --> C{"Explained it?"}
    C -->|yes| N["Next topic, revisit later"]
    C -->|no| O["Open the note, run its lab"]
    O --> R
```

Revisit after 1, 3, 7, 21 and 60 days.

## Linux

- Boot: firmware, bootloader, kernel, initramfs, init.
- Processes: fork and exec, signals, zombies; load includes uninterruptible waits.
- Memory: virtual addresses, page cache, the out of memory killer.
- Debug by resource: utilisation, saturation, errors.

- [Boot process](../../Linux/Boot_Process.md)
- [Processes, threads and signals](../../Linux/Process_And_Threads.md)
- [CPU scheduling](../../Linux/Scheduling.md)
- [Virtual memory](../../Linux/Virtual_Memory.md)
- [Memory under pressure](../../Linux/Linux_memory_under_pressure.md)
- [Filesystems and I/O](../../Linux/Filesystems-Inodes-and-the-Page-Cache.md)
- [Permissions and users](../../Linux/Permissions-Users-Sudo-and-Capabilities.md)
- [systemd and services](../../Linux/Systemd-Services-Restarts-Timers-and-Resource-Limits.md)
- [Namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md)
- [Linux networking stack](../../Linux/Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md)
- [Performance analysis](../../Linux/Linux-Performance-Analysis-USE-perf-and-Flame-Graphs.md)
- [Troubleshooting playbook](../../Linux/Linux-Troubleshooting-Playbook.md)
- [Shell and text processing](../../Linux/Shell-Pipelines-and-Text-Processing.md)

## Networking

- Say what happens when you type a URL: DNS, TCP or QUIC, TLS, HTTP.
- TCP gives order and reliability; congestion control sets the pace.
- A timeout suggests a route or filter; a refusal means nothing is listening.

- [OSI and TCP/IP models](../../Networking/OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md)
- [IP addressing and routing](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md)
- [TCP internals](../../Networking/TCP-Internals-Handshake-States-and-Congestion-Control.md)
- [UDP and QUIC](../../Networking/UDP-and-QUIC.md)
- [DNS](../../Networking/DNS-Resolution-Records-Caching-and-Debugging.md)
- [HTTP versions and caching](../../Networking/HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md)
- [TLS](../../Networking/TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md)
- [Load balancing](../../Networking/Load-Balancing-Algorithms-Health-Checks-and-Draining.md)
- [Proxies and API gateways](../../Networking/Proxies-and-API-Gateways-Timeouts-Retries-and-WebSockets.md)
- [CDNs and edge](../../Networking/CDN-and-Edge-Cache-Keys-Invalidation-and-DDoS.md)
- [Network debugging](../../Networking/Network-Debugging-ping-mtr-ss-tcpdump-and-curl-Timing.md)

## Programming and Git

- Git stores snapshots as objects; branches are movable pointers.
- Scripts fail loudly, can be rerun safely and have tests.
- Every network call has a timeout.

- [Git internals](../../DevOps/Git/Git-Internals-Objects-Refs-Index-and-Recovery.md)
- [Python for operations](../../Programming/Python/Python-for-Operations.md)
- [Python concurrency](../../Programming/Python/Python-Concurrency-Threads-Processes-and-Asyncio.md)
- [Go for infrastructure](../../Programming/Go/Go-for-Infrastructure.md)
- [Safe Bash scripting](../../Programming/Bash/Safe-Bash-Scripting.md)
- [Testing infrastructure code](../../Programming/Testing/Testing-Infrastructure-Code.md)
- [Reliable API clients](../../Programming/Patterns/Writing-Reliable-API-Clients.md)

## Containers

- A container is a process with namespaces and cgroups.
- Images are layers; later layers cannot remove earlier bytes.
- Not root, fewer capabilities, small images.

- [What a container really is](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md)
- [Images and layers](../../DevOps/Containers/Container-Images-and-Layers.md)
- [Building good images](../../DevOps/Containers/Building-Good-Container-Images.md)
- [Container runtimes](../../DevOps/Containers/Container-Runtimes-runc-containerd-and-CRI.md)
- [Container networking](../../DevOps/Containers/Container-Networking-Bridges-Port-Mapping-and-CNI.md)
- [Container storage](../../DevOps/Containers/Container-Storage-Layers-Volumes-and-Disk-Usage.md)
- [Container security](../../DevOps/Containers/Container-Security.md)

## Kubernetes

- Controllers reconcile desired and actual state.
- Scheduling uses requests; limits are enforced at run time.
- No traffic: check readiness and endpoints.

- [Architecture](../../Kubernetes/Fundamentals/Kubernetes-Architecture-and-Control-Loops.md)
- [Pods and workloads](../../Kubernetes/Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md)
- [Scheduling](../../Kubernetes/Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md)
- [Services and networking](../../Kubernetes/Networking/Services-DNS-kube-proxy-and-Network-Policy.md)
- [Ingress and Gateway API](../../Kubernetes/Networking/Ingress/Ingress-Gateway-API-and-TLS-at-the-Edge.md)
- [Storage](../../Kubernetes/Volumes/Persistent-Volumes-Storage-Classes-and-CSI.md)
- [Configuration and secrets](../../Kubernetes/Security/ConfigMaps-Secrets-and-Encryption-at-Rest.md)
- [Security](../../Kubernetes/Security/Authentication-RBAC-Pod-Security-and-Admission.md)
- [Autoscaling](../../Kubernetes/Scaling/Autoscaling-Pods-Nodes-and-Events.md)
- [Operators and CRDs](../../Kubernetes/Operators/Custom-Resources-Controllers-and-Operators.md)
- [Upgrades and multi-tenancy](../../Kubernetes/Operations/Cluster-Upgrades-Node-Draining-and-Multi-Tenancy.md)
- [Troubleshooting](../../Kubernetes/Troubleshooting/Troubleshooting-Playbook.md)

## AWS

- Explicit deny wins; otherwise something must allow.
- A packet needs a route and permission in both directions.
- Set RPO and RTO before choosing a recovery design.

- [IAM](../../AWS/01_aws-iam-allow-or-deny.md)
- [VPC networking](../../AWS/Networking/VPC-Networking-Subnets-Routing-and-Security.md)
- [Compute](../../AWS/Compute/EC2-Auto-Scaling-Spot-and-Graviton.md)
- [Storage](../../AWS/Storage/S3-EBS-EFS-and-Lifecycle.md)
- [Databases](../../AWS/Databases/RDS-Aurora-DynamoDB-and-ElastiCache.md)
- [Containers on AWS](../../AWS/Containers/EKS-ECS-Fargate-and-ECR.md)
- [Serverless and messaging](../../AWS/Serverless/Lambda-API-Gateway-SQS-SNS-and-EventBridge.md)
- [High availability and disaster recovery](../../AWS/Reliability/High-Availability-and-Disaster-Recovery.md)
- [Cost optimization](../../AWS/Cost/AWS-Cost-Optimization.md)
- [Cloud security](../../AWS/Security/KMS-Secrets-CloudTrail-GuardDuty-and-Landing-Zones.md)

## Infrastructure as code

- State maps code to real resources.
- Read every plan for replacements and deletions.
- Run it twice: the second run should change nothing.

- [Terraform fundamentals](../../DevOps/Infrastructure%20as%20Code/Terraform-Fundamentals.md)
- [State, drift and import](../../DevOps/Infrastructure%20as%20Code/State-Drift-Import-and-Refactoring.md)
- [Modules and environments](../../DevOps/Infrastructure%20as%20Code/Terraform-Modules-and-Environments.md)
- [Testing and policy as code](../../DevOps/Infrastructure%20as%20Code/Testing-Terraform-and-Policy-as-Code.md)
- [Configuration management](../../DevOps/Infrastructure%20as%20Code/Configuration-Management-with-Ansible.md)

## Delivery

- Build once, promote the same artifact.
- Limit who meets a bad release first, and be able to go back.
- Schema changes must work with the previous version.

- [CI pipeline design](../../DevOps/CI-CD/Designing-Fast-and-Reliable-CI-Pipelines.md)
- [Artifacts and versioning](../../DevOps/CI-CD/Artifacts-Versioning-and-Promotion.md)
- [Deployment strategies](../../DevOps/CI-CD/Deployment-Strategies-and-Rollback.md)
- [Progressive delivery](../../DevOps/CI-CD/Progressive-Delivery-and-Canary-Analysis.md)
- [GitOps](../../DevOps/GitOps/GitOps-with-Argo-CD-and-Flux.md)
- [Supply chain security](../../Security/Supply-Chain/SBOM-Signing-SLSA-and-Provenance.md)

## Observability

- Metrics detect, traces locate, logs explain.
- Sum buckets before taking a percentile.
- Page on user harm, using error budget burn.

- [Metrics and PromQL](../../Observability/Metrics/Metrics-Prometheus-and-PromQL.md)
- [Logging](../../Observability/Logging/Structured-Logging-Retention-and-Cost.md)
- [Tracing](../../Observability/Tracing/Distributed-Tracing-and-OpenTelemetry.md)
- [Alerting](../../Observability/Alerting/Alerting-That-People-Trust.md)
- [SLIs, SLOs and error budgets](../../Observability/SLI_SLO_And_Error_Budgets.md)

## Reliability

- Mitigate before explaining.
- Slow is often worse than down: timeouts and separate pools.
- Reviews fix systems, not people.

- [Incident response](../../SRE/Incident-Response.md)
- [Postmortems](../../SRE/Blameless-Postmortems.md)
- [Capacity and load testing](../../SRE/Capacity-Planning-and-Load-Testing.md)
- [Reliability patterns](../../SRE/Reliability-Patterns.md)
- [Chaos engineering](../../SRE/Chaos-Engineering.md)
- [Toil and on-call](../../SRE/Toil-and-Healthy-On-Call.md)

## Databases and distributed systems

- A timeout means unknown, so make retries idempotent.
- Replicas lag; say what a read may see.
- A majority commits; no quorum, no writes.
- The partition key decides how a system scales.

- [Storage engines and indexing](../../Databases/Storage-Engines-and-Indexing.md)
- [Transactions and isolation](../../Databases/Transactions-and-Isolation-Levels.md)
- [Replication](../../Databases/Replication.md)
- [Partitioning and sharding](../../Databases/Partitioning-and-Sharding.md)
- [SQL vs NoSQL](../../Databases/SQL-vs-NoSQL.md)
- [Distributed systems fundamentals](../../Software%20Engineering/Distributed%20Systems/Distributed-Systems-Fundamentals.md)
- [Consistency and CAP](../../Software%20Engineering/Distributed%20Systems/Consistency-Models-CAP-and-PACELC.md)
- [Consensus](../../Software%20Engineering/Distributed%20Systems/Consensus-and-Raft.md)
- [Caching](../../Software%20Engineering/System%20Design/Design-a-Distributed-Cache.md)
- [Queues and streams](../../Software%20Engineering/Distributed%20Systems/Queues-Streams-and-Delivery-Semantics.md)

## System design

- Requirements and numbers before boxes.
- Name the bottleneck, then the trade-off.
- Say what happens when each part fails.

- [How to approach it](../../Software%20Engineering/System%20Design/How-to-Approach-a-System-Design-Interview.md)
- [Estimation](../../Software%20Engineering/System%20Design/Back-of-the-Envelope-Estimation.md)
- [Scalability building blocks](../../Software%20Engineering/System%20Design/Scalability-Building-Blocks.md)
- [API design](../../Software%20Engineering/System%20Design/API-Design-REST-gRPC-Pagination-and-Idempotency.md)
- [URL shortener](../../Software%20Engineering/System%20Design/Design-a-URL-Shortener.md)
- [Rate limiter](../../Software%20Engineering/System%20Design/Design-a-Rate-Limiter.md)
- [Notification system](../../Software%20Engineering/System%20Design/Design-a-Notification-System.md)
- [Chat system](../../Software%20Engineering/System%20Design/Design-a-Chat-System.md)
- [News feed](../../Software%20Engineering/System%20Design/Design-a-News-Feed.md)
- [Distributed cache](../../Software%20Engineering/System%20Design/Design-a-Distributed-Cache.md)
- [Metrics and monitoring](../../Software%20Engineering/System%20Design/Design-a-Metrics-and-Monitoring-System.md)
- [Logging pipeline](../../Software%20Engineering/System%20Design/Design-a-Logging-Pipeline.md)
- [Job scheduler](../../Software%20Engineering/System%20Design/Design-a-Distributed-Job-Scheduler.md)
- [CI system](../../Software%20Engineering/System%20Design/Design-a-CI-System.md)
- [Deployment platform](../../Software%20Engineering/System%20Design/Design-a-Deployment-Platform.md)
- [Multi-region active-active](../../Software%20Engineering/System%20Design/Design-Multi-Region-Active-Active.md)
- [Object storage](../../Software%20Engineering/System%20Design/Design-an-Object-Storage-System.md)
- [LLM serving platform](../../Software%20Engineering/System%20Design/Design-an-LLM-Serving-Platform.md)

## Security

- Least privilege and short-lived credentials.
- Verify every token fully and check every object.
- Contain an intrusion while keeping the evidence.

- [Cryptography](../../Security/Cryptography/Cryptography-Basics-and-Key-Management.md)
- [Authentication and authorization](../../Security/Identity/Sessions-Tokens-OIDC-and-Access-Control.md)
- [Secrets management](../../Security/Secrets/Secrets-Management-and-Short-Lived-Credentials.md)
- [Network security](../../Security/Network/Zero-Trust-Segmentation-WAF-and-mTLS.md)
- [Threat modeling](../../Security/Threat-Modeling/Threat-Modeling-with-STRIDE.md)
- [Application security](../../Security/AppSec/OWASP-Top-10-Injection-SSRF-and-Dependencies.md)
- [Security incident response](../../Security/Incident-Response/Security-Incident-Response-and-Forensics-Basics.md)

## AI

- Models predict tokens; fluent is not the same as true.
- Check retrieval before blaming the model.
- The model proposes; your code decides.

- [How LLMs work](../../AI/LLM%20Fundamentals/How-LLMs-Work.md)
- [Embeddings and vector search](../../AI/RAG/Embeddings-and-Vector-Search.md)
- [Retrieval-augmented generation](../../AI/RAG/Retrieval-Augmented-Generation.md)
- [Agents and tools](../../AI/Agents/Agents-Tool-Calling-and-Guardrails.md)
- [Evaluation](../../AI/Evaluation/Evaluating-LLM-Systems.md)
- [Model serving](../../AI/LLM%20Infrastructure/Model-Serving-and-Inference-Optimization.md)
- [GPU infrastructure](../../AI/LLM%20Infrastructure/GPU-Infrastructure-on-Kubernetes.md)
- [LLM gateways](../../AI/LLM%20Infrastructure/LLM-Gateway-Routing-and-Response-Caching.md)
- [Observability, safety and cost](../../AI/LLM%20Infrastructure/LLM-Observability-Safety-and-Cost.md)
- [Fine-tuning basics](../../AI/LLM%20Fundamentals/Fine-Tuning-and-Training-Basics.md)

## Coding

- Clarify, give an example, state the approach, then code and test.
- Match the clue: sorted means two pointers or binary search; contiguous means a window or prefix sums; all options means backtracking or dynamic programming.
- State time and memory.

- [Complexity and approach](../../Software%20Engineering/Algorithms/Complexity-Analysis-and-the-Coding-Interview-Approach.md)
- [Arrays, strings and hashing](../../Software%20Engineering/Algorithms/Arrays-Strings-and-Hashing.md)
- [Two pointers](../../Software%20Engineering/Algorithms/Two-Pointers.md)
- [Sliding window](../../Software%20Engineering/Algorithms/Sliding-Window.md)
- [Prefix sums](../../Software%20Engineering/Algorithms/Prefix-Sums.md)
- [Stacks and queues](../../Software%20Engineering/Algorithms/Stacks-Queues-and-Monotonic-Stacks.md)
- [Linked lists](../../Software%20Engineering/Algorithms/Linked-Lists.md)
- [Binary search](../../Software%20Engineering/Algorithms/Binary-Search.md)
- [Trees](../../Software%20Engineering/Algorithms/Trees-and-Binary-Search-Trees.md)
- [Heaps](../../Software%20Engineering/Algorithms/Heaps-and-Priority-Queues.md)
- [Tries](../../Software%20Engineering/Algorithms/Tries.md)
- [BFS and DFS](../../Software%20Engineering/Algorithms/Graphs-BFS-and-DFS.md)
- [Topological sort](../../Software%20Engineering/Algorithms/Topological-Sort.md)
- [Union-find](../../Software%20Engineering/Algorithms/Union-Find.md)
- [Shortest paths](../../Software%20Engineering/Algorithms/Shortest-Paths.md)
- [Intervals](../../Software%20Engineering/Algorithms/Intervals.md)
- [Greedy](../../Software%20Engineering/Algorithms/Greedy-Algorithms.md)
- [Backtracking](../../Software%20Engineering/Algorithms/Backtracking.md)
- [Dynamic programming, one dimension](../../Software%20Engineering/Algorithms/Dynamic-Programming-One-Dimensional.md)
- [Dynamic programming, two dimensions](../../Software%20Engineering/Algorithms/Dynamic-Programming-Two-Dimensional-and-Knapsack.md)
- [Bit manipulation](../../Software%20Engineering/Algorithms/Bit-Manipulation.md)
- [Concurrency problems](../../Software%20Engineering/Algorithms/Concurrency-Problems.md)
- [Log parsing and aggregation](../../Software%20Engineering/Algorithms/Log-Parsing-and-Aggregation.md)
- [Rate limiting and retries](../../Software%20Engineering/Algorithms/Rate-Limiting-and-Retry-with-Backoff.md)
- [LRU cache and API client](../../Software%20Engineering/Algorithms/LRU-Cache-and-API-Client-Design.md)

## Behavioural

- Use your own true stories, with your actions and the result.
- Show listening, a hard moment and what changed.
- Prepare one story each for ownership, ambiguity, conflict, failure and influence.

- [STAR and the story bank](../../Career/Behavioral/STAR-Method-and-Building-a-Story-Bank.md)
- [Ownership](../../Career/Behavioral/Ownership-and-Delivering-Results.md)
- [Ambiguity](../../Career/Behavioral/Dealing-With-Ambiguity.md)
- [Conflict](../../Career/Behavioral/Conflict-and-Disagreement.md)
- [Failure](../../Career/Behavioral/Failure-and-Learning.md)
- [Influence](../../Career/Behavioral/Leading-Without-Authority.md)
- [Customer obsession](../../Career/Behavioral/Customer-Obsession-and-Impact.md)
- [Incidents under pressure](../../Career/Behavioral/Handling-Incidents-Under-Pressure.md)
- [Mentoring](../../Career/Behavioral/Mentoring-and-Raising-the-Bar.md)
- [Why this company](../../Career/Behavioral/Why-This-Company-and-Your-Career-Story.md)

## The last days

- [Interview loops and levels](MAANG-Interview-Loops-and-Levels.md)
- [Troubleshooting round playbook](Troubleshooting-Interview-Playbook.md)

Do mock interviews aloud, rest and do not start new topics the night before.
