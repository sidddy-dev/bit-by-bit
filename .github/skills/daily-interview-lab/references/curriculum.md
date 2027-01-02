# Curriculum

The syllabus for a MAANG-level DevOps, SRE, platform, and AI infrastructure engineer. Each row is one blog. "Covers" lists what the article must include at minimum; go deeper where the topic needs it. Paths are relative to `content/`.

## Choosing the next topic

There are four tracks. Count the topics in each track with status `done` (articles written by this lab; `existing` and `skipped` topics do not count), then pick the first rule that applies:

1. Coding count is less than main count divided by 2 (rounded down): write the next coding topic.
2. System design count is less than main count divided by 4 (rounded down): write the next system design topic.
3. Behavioral count is less than main count divided by 6 (rounded down): write the next behavioral topic.
4. Otherwise: write the next main topic.

Within a track, take the lowest-numbered pending ID. When the learner has an interview scheduled, move the topics that matter most for that role and company forward, and record the change in the progress file. If the learner names a topic, write it now and leave the rotation counts to catch up.

## Main track

### 1. Linux and operating systems (`Linux/`)

| ID | Topic | Covers |
|---|---|---|
| LNX-01 | Boot process | Firmware, bootloader, kernel, initramfs, root switch, systemd targets, diagnosing where boot stopped |
| LNX-02 | Processes, threads and signals | fork/exec, PID 1, zombies and orphans, states, signals, graceful shutdown in containers |
| LNX-03 | CPU scheduling | CFS/EEVDF, nice, run queues, context switches, CPU affinity, cgroup CPU quota and throttling |
| LNX-04 | Memory and virtual memory | Address spaces, paging, page faults, page cache, RSS vs PSS, swap, overcommit, OOM killer, cgroup memory |
| LNX-05 | Filesystems and I/O | VFS, inodes, dentries, links, page cache, writeback, fsync, block layer, I/O schedulers, ENOSPC causes, iostat |
| LNX-06 | Permissions and users | Users, groups, modes, setuid, ACLs, capabilities, sudo, umask |
| LNX-07 | systemd and services | Units, dependencies, restart policies, journald, timers, resource controls |
| LNX-08 | Namespaces and cgroups | Each namespace type, cgroup v2 controllers, how containers are built from them |
| LNX-09 | Linux networking stack | Interfaces, routing, netfilter and nftables/iptables, conntrack, sockets, sysctls |
| LNX-10 | Performance analysis | USE method, load average, PSI, perf, flame graphs, eBPF tools, profiling |
| LNX-11 | Linux troubleshooting playbook | First 60 seconds, strace, lsof, dmesg, core dumps, live debugging scenarios |
| LNX-12 | Shell and text processing | Pipelines, quoting, exit codes, grep, sed, awk, jq, safe Bash scripting |

### 2. Networking (`Networking/`)

| ID | Topic | Covers |
|---|---|---|
| NET-01 | OSI and TCP/IP models | Layers, encapsulation, MTU, ARP, what happens when you type a URL |
| NET-02 | IP addressing and routing | CIDR, subnets, NAT, private ranges, IPv6 basics, BGP at a high level |
| NET-03 | TCP internals | Handshake, states, TIME_WAIT, retransmits, flow and congestion control, keepalives |
| NET-04 | UDP and QUIC | Datagram trade-offs, QUIC streams, connection migration |
| NET-05 | DNS | Resolution path, record types, TTLs, caching, split horizon, debugging with dig |
| NET-06 | HTTP/1.1, HTTP/2 and HTTP/3 | Semantics, connections, multiplexing, head-of-line blocking, headers, caching |
| NET-07 | TLS | Handshake, certificates and chains, SNI, mTLS, ALPN, common failures |
| NET-08 | Load balancing | L4 vs L7, algorithms, health checks, connection draining, consistent hashing |
| NET-09 | Proxies and API gateways | Forward and reverse proxies, NGINX and Envoy, timeouts, retries, WebSockets |
| NET-10 | CDNs and edge | Caching rules, cache keys, invalidation, anycast, DDoS protection |
| NET-11 | Network debugging | ping, traceroute, mtr, ss, tcpdump, Wireshark, curl timing, packet loss analysis |

