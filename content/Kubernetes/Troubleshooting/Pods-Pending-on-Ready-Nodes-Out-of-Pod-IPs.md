---
title: "Pods stuck on Ready nodes: when a node runs out of pod IPs"
date: 2027-01-01
tags: kubernetes, aws, eks, networking, troubleshooting, interview
---

Many pods from unrelated teams are stuck in `Pending` on an AWS Kubernetes cluster. Most of them sit on a couple of nodes in a small pool that runs jobs and cron work. Both nodes report `Ready`, with no memory, disk or PID pressure. What do you do first, and what do you check?

The short answer: check whether the stuck pods already have a node. If they do, the scheduler has finished and something on the node is failing, so read one pod's events. Here they are likely to say that the network plugin could not give the pod an IP address. Stop more pods from landing on those nodes, save the evidence, find out why there are no free addresses, and only then restart or replace anything.

## Why it matters

"The node is Ready, so the node is fine" is a reasonable thought and a wrong one. `Ready` is a statement about the kubelet and a few resources. It says nothing about whether the next pod can get an address.

Interviewers like this question because several parts each behave correctly and the result is still broken. The scheduler places the pods, the node is healthy, and the autoscaler sees nothing to do.

Related notes: the [Kubernetes troubleshooting playbook](Troubleshooting-Playbook.md), [scheduling](../Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md), [autoscaling](../Scaling/Autoscaling-Pods-Nodes-and-Events.md), [EKS, ECS, Fargate and ECR](../../AWS/Containers/EKS-ECS-Fargate-and-ECR.md) and [IP addressing](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md).

## The pieces involved

```mermaid
flowchart TD
    J["Jobs and CronJobs"] --> S["Scheduler"]
    S -->|"binds pod to node"| K["kubelet"]
    K --> R["Container runtime"]
    R --> C["CNI plugin: aws-cni"]
    C -->|"give me an address"| I["ipamd: the node's pool of addresses"]
    I --> E["EC2 network interfaces and their private IPs"]
    K -.-> N["Node conditions: Ready, memory, disk, PID"]
    S -.->|"cannot place a pod"| A["Karpenter adds a node"]
```

| Part | What it does |
|---|---|
| CNI | Container Network Interface, the standard the runtime uses to ask a plugin to connect a pod |
| AWS VPC CNI | Amazon's plugin. Each pod gets a real address from your VPC, the private network in AWS |
| ipamd | A process in the `aws-node` DaemonSet on every node that keeps track of which addresses are free or assigned |
| ENI | Elastic network interface, a virtual network card on the instance, holding several private addresses |
| Pod sandbox | The pod's shared environment, including its network. It must exist before any container starts |
| Karpenter | An autoscaler that adds nodes for pods the scheduler cannot place |

The plugin has two halves. A small program, `aws-cni`, runs each time a pod starts or stops. It asks ipamd, which runs all the time, for an address. If ipamd says no, the sandbox fails and the kubelet tries again later.

## How it works

### Where a pod's address comes from

With the VPC CNI, an instance's type limits how many network interfaces it can have and how many addresses each holds. Without prefix delegation, the usual limit on pods is:

```text
interfaces x (addresses per interface - 1) + 2
```

An `m5.large` allows 3 interfaces with 10 addresses each, which gives 29 pods. The first address on each interface belongs to the interface itself. The extra 2 are for pods that use the node's own network.

Prefix delegation attaches blocks of 16 addresses (`/28` prefixes) to an interface in place of single addresses, which raises the limit.

ipamd does not wait for a pod before asking EC2 for addresses, because that takes time. It keeps spare ones ready, called the warm pool.

### Why the node still says Ready

- Node conditions cover the kubelet's readiness, memory, disk and process IDs. None of them counts free pod addresses.
- The scheduler counts pods against the node's allocatable `pods` number. It does not know how many addresses are actually free.
- The pod is already bound to a node, so it is not unschedulable. Karpenter acts only on pods the scheduler has marked unschedulable, so it adds nothing.
- The pod's phase is `Pending`, and `kubectl get pods` shows `ContainerCreating`, or `Init:0/1` if it has an init container.

There is a limit to the third point. Stuck pods still count towards the node's pod limit. Once that is reached, later pods cannot be placed there, and then the autoscaler does react.

### What the error means

The event on the pod looks like this:

```text
FailedCreatePodSandBox ... plugin type="aws-cni" name="aws-cni" failed (add): add cmd: failed to assign an IP address to container
```

It means the plugin asked ipamd and was refused. It does not say why. These are the reasons to separate:

