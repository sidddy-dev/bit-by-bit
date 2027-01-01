---
title: "CKA course: start here"
date: 2027-01-01
tags: cka, kubernetes, course, certification
---

This is a complete course for the **Certified Kubernetes Administrator** exam. It starts with an empty laptop and ends with two timed mock exams that mark themselves. Every topic in the official curriculum has a lesson, and nearly every lesson has a lab.

You need basic Linux: moving around folders, editing a file, reading a log. You do not need to know Kubernetes. Each term is explained when it first appears.

## The exam in brief

| | |
|---|---|
| Format | 15 to 20 practical tasks on a real command line; no multiple choice |
| Time | 2 hours |
| To pass | 66% |
| Kubernetes version | v1.37 |
| Allowed | The official Kubernetes, Helm and Gateway API documentation, in a browser inside the exam |
| Included | One retake and two killer.sh simulator sessions |
| Valid | 2 years |

Checked on 1 January 2027 against the [official page](https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/). Kubernetes v1.38 came out in December 2026, and the exam normally follows a new version after four to eight weeks. Check the version when you book. Very little in this course changes between the two.

## The weights

| Domain | Share | Module |
|---|---|---|
| Troubleshooting | 30% | 6 |
| Cluster architecture, installation and configuration | 25% | 5 |
| Services and networking | 20% | 3 |
| Workloads and scheduling | 15% | 2 |
| Storage | 10% | 4 |

The course follows a learning order, not the order of the weights. You cannot repair what you have never built.

## Lessons

### Module 1: foundations

1. [Build your practice cluster](01_Foundations/01-Build-Your-Practice-Cluster.md)
2. [kubectl speed and using the docs](01_Foundations/02-kubectl-Speed-and-Using-the-Docs.md)
3. [How a cluster works](01_Foundations/03-How-a-Cluster-Works.md)
4. [Pods, labels and namespaces](01_Foundations/04-Pods-Labels-and-Namespaces.md)

### Module 2: workloads and scheduling

1. [Deployments, rollouts and rollbacks](02_Workloads_and_Scheduling/01-Deployments-Rollouts-and-Rollbacks.md)
2. [ConfigMaps and Secrets](02_Workloads_and_Scheduling/02-ConfigMaps-and-Secrets.md)
3. [Self-healing, probes and other controllers](02_Workloads_and_Scheduling/03-Self-Healing-Probes-and-Other-Controllers.md)
4. [Autoscaling workloads](02_Workloads_and_Scheduling/04-Autoscaling-Workloads.md)
5. [Resources, quotas and pod admission](02_Workloads_and_Scheduling/05-Resources-Quotas-and-Pod-Admission.md)
6. [Scheduling pods onto nodes](02_Workloads_and_Scheduling/06-Scheduling-Pods-onto-Nodes.md)

### Module 3: services and networking

1. [How pods connect](03_Services_and_Networking/01-How-Pods-Connect.md)
2. [Services and EndpointSlices](03_Services_and_Networking/02-Services-and-EndpointSlices.md)
3. [CoreDNS and service discovery](03_Services_and_Networking/03-CoreDNS-and-Service-Discovery.md)
4. [Ingress](03_Services_and_Networking/04-Ingress.md)
5. [The Gateway API](03_Services_and_Networking/05-Gateway-API.md)
6. [Network policies](03_Services_and_Networking/06-Network-Policies.md)

### Module 4: storage

1. [Volumes, PersistentVolumes and claims](04_Storage/01-Volumes-PersistentVolumes-and-Claims.md)
2. [StorageClasses and dynamic provisioning](04_Storage/02-StorageClasses-and-Dynamic-Provisioning.md)

### Module 5: cluster administration

