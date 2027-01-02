# Setup questions

Questions about the learner's real environment and work. The interviewer is checking whether they did the work, so numbers and reasons matter more than definitions. Ask one, in natural words, and use the follow-up only as a separate message.

**Source:** `R1` and `R2` are adapted from interviews that candidates reported ([SRE, 5+ years](https://github.com/iam-veeramalla/devops-interview-preparation-guide/blob/main/devops_with_sre/5%2Byrs_DevopswithSRE.md), [DevOps](https://github.com/iam-veeramalla/devops-interview-preparation-guide/blob/main/devops_without_cloud/questions.txt)). `C` is a common type of question written for this bank, with no claim that a named company asked it. When the learner wants fresh ones, search the web, keep only questions with a source that opens, and add them here with the link.

This file is public. Never write answers or company facts in it.

## Role and ownership

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-ROLE-01 | C | Walk me through your current role and the systems you own. | Team, users, scope, one result | Which part would break if you left for a month? | [Career story](https://sidddy-dev.github.io/bit-by-bit/#career-behavioral-why-this-company-and-your-career-story) |
| W-ROLE-02 | C | What does a normal day look like for you? | Split of project, support and on-call work | How much of it is repetitive, and what did you do about it? | [Toil](https://sidddy-dev.github.io/bit-by-bit/#sre-toil-and-healthy-on-call) |
| W-ROLE-03 | C | Draw the architecture of the main application you support. | Request path, data stores, dependencies, failure points | What is its weakest point? | [Design approach](https://sidddy-dev.github.io/bit-by-bit/#software-engineering-system-design-how-to-approach-a-system-design-interview), [Building blocks](https://sidddy-dev.github.io/bit-by-bit/#software-engineering-system-design-scalability-building-blocks) |
| W-ROLE-04 | C | What is the most useful thing you built in the last year? | Problem, own actions, before and after numbers | How did you measure it? | [Impact](https://sidddy-dev.github.io/bit-by-bit/#career-behavioral-customer-obsession-and-impact), [Ownership](https://sidddy-dev.github.io/bit-by-bit/#career-behavioral-ownership-and-delivering-results) |
| W-ROLE-05 | R2 | How did you choose a tool your team uses? What did you reject? | Needs, options, trade-offs, a downside | Would you choose it again? | [Influence](https://sidddy-dev.github.io/bit-by-bit/#career-behavioral-leading-without-authority) |

## CI/CD

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-CICD-01 | R2 | Explain how your CI/CD works, from a commit to production, step by step. | Trigger, build, tests, artifact, environments, approval, verification | Which step fails most often? | [Pipeline design](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-designing-fast-and-reliable-ci-pipelines), [Artifacts](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-artifacts-versioning-and-promotion) |
| W-CICD-02 | C | How long does your pipeline take, and where does the time go? | Total, slowest stage, queue time | What did you do to make it faster? | [Pipeline design](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-designing-fast-and-reliable-ci-pipelines) |
| W-CICD-03 | C | How often do you deploy, and how do you roll back? | Frequency, exact rollback step, time it takes, data changes | When did you last roll back, and why? | [Strategies and rollback](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-deployment-strategies-and-rollback) |
| W-CICD-04 | R2 | A stage in your pipeline fails. What happens, and who acts? | Notification, owner, retry policy, flaky tests | How do you tell a flaky test from a real failure? | [Pipeline design](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-designing-fast-and-reliable-ci-pipelines) |
| W-CICD-05 | R1 | When should a pipeline continue although one stage failed? | Blocking against advisory checks, reporting | Which of your checks do not block, and why? | [Pipeline design](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-designing-fast-and-reliable-ci-pipelines) |
| W-CICD-06 | R2 | Where do you store build artifacts, and how are they versioned? | Registry, tag scheme, immutability, retention | How do you know which commit is running now? | [Artifacts](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-artifacts-versioning-and-promotion) |
| W-CICD-07 | C | How does your pipeline get access to the cloud? | Role or keys, lifetime, scope | What could a malicious pull request reach? | [Jenkins off static keys](https://sidddy-dev.github.io/bit-by-bit/#aws-iam-jenkins-aws-short-lived-credentials), [IAM](https://sidddy-dev.github.io/bit-by-bit/#aws-01-aws-iam-allow-or-deny) |
| W-CICD-08 | C | Where do your build agents run, and how do they scale? | Machines or pods, sizes, peak, isolation | What happens at the busiest hour? | [CI system design](https://sidddy-dev.github.io/bit-by-bit/#software-engineering-system-design-design-a-ci-system) |
| W-CICD-09 | C | Do you use GitOps? Why or why not? | Push or pull, drift, who can change production | How do you make an emergency change? | [GitOps](https://sidddy-dev.github.io/bit-by-bit/#devops-gitops-gitops-with-argo-cd-and-flux) |

## Kubernetes

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-K8S-01 | C | How many clusters do you run, and why that many? | Count, split by environment, region or team, reasons | What would make you merge or split them? | [Upgrades and tenancy](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-operations-cluster-upgrades-node-draining-and-multi-tenancy) |
| W-K8S-02 | C | How many nodes are in your production cluster, and what size are they? | Range, instance types, zones, why that size | Why not fewer, larger nodes? | [Scheduling](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-scheduling-scheduling-requests-affinity-taints-and-priority), [EC2 types](https://sidddy-dev.github.io/bit-by-bit/#aws-compute-ec2-auto-scaling-spot-and-graviton) |
| W-K8S-03 | C | How many pods and services run there? What limits pods per node? | Counts that fit the node numbers, address and resource limits | Are you near any limit? | [Scheduling](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-scheduling-scheduling-requests-affinity-taints-and-priority), [VPC networking](https://sidddy-dev.github.io/bit-by-bit/#aws-networking-vpc-networking-subnets-routing-and-security) |
| W-K8S-04 | C | Which Kubernetes version are you on, and how do you upgrade? | Version, order, add-ons, testing, last problem | Who does it, and how long does it take? | [Upgrades](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-operations-cluster-upgrades-node-draining-and-multi-tenancy) |
| W-K8S-05 | C | How do your workloads scale? | Metric, minimum and maximum, node scaling | Show me a time it did not scale correctly. | [Autoscaling](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-scaling-autoscaling-pods-nodes-and-events), [HPA and throttling](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-scaling-why-hpa-miss-cfs-throttling) |
| W-K8S-06 | C | How do you set CPU and memory requests and limits? | Measured usage, method, review, exceptions | What happens when each limit is reached? | [Scheduling](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-scheduling-scheduling-requests-affinity-taints-and-priority), [Memory pressure](https://sidddy-dev.github.io/bit-by-bit/#linux-linux-memory-under-pressure) |
| W-K8S-07 | C | How do engineers get access to your clusters? | Identity, mapping, roles, audit, expiry | What can a developer do in production? | [kubectl and EKS login](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-security-authentication-how-kubectl-talks-to-eks-cluster), [RBAC](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-security-authentication-rbac-pod-security-and-admission) |
| W-K8S-08 | C | How does traffic from a user reach a pod in your setup? | DNS, load balancer, ingress, service, TLS end | Where would you look first for a 502? | [Ingress and Gateway](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-networking-ingress-ingress-gateway-api-and-tls-at-the-edge), [Services](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-networking-services-dns-kube-proxy-and-network-policy) |
| W-K8S-09 | C | How do applications get their secrets? | Store, delivery, rotation, who can read | When did you last rotate one? | [Config and secrets](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-security-configmaps-secrets-and-encryption-at-rest), [Secrets management](https://sidddy-dev.github.io/bit-by-bit/#security-secrets-secrets-management-and-short-lived-credentials) |
| W-K8S-10 | R2 | A pod is failing in production. Show me how you check it. | Order of commands and reasons | The logs are empty. Now what? | [Kubernetes troubleshooting](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-troubleshooting-troubleshooting-playbook) |
| W-K8S-11 | C | Do you run anything stateful in Kubernetes? | What, storage class, backup, or why not | How would you restore it? | [Storage](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-volumes-persistent-volumes-storage-classes-and-csi) |

## Cloud and infrastructure as code

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-CLOUD-01 | C | Describe your AWS account and network layout. | Accounts, VPCs, subnets, zones, how they connect | How does a private service reach the internet? | [VPC networking](https://sidddy-dev.github.io/bit-by-bit/#aws-networking-vpc-networking-subnets-routing-and-security) |
| W-CLOUD-02 | C | Which AWS services do you use most, and for what? | Few services in depth, with reasons | What limit or surprise did you hit? | [Compute](https://sidddy-dev.github.io/bit-by-bit/#aws-compute-ec2-auto-scaling-spot-and-graviton), [Storage](https://sidddy-dev.github.io/bit-by-bit/#aws-storage-s3-ebs-efs-and-lifecycle), [Databases](https://sidddy-dev.github.io/bit-by-bit/#aws-databases-rds-aurora-dynamodb-and-elasticache) |
| W-CLOUD-03 | R2 | Your users are in India and the US. Where do you keep the data? | Latency, residency, home region, conflicts | What happens when one region fails? | [Multi-region](https://sidddy-dev.github.io/bit-by-bit/#software-engineering-system-design-design-multi-region-active-active), [Replication](https://sidddy-dev.github.io/bit-by-bit/#databases-replication) |
| W-CLOUD-04 | C | What does your infrastructure cost, and what have you done to reduce it? | Rough scale or share, biggest item, own saving | What did the saving put at risk? | [Cost](https://sidddy-dev.github.io/bit-by-bit/#aws-cost-aws-cost-optimization) |
| W-CLOUD-05 | C | What happens to your service if an availability zone fails? | Spread, spare capacity, data, tested or not | How do you know? | [HA and DR](https://sidddy-dev.github.io/bit-by-bit/#aws-reliability-high-availability-and-disaster-recovery) |
| W-IAC-01 | C | How is your infrastructure code organised, and where is the state? | Repositories, modules, state split, locking | Who can apply to production? | [Modules](https://sidddy-dev.github.io/bit-by-bit/#devops-infrastructure-as-code-terraform-modules-and-environments), [State](https://sidddy-dev.github.io/bit-by-bit/#devops-infrastructure-as-code-state-drift-import-and-refactoring) |
| W-IAC-02 | C | Someone changed production by hand. How do you find out and fix it? | Drift detection, decision, prevention | Has it happened to you? | [State and drift](https://sidddy-dev.github.io/bit-by-bit/#devops-infrastructure-as-code-state-drift-import-and-refactoring) |

## Monitoring and reliability

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-OBS-01 | R1 | How does your monitoring collect data from an application? | Endpoint or agent, discovery, interval, labels | How many series do you have, and what drives it? | [Metrics](https://sidddy-dev.github.io/bit-by-bit/#observability-metrics-metrics-prometheus-and-promql) |
| W-OBS-02 | R1 | You open the main dashboard of your service. What tells you it is healthy? | User-facing signals first, normal values | Which panel would you delete? | [Metrics](https://sidddy-dev.github.io/bit-by-bit/#observability-metrics-metrics-prometheus-and-promql), [SLOs](https://sidddy-dev.github.io/bit-by-bit/#observability-sli-slo-and-error-budgets) |
| W-OBS-03 | R1 | When do you use logs, and what was the last problem they solved? | Real case, query, volume, retention | Why were metrics not enough? | [Logging](https://sidddy-dev.github.io/bit-by-bit/#observability-logging-structured-logging-retention-and-cost), [Tracing](https://sidddy-dev.github.io/bit-by-bit/#observability-tracing-distributed-tracing-and-opentelemetry) |
| W-OBS-04 | R1 | Which SLOs do you have, and how did you choose them? | Indicator, target, window, budget policy, or an honest "none yet" | Can you promise 100%? | [SLOs](https://sidddy-dev.github.io/bit-by-bit/#observability-sli-slo-and-error-budgets) |
| W-OBS-05 | C | How many alerts do you get in a week, and how many need action? | Rough counts, noisy ones, a change made | Which alert would you remove? | [Alerting](https://sidddy-dev.github.io/bit-by-bit/#observability-alerting-alerting-that-people-trust) |
| W-SRE-01 | C | How does on-call work in your team? | Rotation size, escalation, load, handover | What was your worst night? | [On-call](https://sidddy-dev.github.io/bit-by-bit/#sre-toil-and-healthy-on-call), [Incident response](https://sidddy-dev.github.io/bit-by-bit/#sre-incident-response) |
| W-SRE-02 | C | How much traffic does your service handle, and when would it break? | Normal and peak rates, first bottleneck, evidence | How did you find that limit? | [Capacity](https://sidddy-dev.github.io/bit-by-bit/#sre-capacity-planning-and-load-testing) |
| W-SRE-03 | C | What do you do after an incident? | Review, actions with owners, follow-through | Name one action that was really finished. | [Postmortems](https://sidddy-dev.github.io/bit-by-bit/#sre-blameless-postmortems) |
| W-SRE-04 | C | Have you ever restored from a backup? | What, when, how long, data lost | How do you know today's backup works? | [HA and DR](https://sidddy-dev.github.io/bit-by-bit/#aws-reliability-high-availability-and-disaster-recovery) |

## Containers, scripting and security

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-CTR-01 | R1 | How are your container images built, and how big are they? | Base image, stages, size, scan, user | What did you remove to make one smaller? | [Good images](https://sidddy-dev.github.io/bit-by-bit/#devops-containers-building-good-container-images) |
| W-CTR-02 | C | How do you deal with vulnerabilities in images? | Scanner, priorities, deadline, exceptions | What do you do when there is no fix? | [Container security](https://sidddy-dev.github.io/bit-by-bit/#devops-containers-container-security), [Supply chain](https://sidddy-dev.github.io/bit-by-bit/#security-supply-chain-sbom-signing-slsa-and-provenance) |
| W-CODE-01 | C | Which script or tool of yours do others use? | Problem, language, tests, users | How does it fail? | [Python for operations](https://sidddy-dev.github.io/bit-by-bit/#programming-python-python-for-operations), [Safe Bash](https://sidddy-dev.github.io/bit-by-bit/#programming-bash-safe-bash-scripting) |
| W-CODE-02 | C | How do you test infrastructure changes before production? | Environments, checks, limits of the tests | What got through anyway? | [Testing](https://sidddy-dev.github.io/bit-by-bit/#programming-testing-testing-infrastructure-code), [Policy as code](https://sidddy-dev.github.io/bit-by-bit/#devops-infrastructure-as-code-testing-terraform-and-policy-as-code) |
| W-GIT-01 | C | What is your branching and review process? | Branches, reviews, required checks, release | How do you ship an urgent fix? | [Git internals](https://sidddy-dev.github.io/bit-by-bit/#devops-git-git-internals-objects-refs-index-and-recovery), [Pipeline design](https://sidddy-dev.github.io/bit-by-bit/#devops-ci-cd-designing-fast-and-reliable-ci-pipelines) |
| W-SEC-01 | C | What would an attacker get from one compromised pod in your cluster? | Identity, network reach, secrets, detection | What have you done to limit it? | [Kubernetes security](https://sidddy-dev.github.io/bit-by-bit/#kubernetes-security-authentication-rbac-pod-security-and-admission), [Network security](https://sidddy-dev.github.io/bit-by-bit/#security-network-zero-trust-segmentation-waf-and-mtls) |
| W-LNX-01 | C | A server is slow. What are your first five commands? | Order and what each rules out | Load is high but CPU is idle. Why? | [Linux troubleshooting](https://sidddy-dev.github.io/bit-by-bit/#linux-linux-troubleshooting-playbook), [Performance](https://sidddy-dev.github.io/bit-by-bit/#linux-linux-performance-analysis-use-perf-and-flame-graphs) |

## AI platform

| ID | Source | Question | A real answer includes | Follow-up | Study |
|---|---|---|---|---|---|
| W-AI-01 | C | How do teams in your company get access to AI models? | Gateway or direct, identity, keys, approved models | What stops one team using everyone's quota? | [LLM gateways](https://sidddy-dev.github.io/bit-by-bit/#ai-llm-infrastructure-llm-gateway-routing-and-response-caching) |
| W-AI-02 | C | What does your AI usage cost, and who can see it? | Tokens or spend by team, budgets, alerts, or an honest "not tracked" | How would you cut it without hurting quality? | [Observability, safety and cost](https://sidddy-dev.github.io/bit-by-bit/#ai-llm-infrastructure-llm-observability-safety-and-cost) |
| W-AI-03 | C | Which AI tool or agent have you built or run, and what can it touch? | Task, tools, permissions, limits, failures | What happens if someone injects instructions? | [Agents and guardrails](https://sidddy-dev.github.io/bit-by-bit/#ai-agents-agents-tool-calling-and-guardrails) |
| W-AI-04 | C | How do you know an AI feature still works after a model or prompt change? | Test set, comparison, release rule, monitoring | Show me a case that broke. | [Evaluation](https://sidddy-dev.github.io/bit-by-bit/#ai-evaluation-evaluating-llm-systems) |

## Finding a forgotten number

The learner runs these, after checking which cluster or account they are pointed at. All are read only.

```bash
kubectl config current-context
kubectl get nodes -L node.kubernetes.io/instance-type,topology.kubernetes.io/zone
kubectl get pods -A --field-selector=status.phase=Running --no-headers | wc -l
kubectl get hpa -A
kubectl version
aws eks list-clusters --region REGION
```