| Reason | What you would see |
|---|---|
| Every address is in use by a real pod | Assigned equals total, and the pod count matches |
| Addresses are cooling down | A released address is held back for 30 seconds by default (`IP_COOLDOWN_PERIOD`). With many short pods on a nearly full node, this clears by itself |
| ipamd cannot get more from EC2 | The subnet has too few free addresses, the instance is at its interface limit, or EC2 calls fail or are throttled. `ipamd.log` shows the API error |
| Addresses held for pods that no longer exist | Assigned is clearly higher than the number of pods, and stays so |
| The pod uses a security group of its own | It needs a separate branch interface, which has its own limit |

A different message, `Error received from AddNetwork gRPC call`, means the plugin got no proper answer from ipamd at all. Check that the `aws-node` pod on that node is running.

### What to do first

```mermaid
flowchart TD
    A["Pods are Pending"] --> B{"Do they have a node?"}
    B -->|no| C["Scheduling problem: read FailedScheduling"]
    B -->|yes| D["Read the events of one pod"]
    D --> E{"IP assignment error?"}
    E -->|no| F["Follow the message: image, volume or runtime"]
    E -->|yes| G["Cordon the nodes"]
    G --> H["Save logs and address state"]
    H --> I{"Assigned addresses against real pods"}
    I -->|"match"| J["Capacity: fewer pods per node, or more addresses"]
    I -->|"far more assigned"| K["Stale entries: restart ipamd or replace the node"]
```

Step 1, find the pattern. This takes seconds and turns "the cluster is broken" into "two nodes are broken":

```sh
kubectl get pods -A --field-selector=status.phase=Pending -o wide
kubectl get pods -A --field-selector=status.phase=Pending \
  -o custom-columns=NODE:.spec.nodeName --no-headers | sort | uniq -c
```

Step 2, read one pod's events, and list the failures across the cluster:

```sh
kubectl describe pod POD -n NAMESPACE
kubectl get events -A --field-selector reason=FailedCreatePodSandBox --sort-by=.lastTimestamp
```

Step 3, cordon the affected nodes, so that new pods go elsewhere:

```sh
kubectl cordon NODE
```

Cordoning does not repair or remove the pods already there. Check that the rest of the pool, or Karpenter, has room for new work.

Step 4, get onto the node and save what you see. You can use SSH, AWS Systems Manager or a debug pod. A node debug pod uses the node's own network, so it needs no pod address and can start on a node that has none left:

```sh
kubectl debug node/NODE -it --profile=sysadmin --image=public.ecr.aws/amazonlinux/amazonlinux:2023
chroot /host
```

Then, on the node:

```sh
journalctl -u kubelet --since "1 hour ago" | grep -i "failed to assign an IP" | tail
curl -s http://127.0.0.1:61679/v1/enis
curl -s http://127.0.0.1:61678/metrics | grep -E "^awscni_(total_ip|assigned_ip|ip_max|eni_max|eni_allocated|no_available)"
grep -iE "error|InsufficientFreeAddresses|throttl" /var/log/aws-routed-eni/ipamd.log | tail -20
/opt/cni/bin/aws-cni-support.sh
```

Port 61679 is ipamd's introspection endpoint, which lists interfaces, addresses and who holds them. Port 61678 serves metrics. The support script, where it is installed, collects logs into one archive. Either endpoint can be turned off in the configuration.

Step 5, compare what ipamd believes with what is really there. Pods that use the host network take no pod address:

```sh
kubectl get pods -A --field-selector spec.nodeName=NODE \
  -o custom-columns=NS:.metadata.namespace,POD:.metadata.name,PHASE:.status.phase,IP:.status.podIP,HOSTNET:.spec.hostNetwork
crictl pods
```

Finished pods still show their old address in the API, but no longer hold it. `crictl pods`, on the node, shows the sandboxes that exist.

Step 6, check the subnet, which causes the same error for a different reason:

```sh
aws ec2 describe-subnets --subnet-ids SUBNET_ID --query 'Subnets[].AvailableIpAddressCount'
```

Prefix delegation needs whole free `/28` blocks, so a fragmented subnet can refuse a prefix while this number still looks healthy.

### How to fix it

| Cause | Fix |
|---|---|
| Stale entries | Delete the `aws-node` pod on that node, or replace the node |
| Too many pods for the addresses | Lower `maxPods`, use larger instances or more nodes, or turn on prefix delegation |
| Cooldown under heavy churn | Spread the work over more nodes and leave spare addresses |
| Subnet out of addresses | Add subnets for pods, and review the warm pool settings |
| API permission or throttling errors | Repair the plugin's IAM role, or reduce calls by tuning the warm pool |

