---
title: "Containers on AWS: EKS, ECS, Fargate and ECR"
date: 2026-12-29
tags: aws, containers, eks, ecs, ecr, interview
---

Your team has a container image and needs to run it on AWS. Kubernetes? Something simpler? Servers you manage, or none? And when production runs `myapp:latest`, can you say which build that is?

The short answer: **ECR** stores images, **ECS** or **EKS** decides what runs where, and the containers run on **EC2** instances you control or on **Fargate**, which hides the machines. Deploy by image **digest** or an immutable tag.

## Why it matters

"ECS or EKS, and why?" is a common design question. A good answer weighs operational effort against the features you need.

This builds on [images and layers](../../DevOps/Containers/Container-Images-and-Layers.md), [Kubernetes architecture](../../Kubernetes/Fundamentals/Kubernetes-Architecture-and-Control-Loops.md) and [compute](../Compute/EC2-Auto-Scaling-Spot-and-Graviton.md).

## The pieces involved

```mermaid
flowchart LR
    CI["CI build"] --> R["ECR"]
    R --> O["Orchestrator: ECS or EKS"]
    O --> E["Capacity: EC2 instances"]
    O --> F["Capacity: Fargate"]
    LB["Load balancer"] --> E
    LB --> F
```

| | ECS | EKS |
|---|---|---|
| What it is | AWS's own orchestrator | Managed Kubernetes |
| Unit | Task, defined by a task definition | Pod |
| Long running | Service | Deployment |
| Strength | Simple, close AWS integration | Portable, large ecosystem |
| You carry | Little | Upgrades, add-ons, more concepts |

### Where the containers run

| | EC2 | Fargate |
|---|---|---|
| Machines | You size, patch and scale them, with help from managed options | None to manage |
| Isolation | Containers share a kernel | Each task or pod is isolated |
| Cost | Better when well packed | Pay per task size |
| Limits | Full control, GPUs, daemons | Fewer options, no DaemonSets on EKS |

AWS also has options in between, such as EKS Auto Mode and ECS managed instances, which run the machines for you. Check what each currently supports.

## Identity

- **ECS task role:** what your code may do.
- **ECS execution role:** what the platform needs, such as pulling the image and writing logs.
- **EKS:** give each service account its own role with **Pod Identity** or IRSA.

Do not let applications inherit the node's role.

## Networking

In ECS `awsvpc` mode and with the usual EKS network plugin, each task or pod gets a VPC address. Large clusters can **run out of addresses**, so plan subnet sizes, or use prefix delegation on EKS.

## ECR

- A **tag** is a movable label. A **digest** identifies the exact content.
- Turn on **tag immutability** so a tag cannot be overwritten.
- **Lifecycle rules** delete old images, but take care not to delete what is running.
- **Scanning** reports known vulnerabilities.
- **Pull through cache** and cross-region **replication** reduce outside dependencies.

## Deployments

ECS services do rolling replacement, can roll back automatically when tasks fail, and support blue-green. On EKS you use Deployments, plus tools for canaries.

## Hands-on lab

Goal: watch a tag move while a digest stays fixed.

You need Docker. A local registry stands in for ECR, where the same image rules apply.

```bash
docker run -d --name lab-registry -p 127.0.0.1:5055:5000 registry:2 >/dev/null
sleep 3
repo=localhost:5055/shop

build() { printf 'FROM busybox:1.36\nCMD ["echo","%s"]\n' "$1" | docker build -q -t "$repo:latest" - >/dev/null; }

build "release one"
docker push -q "$repo:latest" >/dev/null
first=$(docker inspect --format '{{index .RepoDigests 0}}' "$repo:latest")

build "release two"
docker push -q "$repo:latest" >/dev/null

docker rmi "$repo:latest" "$first" >/dev/null 2>&1
echo "by tag:    $(docker run --rm --pull=always -q "$repo:latest")"
echo "by digest: $(docker run --rm --pull=always -q "$first")"
echo "$first" | cut -c1-60
```

Expected: the tag `latest` now prints `release two`, while the digest recorded earlier still prints `release one`.

A server that restarted between the two pushes would have silently started different code. That is why deployments should name a digest or a tag that cannot change.

### Break it

- Push with a tag made from a Git commit ID and compare how clear the history is.
- Restart the registry with `-e REGISTRY_STORAGE_DELETE_ENABLED=true`, delete the first manifest through its API and try to run the digest.
- Run `docker manifest inspect busybox:1.36` and find the `arm64` and `amd64` entries.

### Clean up

```bash
docker rm -f -v lab-registry
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | grep '^localhost:5055/shop' | awk '{print $2}' | xargs docker rmi -f 2>/dev/null
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Image cannot be pulled | Execution or node role, no route to ECR | Task or pod events, endpoints |
| ECS tasks keep stopping | Crash or failed health check | Stopped reason, logs |
| Task stuck in provisioning | No capacity or addresses | Service events, subnet free addresses |
| `exec format error` | Wrong processor architecture | Image platforms |
| Pod denied an AWS call | Missing or wrong pod role | Caller identity inside the pod |

## Production notes

- Deploy immutable references and keep the previous one for rollback.
- Run tasks in private subnets and use endpoints for ECR and logs.
- Set CPU and memory from measurements.
- Spread across zones.
- Store secrets in Secrets Manager or Parameter Store, not in task definitions.

## Interview questions

### Basic

1. Tag or digest?
2. What is Fargate?

### Intermediate

3. Task role or execution role?
4. Why might pods stay pending although nodes have CPU?

### Senior and staff

5. ECS or EKS for a company with 30 services?
6. How do you secure the path from commit to running container?

### Scenario

7. A new release fails on Graviton nodes only. Why?

## Answer outlines

### 1. Tag

A movable name against a fixed content hash.

### 2. Fargate

Running containers without managing servers.

### 3. Roles

One for the application, one for the platform to start it.

### 4. Pending

Addresses or pod limits per node, affinity, taints or volumes.

### 5. Choice

Ask about team skills, portability needs and ecosystem tools. ECS suits small teams wanting little operation; EKS suits those needing Kubernetes and able to run it.

### 6. Supply path

Reviewed source, isolated builds, scanning, signing, immutable tags, admission checks and least privilege at run time.

### 7. Graviton

The image lacks an `arm64` build, or a native dependency does.

## Quick recall

- ECR stores, ECS or EKS schedules.
- EC2 or Fargate runs.
- Deploy by digest.
- One role per workload.
- Watch IP addresses.

Review these after 1, 3, 7, 21 and 60 days:

1. Why is `latest` risky?
2. The two ECS roles?
3. Two limits of Fargate?
4. What causes address exhaustion?
5. When would you choose EKS?

## Wrapping up and further reading

Choose the least machinery that meets the need, and always be able to say exactly what is running.

Further reading:

- [AWS: what is Amazon ECS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/Welcome.html)
- [AWS: what is Amazon EKS](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html)
- [AWS: Fargate for ECS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/AWS_Fargate.html)
- [AWS: ECR image tag mutability](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html)