### 3. Programming and automation (`Programming/`, `DevOps/Git/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| PRG-01 | Git internals | `DevOps/Git/` | Objects, refs, the index, merge vs rebase, reflog, recovering lost work |
| PRG-02 | Python for operations | `Programming/Python/` | Structure, subprocess, error handling, logging, packaging, virtual environments |
| PRG-03 | Python concurrency | `Programming/Python/` | GIL, threads, multiprocessing, asyncio, when to use each |
| PRG-04 | Go for infrastructure | `Programming/Go/` | Types, errors, goroutines, channels, context, building CLIs |
| PRG-05 | Bash scripting done safely | `Programming/Bash/` | strict mode, quoting, traps, idempotency, ShellCheck |
| PRG-06 | Testing infrastructure code | `Programming/Testing/` | Unit, integration, contract tests, mocks, test pyramid for ops code |
| PRG-07 | Writing reliable API clients | `Programming/Patterns/` | Timeouts, retries with backoff and jitter, idempotency keys, pagination, rate limits |

### 4. Containers (`DevOps/Containers/`)

| ID | Topic | Covers |
|---|---|---|
| CTR-01 | What a container really is | Namespaces, cgroups, root filesystem, comparison with VMs |
| CTR-02 | Images and layers | OCI image spec, layers, overlayfs, registries, digests vs tags |
| CTR-03 | Building good images | Dockerfiles, multi-stage builds, caching, minimal and distroless images |
| CTR-04 | Container runtimes | OCI runtime spec, runc, containerd, CRI, how kubelet starts a container |
| CTR-05 | Container networking | Bridge, veth, port mapping, CNI |
| CTR-06 | Container storage | Volumes, bind mounts, overlay writable layer, disk usage |
| CTR-07 | Container security | Root vs rootless, capabilities, seccomp, AppArmor/SELinux, image scanning |

### 5. Kubernetes (`Kubernetes/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| K8S-01 | Architecture | `Kubernetes/Fundamentals/` | API server, etcd, scheduler, controllers, kubelet, reconciliation loop |
| K8S-02 | Pods and workloads | `Kubernetes/Fundamentals/` | Pod lifecycle, probes, Deployments, StatefulSets, DaemonSets, Jobs |
| K8S-03 | Scheduling | `Kubernetes/Scheduling/` | Requests and limits, QoS, affinity, taints, topology spread, preemption |
| K8S-04 | Services and networking | `Kubernetes/Networking/` | Pod network model, CNI, Services, kube-proxy, DNS, NetworkPolicy |
| K8S-05 | Ingress and Gateway API | `Kubernetes/Networking/Ingress/` | Ingress controllers, Gateway API, TLS termination |
| K8S-06 | Storage | `Kubernetes/Volumes/` | PV, PVC, StorageClass, CSI, access modes, StatefulSet storage |
| K8S-07 | Configuration and secrets | `Kubernetes/Security/` | ConfigMaps, Secrets, encryption at rest, external secret stores |
| K8S-08 | Security | `Kubernetes/Security/` | Authentication, RBAC, service accounts, Pod Security Standards, admission control |
| K8S-09 | Autoscaling | `Kubernetes/Scaling/` | HPA, VPA, cluster autoscaler and Karpenter, KEDA |
| K8S-10 | Operators and CRDs | `Kubernetes/Operators/` | Custom resources, controllers, writing an operator |
| K8S-11 | Upgrades and multi-tenancy | `Kubernetes/Operations/` | Version skew, PodDisruptionBudgets, node draining, namespaces vs clusters |
| K8S-12 | Troubleshooting | `Kubernetes/Troubleshooting/` | CrashLoopBackOff, Pending, OOMKilled, DNS, networking, node issues |