1. [RBAC and ServiceAccounts](05_Cluster_Administration/01-RBAC-and-ServiceAccounts.md)
2. [Installing a cluster with kubeadm](05_Cluster_Administration/02-Installing-a-Cluster-with-kubeadm.md)
3. [Upgrading a cluster and maintaining nodes](05_Cluster_Administration/03-Upgrading-a-Cluster-and-Maintaining-Nodes.md)
4. [etcd backup and restore](05_Cluster_Administration/04-etcd-Backup-and-Restore.md)
5. [Certificates and kubeconfig](05_Cluster_Administration/05-Certificates-and-kubeconfig.md)
6. [Highly available control planes](05_Cluster_Administration/06-Highly-Available-Control-Planes.md)
7. [Helm and Kustomize](05_Cluster_Administration/07-Helm-and-Kustomize.md)
8. [CNI, CSI and CRI](05_Cluster_Administration/08-CNI-CSI-and-CRI.md)
9. [CRDs and operators](05_Cluster_Administration/09-CRDs-and-Operators.md)

### Module 6: troubleshooting

1. [A method, and broken applications](06_Troubleshooting/01-A-Method-and-Broken-Applications.md)
2. [Nodes and the kubelet](06_Troubleshooting/02-Nodes-and-the-kubelet.md)
3. [Control plane components](06_Troubleshooting/03-Control-Plane-Components.md)
4. [Services, DNS and networking](06_Troubleshooting/04-Services-DNS-and-Networking.md)
5. [Logs and resource usage](06_Troubleshooting/05-Logs-and-Resource-Usage.md)

### Module 7: exam practice

1. [Practice tasks by domain](07_Exam_Practice/01-Practice-Tasks-by-Domain.md)
2. [Mock exam 1](07_Exam_Practice/02-Mock-Exam-1.md) and [its solutions](07_Exam_Practice/03-Mock-Exam-1-Solutions.md)
3. [Mock exam 2](07_Exam_Practice/04-Mock-Exam-2.md) and [its solutions](07_Exam_Practice/05-Mock-Exam-2-Solutions.md)
4. [Cheat sheet](07_Exam_Practice/06-Cheat-Sheet.md)
5. [Exam day](07_Exam_Practice/07-Exam-Day.md)

## Where each official competency is taught

