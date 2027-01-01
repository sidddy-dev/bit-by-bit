---
title: "Build your CKA practice cluster"
date: 2027-01-01
tags: cka, kubernetes, kind, lab, setup
---

The CKA is a typing exam. You are given real clusters and asked to change them, so reading alone will not get you through. Before anything else, you need a cluster you can break and throw away.

This lesson gives you two:

- **Lab A**, a three-node cluster made with `kind`, used in almost every lesson. It starts in about a minute.
- **Lab B**, empty "machines" on which you run `kubeadm` yourself. You only need it for the [cluster administration](../05_Cluster_Administration/02-Installing-a-Cluster-with-kubeadm.md) lessons, so it is built there.

Both run inside Docker on a laptop. Neither costs money.

## Keep your real clusters safe

If you use Kubernetes at work, your `~/.kube/config` already points at real clusters. The labs delete things, cordon nodes and break control planes. Keep the lab in its own kubeconfig file so that a stray command cannot reach production:

```sh
export KUBECONFIG=~/.kube/cka-lab
```

Run that in every terminal you use for the course. Then check before each session:

```sh
kubectl config current-context
```

You want to see `kind-cka` and nothing else. A **kubeconfig** is the file that tells `kubectl` which cluster to talk to and who you are; [a later lesson](../05_Cluster_Administration/05-Certificates-and-kubeconfig.md) takes it apart.

## What you need

- Docker, with at least 4 CPUs and 6 GB of memory given to it.
- `kubectl`, within one minor version of the cluster.
- `kind`, a tool that runs Kubernetes nodes as Docker containers.
- `helm`, for a few lessons.

On a Mac:

```sh
brew install kind kubectl helm
```

On Linux, follow the install pages for [kubectl](https://kubernetes.io/docs/tasks/tools/), [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installation) and [Helm](https://helm.sh/docs/intro/install/).

## Lab A: create the cluster

Save this as `kind-cka.yaml`:

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: cka
nodes:
- role: control-plane
  extraPortMappings:
  - containerPort: 30080
    hostPort: 30080
    listenAddress: "127.0.0.1"
- role: worker
- role: worker
```

You get one control plane node and two workers. The port mapping lets you reach port 30080 of the cluster from your laptop, which the Ingress and Gateway lessons use.

Create it. The course follows Kubernetes v1.37, so pin the image:

```sh
kind create cluster --config kind-cka.yaml --image kindest/node:v1.37.0 --wait 3m
kubectl get nodes
```

Illustrative output:

```text
NAME                STATUS   ROLES           AGE   VERSION
cka-control-plane   Ready    control-plane   60s   v1.37.0
cka-worker          Ready    <none>          45s   v1.37.0
cka-worker2         Ready    <none>          45s   v1.37.0
```

Each kind release lists the exact image digests it was tested with. If the plain tag gives trouble, copy the full `image@sha256:...` value from the [kind releases page](https://github.com/kubernetes-sigs/kind/releases).

### Getting onto a node

In the exam you use `ssh node-name` and `sudo -i`. In kind, a node is a container, so the equivalent is:

```sh
docker exec -it cka-control-plane bash
```

Inside, you will find the real thing: `systemctl status kubelet`, `/etc/kubernetes/manifests`, `crictl ps`. Whenever a lesson says "on the node", this is how you get there.

### Add the metrics server

`kubectl top` and autoscaling need the metrics server, which is not installed by default:

```sh
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.2/components.yaml
kubectl -n kube-system patch deployment metrics-server --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl -n kube-system rollout status deployment metrics-server
```

The patch is for labs only. It tells the metrics server not to check the kubelets' certificates, because kind nodes use self-signed ones.

After a minute, this should print numbers:

```sh
kubectl top nodes
```

## What this lab can and cannot do

| Topic | Lab A |
|---|---|
| Workloads, scheduling, storage, RBAC | Yes |
| Network policies | Yes, kind's default network plugin enforces them |
| Ingress and Gateway API | Yes, after installing a controller in those lessons |
| Dynamic volumes | Yes, a default StorageClass is included |
| Volume expansion | No, the included provisioner does not support it |
| `LoadBalancer` addresses | Stay `<pending>`, unless you add a load balancer |
| Breaking the control plane | Yes, and it is encouraged |
| `kubeadm init`, `join`, `upgrade` | Use Lab B |

## Reset, stop and delete

When a cluster is beyond repair, do not nurse it. Rebuilding takes a minute:

```sh
kind delete cluster --name cka
kind create cluster --config kind-cka.yaml --image kindest/node:v1.37.0 --wait 3m
```

To pause overnight, stop the containers with `docker stop cka-control-plane cka-worker cka-worker2`, and start them again with `docker start`.

## Other places to practise

- **killer.sh**: two simulator sessions come with an exam booking. Each stays open for 36 hours and is graded. Save them for the last two weeks.
- **Virtual machines**: three Ubuntu virtual machines made with Multipass, Lima or Vagrant are the closest match to the exam's nodes, if your computer has 8 GB of memory to spare.
- **Cloud virtual machines**: also fine for `kubeadm` practice, but they cost money until you delete them.

Managed services such as EKS, GKE and AKS are poor CKA practice, because they hide the control plane you need to repair.

## How code blocks work in this course

- Blocks marked `bash` are lab steps for Lab A. Run them in order. They were run while writing this course, against Kubernetes v1.37.
- Blocks marked `sh` are commands to adapt, to run on a node, or that keep the terminal busy.
- Blocks marked `text` are example output. Names, ages and addresses will differ on yours.

## Check yourself

1. Which command shows the cluster you are about to change?
2. How do you open a shell on a kind node?
3. Why does the lab's metrics server need an extra flag?

Answers: `kubectl config current-context`; `docker exec -it cka-control-plane bash`; the kubelets use self-signed certificates that it cannot verify.

Next: [kubectl speed and finding answers in the docs](02-kubectl-Speed-and-Using-the-Docs.md).

## Further reading

- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Install kubectl](https://kubernetes.io/docs/tasks/tools/)
- [metrics-server](https://github.com/kubernetes-sigs/metrics-server)