### 6. Cloud: AWS (`AWS/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| AWS-01 | IAM | `AWS/IAM/` | Policy evaluation, roles, STS, cross-account access, OIDC federation, SCPs |
| AWS-02 | VPC networking | `AWS/Networking/` | Subnets, route tables, gateways, security groups vs NACLs, endpoints, peering, Transit Gateway |
| AWS-03 | Compute | `AWS/Compute/` | EC2 types, Auto Scaling groups, launch templates, Spot, Graviton |
| AWS-04 | Storage | `AWS/Storage/` | S3 consistency and storage classes, EBS, EFS, lifecycle policies |
| AWS-05 | Databases | `AWS/Databases/` | RDS, Aurora, DynamoDB, ElastiCache, choosing between them |
| AWS-06 | Containers on AWS | `AWS/Containers/` | EKS, ECS, Fargate, ECR |
| AWS-07 | Serverless and messaging | `AWS/Serverless/` | Lambda, API Gateway, SQS, SNS, EventBridge |
| AWS-08 | High availability and disaster recovery | `AWS/Reliability/` | Regions and AZs, RTO/RPO, backup, pilot light to active-active |
| AWS-09 | Cost optimization | `AWS/Cost/` | Pricing models, Savings Plans, rightsizing, data transfer costs |
| AWS-10 | Cloud security | `AWS/Security/` | KMS, Secrets Manager, CloudTrail, GuardDuty, landing zones |

### 7. Infrastructure as code (`DevOps/Infrastructure as Code/`)

| ID | Topic | Covers |
|---|---|---|
| IAC-01 | Terraform fundamentals | Providers, resources, plan and apply, dependency graph |
| IAC-02 | Terraform state | Backends, locking, drift, import, moving resources |
| IAC-03 | Modules and environments | Module design, versioning, workspaces vs directories |
| IAC-04 | Testing and policy as code | terraform test, Terratest, OPA, Sentinel, Checkov |
| IAC-05 | Configuration management | Ansible, immutable vs mutable infrastructure |

### 8. CI/CD and GitOps (`DevOps/CI-CD/`, `DevOps/GitOps/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| CD-01 | CI pipeline design | `DevOps/CI-CD/` | Stages, caching, parallelism, flaky tests, monorepo builds |
| CD-02 | Artifacts and versioning | `DevOps/CI-CD/` | Semantic versioning, immutable artifacts, registries, promotion |
| CD-03 | Deployment strategies | `DevOps/CI-CD/` | Rolling, blue-green, canary, feature flags, rollback |
| CD-04 | Progressive delivery | `DevOps/CI-CD/` | Automated canary analysis, Argo Rollouts, Flagger |
| CD-05 | GitOps | `DevOps/GitOps/` | Pull vs push, Argo CD, Flux, drift, secret handling |
| CD-06 | Software supply chain security | `Security/Supply-Chain/` | SBOM, signing, SLSA, provenance, dependency risk |

### 9. Observability and reliability (`Observability/`, `SRE/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| OBS-01 | Metrics | `Observability/Metrics/` | Counters, gauges, histograms, Prometheus, cardinality, PromQL |
| OBS-02 | Logging | `Observability/Logging/` | Structured logs, pipelines, retention, cost |
| OBS-03 | Distributed tracing | `Observability/Tracing/` | Spans, context propagation, OpenTelemetry, sampling |
| OBS-04 | Alerting | `Observability/Alerting/` | Symptom vs cause alerts, burn-rate alerts, reducing noise |
| OBS-05 | SLIs, SLOs and error budgets | `Observability/` | Choosing SLIs, setting SLOs, error budget policy |
| SRE-01 | Incident response | `SRE/` | Roles, severity, communication, mitigation before root cause |
| SRE-02 | Postmortems | `SRE/` | Blameless format, contributing factors, follow-up actions |
| SRE-03 | Capacity planning and load testing | `SRE/` | Forecasting, headroom, load and soak tests |
| SRE-04 | Reliability patterns | `SRE/` | Timeouts, retries, circuit breakers, bulkheads, load shedding, graceful degradation |
| SRE-05 | Chaos engineering | `SRE/` | Hypotheses, blast radius, game days |
| SRE-06 | Toil and on-call | `SRE/` | Measuring toil, automation, healthy on-call |