On restarting: in the version of the plugin I read, v1.23.3, ipamd reloads its saved state from `/var/run/aws-node/ipam.json` when it starts, and drops entries whose pod has no network link left on the node. So a restart can free stale entries without removing running pods. Try it on one node, after saving the evidence, and count again.

Replacing the node is the blunt and reliable option. Drain it first. With Karpenter, deleting the node's `NodeClaim` drains and removes it, and pending work brings a new one:

```sh
kubectl delete nodeclaim NODECLAIM
```

Be careful with force deletion. `kubectl delete pod --force --grace-period=0` removes the record without waiting for the node to confirm that anything stopped. It can leave work running, and for a StatefulSet it can create two pods with one identity. Try a normal delete first, and never force delete before you have saved the evidence.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Trusting `Ready` and looking elsewhere | Read the events of a stuck pod | No node condition counts pod addresses |
| Blaming the scheduler for every `Pending` pod | Check whether the pod has a node | With a node, scheduling is over |
| Force deleting all stuck pods first | Cordon, save evidence, then delete | Deleting removes clues and can skip clean teardown |
| Waiting for the autoscaler | Cordon, so new pods become placeable elsewhere | Bound pods do not trigger a new node |
| Calling every assignment error a leak | Compare assigned addresses with real pods | Cooldown, limits and an empty subnet give the same message |
| Upgrading because a release note sounds similar | Read the change and its issue | The note may concern a feature you do not use |