The left column is the [CNCF curriculum](https://github.com/cncf/curriculum) for v1.37.

| Competency | Lesson |
|---|---|
| Storage classes and dynamic provisioning | [4.2](04_Storage/02-StorageClasses-and-Dynamic-Provisioning.md) |
| Volume types, access modes and reclaim policies | [4.1](04_Storage/01-Volumes-PersistentVolumes-and-Claims.md) |
| Persistent volumes and claims | [4.1](04_Storage/01-Volumes-PersistentVolumes-and-Claims.md) |
| Troubleshoot clusters and nodes | [6.2](06_Troubleshooting/02-Nodes-and-the-kubelet.md) |
| Troubleshoot cluster components | [6.3](06_Troubleshooting/03-Control-Plane-Components.md) |
| Monitor cluster and application resource usage | [6.5](06_Troubleshooting/05-Logs-and-Resource-Usage.md) |
| Manage and evaluate container output streams | [6.5](06_Troubleshooting/05-Logs-and-Resource-Usage.md) |
| Troubleshoot services and networking | [6.4](06_Troubleshooting/04-Services-DNS-and-Networking.md) |
| Deployments, rolling updates and rollbacks | [2.1](02_Workloads_and_Scheduling/01-Deployments-Rollouts-and-Rollbacks.md) |
| ConfigMaps and Secrets | [2.2](02_Workloads_and_Scheduling/02-ConfigMaps-and-Secrets.md) |
| Workload autoscaling | [2.4](02_Workloads_and_Scheduling/04-Autoscaling-Workloads.md) |
| Robust, self-healing deployments | [2.3](02_Workloads_and_Scheduling/03-Self-Healing-Probes-and-Other-Controllers.md) |
| Pod admission and scheduling | [2.5](02_Workloads_and_Scheduling/05-Resources-Quotas-and-Pod-Admission.md), [2.6](02_Workloads_and_Scheduling/06-Scheduling-Pods-onto-Nodes.md) |
| Role based access control | [5.1](05_Cluster_Administration/01-RBAC-and-ServiceAccounts.md) |
| Prepare infrastructure for a cluster | [5.2](05_Cluster_Administration/02-Installing-a-Cluster-with-kubeadm.md) |
| Create and manage clusters with kubeadm | [5.2](05_Cluster_Administration/02-Installing-a-Cluster-with-kubeadm.md), [5.5](05_Cluster_Administration/05-Certificates-and-kubeconfig.md) |
| Manage the lifecycle of clusters | [5.3](05_Cluster_Administration/03-Upgrading-a-Cluster-and-Maintaining-Nodes.md), [5.4](05_Cluster_Administration/04-etcd-Backup-and-Restore.md) |
| Highly available control plane | [5.6](05_Cluster_Administration/06-Highly-Available-Control-Planes.md) |
| Helm and Kustomize | [5.7](05_Cluster_Administration/07-Helm-and-Kustomize.md) |
| Extension interfaces: CNI, CSI, CRI | [5.8](05_Cluster_Administration/08-CNI-CSI-and-CRI.md) |
| CRDs and operators | [5.9](05_Cluster_Administration/09-CRDs-and-Operators.md) |
| Connectivity between pods | [3.1](03_Services_and_Networking/01-How-Pods-Connect.md) |
| Network policies | [3.6](03_Services_and_Networking/06-Network-Policies.md) |
| Service types and endpoints | [3.2](03_Services_and_Networking/02-Services-and-EndpointSlices.md) |
| Gateway API | [3.5](03_Services_and_Networking/05-Gateway-API.md) |
| Ingress controllers and resources | [3.4](03_Services_and_Networking/04-Ingress.md) |
| CoreDNS | [3.3](03_Services_and_Networking/03-CoreDNS-and-Service-Discovery.md) |

## A plan for eight weeks

This assumes about one hour on working days and two or three at the weekend. If you already use Kubernetes daily, halve it.

| Week | Do | You are ready to move on when |
|---|---|---|
| 1 | Module 1 | You can create a pod, deployment and Service without opening your notes |
| 2 | Module 2 | You can explain why any pod is `Pending` |
| 3 | Module 3 | You can write a network policy with DNS from the docs in five minutes |
| 4 | Module 4 and lessons 5.1 to 5.3 | You have upgraded a cluster twice |
| 5 | Lessons 5.4 to 5.9 | You can restore etcd without reading the steps |
| 6 | Module 6 | You have repaired every lab fault without the answers |
| 7 | Practice tasks and mock exam 1 | You score 66 or more, in time |
| 8 | Mock exam 2, killer.sh and your weakest topics | You score 85 or more |

## How to study a lesson

1. Read it once without typing.
2. Do the lab. Type the commands at least the first time.
3. Do the "Break it" part. That is where troubleshooting is learned.
4. Answer the questions at the end aloud.
5. Two days later, repeat the lab with only the official docs open.

Keep a list of every mistake you make, with the command that would have shown it. By week seven that list will be worth more than this course.

## What is different from older material

Many popular notes and videos describe older versions. Watch for these:

| Older material says | Now |
|---|---|
| Install Ingress NGINX | It was retired in March 2026; the exam also covers the Gateway API |
| `etcdctl snapshot restore` | `etcdutl snapshot restore`; the old command is gone in etcd 3.7 |
| `kubectl get endpoints` | Deprecated since v1.33; use EndpointSlices |
| kube-proxy `ipvs` mode for large clusters | Deprecated; `nftables` is the newer choice |
| `apt.kubernetes.io` packages | `pkgs.k8s.io`, with one repository for each minor version |
| cgroup v1 nodes are fine | The kubelet refuses them by default since v1.35 |
| A sidecar is just a second container | Use an init container with `restartPolicy: Always` |
| `kubectl autoscale --cpu-percent=50` | `--cpu=50%` |
| Changing CPU or memory needs a new pod | It can be resized in place |

## About this course

The labs on the practice cluster were run on Kubernetes v1.37, and the installation lab on v1.36 and then upgraded to v1.37. Blocks marked `bash` were run as written. Blocks marked `sh` are to adapt, or to run on a node. The practice tasks are original, and none comes from the real exam.

Begin with [your practice cluster](01_Foundations/01-Build-Your-Practice-Cluster.md).