### 10. Databases and distributed systems (`Databases/`, `Software Engineering/Distributed Systems/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| DB-01 | Storage engines and indexing | `Databases/` | B-trees, LSM trees, indexes, query plans |
| DB-02 | Transactions and isolation | `Databases/` | ACID, isolation levels, anomalies, MVCC, locking |
| DB-03 | Replication | `Databases/` | Leader-follower, multi-leader, leaderless, replication lag |
| DB-04 | Partitioning and sharding | `Databases/` | Key and range partitioning, hot spots, rebalancing |
| DB-05 | SQL vs NoSQL | `Databases/` | Data models and choosing a database |
| DS-01 | Distributed systems fundamentals | `Software Engineering/Distributed Systems/` | Failure modes, clocks, ordering, idempotency |
| DS-02 | Consistency models and CAP | `Software Engineering/Distributed Systems/` | Linearizability, eventual consistency, CAP and PACELC |
| DS-03 | Consensus | `Software Engineering/Distributed Systems/` | Raft, leader election, quorums, etcd |
| DS-04 | Caching | `Software Engineering/Distributed Systems/` | Patterns, invalidation, stampedes, consistency |
| DS-05 | Queues and streams | `Software Engineering/Distributed Systems/` | Delivery semantics, Kafka, ordering, backpressure, exactly-once |
| DS-06 | Distributed transactions | `Software Engineering/Distributed Systems/` | Dual writes, two-phase commit, sagas, outbox, idempotency |

### 11. Security (`Security/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| SEC-01 | Cryptography basics | `Security/Cryptography/` | Hashing, symmetric and asymmetric encryption, signatures, key management |
| SEC-02 | Authentication and authorization | `Security/Identity/` | Sessions, tokens, OAuth 2.0, OIDC, JWT, SSO, RBAC vs ABAC |
| SEC-03 | Secrets management | `Security/Secrets/` | Vault, rotation, short-lived credentials, workload identity |
| SEC-04 | Network security | `Security/Network/` | Zero trust, segmentation, firewalls, WAF, mTLS |
| SEC-05 | Threat modeling | `Security/Threat-Modeling/` | STRIDE, attack trees, trust boundaries |
| SEC-06 | Application security | `Security/AppSec/` | OWASP Top 10, SSRF, injection, dependency vulnerabilities |
| SEC-07 | Security incident response | `Security/Incident-Response/` | Detection, containment, forensics basics |

### 12. AI platform engineering (`AI/`)

| ID | Topic | Folder | Covers |
|---|---|---|---|
| AI-01 | How LLMs work | `AI/LLM Fundamentals/` | Tokens, transformers and attention at a high level, context windows, sampling |
| AI-02 | Embeddings and vector search | `AI/RAG/` | Embeddings, similarity, ANN indexes, vector databases |
| AI-03 | Retrieval-augmented generation | `AI/RAG/` | Chunking, retrieval, reranking, evaluation, failure modes |
| AI-04 | Agents and tool use | `AI/Agents/` | Tool calling, planning loops, MCP, guardrails |
| AI-05 | Evaluating LLM systems | `AI/Evaluation/` | Offline and online evals, LLM-as-judge, regression testing |
| AI-06 | Model serving and inference | `AI/LLM Infrastructure/` | Batching, KV cache, quantization, vLLM, latency vs throughput |
| AI-07 | GPU infrastructure | `AI/LLM Infrastructure/` | GPUs on Kubernetes, scheduling, utilization, cost |
| AI-08 | LLM gateways | `AI/LLM Infrastructure/` | Routing, rate limiting, caching, fallbacks, cost tracking |
| AI-09 | LLM observability, safety and cost | `AI/LLM Infrastructure/` | Tracing prompts, prompt injection, PII, guardrails, token budgets |
| AI-10 | Fine-tuning and training basics | `AI/LLM Fundamentals/` | When to fine-tune vs RAG, LoRA, data pipelines |

### 13. Final preparation (`Career/Interview-Preparation/`)

| ID | Topic | Covers |
|---|---|---|
| FIN-01 | MAANG interview loops | Round types by company, what each assesses, levelling |
| FIN-02 | Troubleshooting interview playbook | Structured approach for live debugging rounds, with practice scenarios |
| FIN-03 | Revision guide | One-page summaries linking every completed note, weak areas first |

## Coding track (`Software Engineering/Algorithms/`)