An example of the last one: v1.23.3 of the plugin lists "handle pod-not-found error in DelNetwork". It sounds like a cure for addresses not being freed. The [linked issue](https://github.com/aws/amazon-vpc-cni-k8s/issues/3777) is about clusters with security groups for pods (`ENABLE_POD_ENI`), where a deleted pod's branch interface was held for a while. It is not a general repair for a node whose address pool stays full.

## Hands-on lab

Goal: make a healthy-looking node run out of pod addresses, find the cause and repair it.

You need Docker, `kind` and `kubectl`. The lab uses kind's simple network plugin, not the AWS one. Its address plugin, `host-local`, keeps one file per assigned address, which makes a leak easy to imitate. The mechanism is the same: the node is `Ready` and the pool is full. The lab was run on Kubernetes v1.37.

Use a separate kubeconfig, so that you cannot touch a real cluster:

```sh
export KUBECONFIG=/tmp/iplab.kubeconfig
```

Save as `iplab.yaml`:

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
- role: worker
```

```sh
kind create cluster --name iplab --config iplab.yaml --image kindest/node:v1.37.0 --wait 3m
kubectl wait --for=condition=Ready node --all --timeout=120s
```

### Step 1: a healthy pod

```bash
kubectl create deployment steady --image=busybox:1.36 -- sleep 86400
kubectl rollout status deployment steady --timeout=120s
docker exec iplab-worker sh -c 'ls /run/cni-ipam-state/kindnet; cat /run/cni-ipam-state/kindnet/10.*'
```

Each file is named after an address and holds the ID of the sandbox that owns it.

### Step 2: leak the rest of the pool

Create a file for every other address, owned by sandboxes that do not exist:

```bash
PREFIX=$(kubectl get node iplab-worker -o jsonpath='{.spec.podCIDR}' | sed 's#\.0/24##')
docker exec -e P="$PREFIX" iplab-worker sh -c 'cd /run/cni-ipam-state/kindnet; for i in $(seq 2 254); do [ -e $P.$i ] || printf "leaked-%s\r\neth0" $i > $P.$i; done; ls | grep -c "^10\."'
kubectl create deployment jobs --image=busybox:1.36 --replicas=5 -- sleep 86400
sleep 40
kubectl get pods -o wide
kubectl get node iplab-worker
```

The node is `Ready`. The five new pods have a node and are stuck in `ContainerCreating`.

### Step 3: investigate

```bash
kubectl get pods -A --field-selector=status.phase=Pending -o custom-columns=NODE:.spec.nodeName --no-headers | sort | uniq -c
kubectl get events --field-selector reason=FailedCreatePodSandBox -o custom-columns=MESSAGE:.message | tail -1
```

The event ends with `no IP addresses available in range set`. That is this plugin's version of the AWS message.

Now compare the leases with the sandboxes that exist:

```bash
cat > /tmp/orphans.sh <<'EOF'
crictl pods -q --no-trunc > /tmp/live
cd /run/cni-ipam-state/kindnet
for f in 10.*; do
  id=$(head -n1 "$f" | tr -d '\r')
  grep -qx "$id" /tmp/live || echo "$f"
done
EOF
docker cp /tmp/orphans.sh iplab-worker:/root/orphans.sh
docker exec iplab-worker sh -c 'ls /run/cni-ipam-state/kindnet | grep -c "^10\."; sh /root/orphans.sh | wc -l'
```

The first number is the leases, the second those with no pod behind them. Nearly all of them are orphans. That gap is the clue.

### Step 4: repair

Cordon, remove only the orphans, and let the kubelet retry:

```bash
kubectl cordon iplab-worker
docker exec iplab-worker sh -c 'sh /root/orphans.sh > /tmp/orphans; cd /run/cni-ipam-state/kindnet && xargs rm -f < /tmp/orphans'
kubectl rollout status deployment jobs --timeout=300s
kubectl uncordon iplab-worker
kubectl get pods -o wide
```

The kubelet waits longer after each failure, so the pods can take a minute or two to start. Removing state files by hand is for this lab only. On EKS, restart ipamd or replace the node.

### Break it: delete one lease too many

Fill the pool again, then remove the lease of a pod that is running, and start one more pod:

```bash
PREFIX=$(kubectl get node iplab-worker -o jsonpath='{.spec.podCIDR}' | sed 's#\.0/24##')
docker exec -e P="$PREFIX" iplab-worker sh -c 'cd /run/cni-ipam-state/kindnet; for i in $(seq 2 254); do [ -e $P.$i ] || printf "leaked-%s\r\neth0" $i > $P.$i; done'
IP=$(kubectl get pod -l app=steady -o jsonpath='{.items[0].status.podIP}')
docker exec iplab-worker rm /run/cni-ipam-state/kindnet/$IP
kubectl run intruder --image=busybox:1.36 --command -- sleep 86400
kubectl wait --for=condition=Ready pod/intruder --timeout=180s
kubectl get pods -o wide | grep -w "$IP"
```

Two pods now have the same address, and traffic to it can reach either. This is why a careless cleanup is worse than the leak.

### Clean up

```sh
kind delete cluster --name iplab
rm -f /tmp/orphans.sh /tmp/iplab.kubeconfig
```

## A practice scenario

This is a practice scenario, not a report of a particular event.

A platform team runs jobs and cron work from many teams on a small node pool. One night, pods from unrelated applications stop starting. Dashboards show both main nodes `Ready`, with plenty of CPU and memory. Nothing has been added by the autoscaler.

The first useful move is to group the pending pods by node. Almost all are on two nodes, which rules out a fault in any one application. The kubelet log on those nodes shows that the plugin cannot assign an address.

The clue that needs care comes later. After one node is cordoned and left alone, it recovers with no repair, and its pool is then nearly empty. A permanent leak would not normally clear by itself. Cooldown under heavy churn, slow refilling of the warm pool or delayed teardown could all explain it. So the log proves that there was no free address, and not why.

The fix in the moment is to cordon the nodes, save ipamd's state, and replace any node that stays stuck. The lesson is to write down what is proven and what is only likely, and to test the theory by reproducing it: run heavy job churn on two nodes in a test cluster, count assigned addresses against pods, then change one thing and run it again.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `Pending` with no node | Resources, taints or affinity | The `FailedScheduling` event |
| `ContainerCreating`, assignment error | No free address | ipamd's assigned and total, cooldown, the subnet |
| Error about the gRPC call | ipamd is down or restarting | The `aws-node` pod and `ipamd.log` |
| Only large or new nodes fail | `maxPods` higher than the addresses allow | The node's allocatable `pods` against the instance limit |
| Every node in one zone fails | That subnet is exhausted | `AvailableIpAddressCount` |
| Pods with their own security group fail | Branch interface limit or controller problem | Events on the pod and the `vpc.amazonaws.com/pod-eni` capacity |
| Assigned stays far above the pod count | Stale entries | Introspection output against `crictl pods` |

## At scale

Alert on the things that would have warned you before users did:

- Repeated `FailedCreatePodSandBox` events, per node.
- Pods waiting in `ContainerCreating` for more than a few minutes. kube-state-metrics exposes the waiting reason.
- `awscni_no_available_ip_addresses` rising, which counts refused assignments.
- `awscni_assigned_ip_addresses` close to `awscni_total_ip_addresses` or `awscni_ip_max`.
- Free addresses in each subnet.

Design choices and their costs:

- A tiny shared pool for all jobs is cheap and concentrates every fault. A higher minimum size costs idle capacity and spreads churn.
- Setting `maxPods` below the address limit leaves room for cooldown, at the price of lower density.
- A large warm pool starts pods quickly and uses up subnet addresses. A small one saves addresses and calls EC2 more often.
- Staggering CronJob schedules, so that hundreds do not start on the hour, reduces bursts for free.
- Node conditions will not tell you about this. A custom health check that marks or taints a node after repeated sandbox failures closes the gap, but a bad check can take out healthy nodes.

## Interview questions

Core:

1. What is the difference between a pod that is `Pending` with no node and one with a node?
2. How does a pod get an IP address with the AWS VPC CNI?
3. Why can a node be `Ready` and still unable to start pods?

Working level:

4. Many pods from unrelated teams are `Pending`, mostly on two `Ready` nodes in a jobs pool. What do you do first, and what do you check?
5. Follow up: why did the autoscaler not add a node?
6. Follow up: is it safe to force delete the stuck pods?
7. What causes "failed to assign an IP address to container", apart from a leak?

Senior:

8. One node recovered when you stopped sending it pods. What does that tell you about a leak theory?
9. How would you prove or disprove the leak?
10. What would you change so that this is noticed in minutes, and affects less when it happens?

## Answer outlines

1. No node means the scheduler could not place it, so read `FailedScheduling`. With a node, the problem is on the node: sandbox, volume or image.
2. ipamd keeps a pool of private addresses taken from the instance's network interfaces. The plugin asks it for one when the sandbox is created and returns it at teardown.
3. Conditions cover the kubelet, memory, disk and processes, not pod addresses, and the scheduler counts only the pod limit.
4. Group pending pods by node, read events, and on finding the assignment error, cordon. Save ipamd's state and logs, compare assigned addresses with sandboxes, check the subnet, then restart ipamd or replace the node. A short version: "The pods already had nodes, so I looked at the nodes rather than the scheduler. Events showed the CNI could not assign an address, which no node condition reports. I cordoned them, saved the address state, replaced what stayed stuck, and followed up on the cause."
5. The pods were bound, so none was unschedulable. Karpenter acts on unschedulable pods.
6. Not as a first move. It skips waiting for the node's confirmation and destroys evidence. Try a normal delete, and think about StatefulSets and jobs that are not safe to repeat.
7. A full pool of real pods, cooldown, subnet or interface limits, EC2 API errors, and branch interfaces for pods with security groups.
8. A lasting leak should not clear by itself. Consider cooldown, warm pool delay or slow teardown, and keep the leak as a theory until measured.
9. Count assigned addresses against sandboxes over time, reproduce heavy churn in a test cluster, change one thing and repeat. Read the code or issue for any claimed fix.
10. Alerts on sandbox failures and address use, headroom in `maxPods`, a larger or split jobs pool, staggered schedules and enough subnet space.

## Quick recall

- A pod with a node is past scheduling.
- `Ready` does not mean "has free addresses".
- The autoscaler ignores bound pods.
- Cordon, collect, then change.
- The error proves there was no address, not why.
- Compare assigned addresses with real pods.

Review after 1, 3, 7, 21 and 60 days:

1. What is your first command, and what are you looking for?
2. Name four causes of the assignment error.
3. How long is the default cooldown, and why does it exist?
4. Why can a node debug pod start on a node with no free pod addresses?
5. What is the risk of force deletion?

Answers: list pending pods with their nodes, to see whether they are concentrated; real pods filling the pool, cooldown, an exhausted subnet or interface limit, and stale entries; 30 seconds, to give proxies time to stop sending traffic to the old address; it uses the node's network; the object is removed without confirmation that the pod stopped.

## Wrapping up and further reading

Healthy-looking nodes can still refuse every new pod. Follow the pod to its node, read what the kubelet was told, and keep "there was no address" separate from "here is why".

Further reading:

- [AWS VPC CNI on GitHub](https://github.com/aws/amazon-vpc-cni-k8s), including the settings such as `IP_COOLDOWN_PERIOD`
- [AWS VPC CNI troubleshooting guide](https://github.com/aws/amazon-vpc-cni-k8s/blob/master/docs/troubleshooting.md)
- [EKS best practices for the VPC CNI](https://docs.aws.amazon.com/eks/latest/best-practices/vpc-cni.html)
- [Increase the addresses available to pods](https://docs.aws.amazon.com/eks/latest/userguide/cni-increase-ip-addresses.html)
- [Security groups for pods](https://docs.aws.amazon.com/eks/latest/userguide/security-groups-for-pods.html)
- [Karpenter concepts](https://karpenter.sh/docs/concepts/) and [disruption](https://karpenter.sh/docs/concepts/disruption/)
- [Force delete StatefulSet pods](https://kubernetes.io/docs/tasks/run-application/force-delete-stateful-set-pod/)
- [The host-local address plugin](https://www.cni.dev/plugins/current/ipam/host-local/)