Each coding article covers: when to recognise the pattern, the idea in plain words with a diagram where useful, a reusable template in Python (and Go where helpful), three to five worked problems from easy to hard with complexity analysis and edge cases, common mistakes, and a practice list of named problems with difficulty.

| ID | Topic |
|---|---|
| CODE-01 | Complexity analysis and problem-solving approach in interviews |
| CODE-02 | Arrays, strings and hashing |
| CODE-03 | Two pointers |
| CODE-04 | Sliding window |
| CODE-05 | Prefix sums |
| CODE-06 | Stacks, queues and monotonic stacks |
| CODE-07 | Linked lists |
| CODE-08 | Binary search, including on the answer space |
| CODE-09 | Trees and binary search trees |
| CODE-10 | Heaps and priority queues |
| CODE-11 | Tries |
| CODE-12 | Graphs: BFS and DFS |
| CODE-13 | Topological sort |
| CODE-14 | Union-find |
| CODE-15 | Shortest paths |
| CODE-16 | Intervals |
| CODE-17 | Greedy algorithms |
| CODE-18 | Backtracking |
| CODE-19 | Dynamic programming: one-dimensional |
| CODE-20 | Dynamic programming: two-dimensional and knapsack |
| CODE-21 | Bit manipulation |
| CODE-22 | Concurrency problems: locks, producer-consumer, thread-safe structures |
| CODE-23 | Operations coding: log parsing and aggregation |
| CODE-24 | Operations coding: rate limiter and retry with backoff |
| CODE-25 | Operations coding: LRU cache and API client design |

## System design track (`Software Engineering/System Design/`)

Fundamentals (`SD-01` to `SD-04`) cover the concept in depth. Each design (`SD-05` onwards) follows: clarify requirements and non-functional goals, capacity estimates, API, data model, high-level design with a Mermaid diagram, deep dives on the hardest parts, bottlenecks and failure handling, trade-offs and alternatives, how to present it in 45 minutes, and likely follow-up questions.

| ID | Topic |
|---|---|
| SD-01 | How to approach a system design interview |
| SD-02 | Back-of-the-envelope estimation |
| SD-03 | Scalability building blocks: load balancers, caches, queues, sharding, replication |
| SD-04 | API design: REST, gRPC, pagination, versioning, idempotency |
| SD-05 | URL shortener |
| SD-06 | Rate limiter |
| SD-07 | Notification system |
| SD-08 | Chat system |
| SD-09 | News feed |
| SD-10 | Distributed cache |
| SD-11 | Metrics and monitoring system |
| SD-12 | Logging pipeline |
| SD-13 | Distributed job scheduler |
| SD-14 | CI system |
| SD-15 | Deployment platform |
| SD-16 | Multi-region active-active architecture |
| SD-17 | Object storage system |
| SD-18 | LLM serving platform |
| SD-19 | Unique ID generator |
| SD-20 | Key-value store |
| SD-21 | Message queue |
| SD-22 | Search autocomplete |
| SD-23 | Web crawler |
| SD-24 | File storage and sync |
| SD-25 | Video streaming |
| SD-26 | Payment system and ledger |
| SD-27 | Proximity service |
| SD-28 | Ticket booking |
| SD-29 | Top-K and ad click aggregation |

The suggested reading order is in `Software Engineering/System Design/00-Start-Here-Study-Order.md`. Update it when a design is added.

## Behavioral track (`Career/Behavioral/`)

Each behavioral article covers: what the interviewer is assessing, how it maps to Amazon Leadership Principles and common MAANG themes, the STAR structure with a fill-in template, a fictional example clearly labelled as fictional, what a weak versus strong answer sounds like, likely follow-ups, and prompts that help the learner pick a story from their own experience. Never invent the learner's own stories.

| ID | Topic |
|---|---|
| BEH-01 | STAR method and building a story bank |
| BEH-02 | Ownership and delivering results |
| BEH-03 | Dealing with ambiguity |
| BEH-04 | Conflict and disagreement |
| BEH-05 | Failure and learning |
| BEH-06 | Leading without authority and influence |
| BEH-07 | Customer obsession and impact |
| BEH-08 | Handling incidents under pressure |
| BEH-09 | Mentoring and raising the bar |
| BEH-10 | Why this company, and career narrative |
