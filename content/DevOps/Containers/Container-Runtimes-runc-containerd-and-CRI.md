---
title: "Container runtimes: from docker run to a process"
date: 2026-12-29
tags: containers, runc, containerd, cri, kubernetes, interview
---

You type `docker run`, or Kubernetes schedules a pod, and a moment later a process is running in its own little world. Docker, containerd, runc, CRI, OCI: which of these actually starts it, and what happens if one of them dies?

The short answer is that there are layers. A high level runtime, usually containerd, manages images and container lifecycles. A low level runtime, usually runc, does the one job of creating the isolated process from a standard description, then exits. A small shim stays behind to look after it.

## Why it matters

Interviewers ask what happens between a command and a running process. In operations, knowing the layers tells you where to look when a pod is stuck in `ContainerCreating` or a node reports that the runtime is unavailable.

This builds on [namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md) and [images and layers](Container-Images-and-Layers.md).

## The pieces involved

```mermaid
flowchart TD
    CLI["docker CLI"] --> D["dockerd"]
    D --> CD["containerd"]
    K["kubelet"] -->|"CRI"| CD
    CD --> SH["containerd shim, one per container or pod"]
    SH --> RC["runc: creates, then exits"]
    RC --> P["your process"]
    SH -.-> P
```

| Component | Job |
|---|---|
| Docker | A developer tool: build, run, networks and volumes, on top of containerd |
| containerd | Pulls and stores images, prepares filesystems and manages containers |
| CRI-O | An alternative to containerd, built for Kubernetes |
| Shim | Parent of the container process; keeps its streams and reports its exit |
| runc | Sets up namespaces, cgroups and mounts from a configuration, then starts the program |

Because the shim is the parent, the daemons above can be restarted without stopping containers.

## The standards

The Open Container Initiative defines two that matter here:

- The **image** specification, covered in the previous article.
- The **runtime** specification: a **bundle**, meaning a root filesystem directory and a `config.json`, plus the lifecycle operations.

Kubernetes defines the **Container Runtime Interface (CRI)**, a gRPC API between the kubelet and the high level runtime.

### What is in config.json

The process to run, its user and environment, the root filesystem, mounts, which namespaces to create or join, cgroup limits, capabilities and the seccomp filter. It is the whole description of a container.

The default from `runc spec` creates six namespaces, keeps only three capabilities and makes the root filesystem read-only. It has no seccomp filter. Docker adds one, and uses a different, larger set of capabilities.

### Lifecycle

```mermaid
stateDiagram-v2
    [*] --> created: create
    created --> running: start
    running --> stopped: process exits or is killed
    stopped --> [*]: delete
```

`create` builds the environment without running your program. That gap lets other tools, such as network setup, act before it starts.

## From docker run to a process

1. The CLI sends a request to the Docker daemon.
2. The image is pulled if missing, and containerd prepares a writable filesystem over its layers.
3. Docker sets up the network.
4. A bundle with `config.json` is written.
5. containerd starts a shim, which calls `runc create` and `start`.
6. runc creates the namespaces and cgroup, mounts the filesystem, changes root, drops capabilities, applies seccomp and executes your program.
7. runc exits. The shim remains as the parent.

## From a pod to processes

```mermaid
sequenceDiagram
    participant A as API server
    participant K as kubelet
    participant R as containerd
    participant N as CNI plugin
    A->>K: pod assigned to this node
    K->>R: RunPodSandbox
    R->>N: set up pod network
    N->>R: IP address
    K->>R: PullImage
    K->>R: CreateContainer
    K->>R: StartContainer
```

1. The **pod sandbox** comes first. It holds the shared network and other namespaces, traditionally through a tiny pause container.
2. The runtime calls a CNI (Container Network Interface) plugin to give the sandbox an address.
3. Init containers run one after another.
4. The application containers are created and started, joining the sandbox's namespaces.

So a pod stuck before step 3 usually has a sandbox or network problem, not an application problem.

## Docker and Kubernetes

Kubernetes removed its built in Docker support, called dockershim, in version 1.24. Images built with Docker still run, because they follow the OCI image format. Only the node's runtime changed.

On a node, use `crictl`, which speaks CRI. `docker ps` shows nothing there.

## Stronger isolation

Ordinary containers share the host kernel. Other runtimes fit the same interfaces:

| Runtime | Approach | Trade-off |
|---|---|---|
| runc or crun | Namespaces and cgroups | Fast and light, shared kernel |
| gVisor | A user space kernel handles system calls | Some overhead and compatibility limits |
| Kata Containers | A lightweight virtual machine per pod | Stronger boundary, more memory and start time |

In Kubernetes, a **RuntimeClass** selects which one a pod uses.

## Common mistakes

### Saying Docker runs the container

runc creates the process. Docker and containerd manage it.

### Expecting docker commands on a Kubernetes node

Use `crictl`.

### Blaming the application for sandbox errors

The network or runtime failed before your code started.

### Treating the runtime socket as harmless

Access to the Docker or containerd socket is effectively root on the host. Do not mount it into containers.

## Hands-on lab

Goal: run a container with nothing but runc, and see who parents a Docker container.

You need Docker. The first step uses a privileged container, so use your own machine.

### Step 1: build a bundle by hand

```bash
docker run --rm -i --privileged ubuntu:24.04 bash <<'LAB'
export DEBIAN_FRONTEND=noninteractive
apt-get update >/dev/null 2>&1 </dev/null
apt-get install -y runc busybox-static jq >/dev/null 2>&1 </dev/null

mkdir -p /bundle/rootfs/bin /bundle/rootfs/proc
cp "$(command -v busybox)" /bundle/rootfs/bin/busybox
for tool in sh ps hostname id sleep ls grep; do ln -s busybox /bundle/rootfs/bin/$tool; done
cd /bundle
runc spec
jq -c '.process.args, [.linux.namespaces[].type], .process.capabilities.bounding, .root' config.json

jq '.process.terminal=false | .hostname="mybox" | .process.args=["sh","-c","hostname; id; ps; grep -E \"CapBnd|NoNewPrivs|Seccomp:\" /proc/1/status; ls /"]' config.json > new.json && mv new.json config.json
runc run demo1 </dev/null

echo "--- lifecycle"
jq '.process.args=["sleep","30"]' config.json > new.json && mv new.json config.json
runc create demo2 </dev/null >/tmp/out 2>&1
runc state demo2 | jq -r .status
runc start demo2
runc state demo2 | jq -r '.status, .pid'
runc kill demo2 KILL
sleep 1
runc state demo2 | jq -r .status
runc delete demo2
LAB
```

Expected: the program sees the hostname `mybox`, is process 1 and finds `Seccomp: 0`. The lifecycle prints `created`, `running`, a process ID and `stopped`.

### Step 2: who is the parent?

```bash
docker run -d --rm --name rt-lab ubuntu:24.04 sleep 60
docker run --rm ubuntu:24.04 grep -E 'Seccomp:|CapBnd' /proc/self/status
PID=$(docker inspect rt-lab --format '{{.State.Pid}}')
docker run --rm --privileged --pid=host ubuntu:24.04 bash -c "
  p=$PID
  while [ \$p -gt 1 ]; do
    printf '%s  ' \$p; tr '\0' ' ' < /proc/\$p/cmdline | cut -c1-100
    p=\$(awk '/^PPid/{print \$2}' /proc/\$p/status)
  done"
docker stop -t 1 rt-lab
```

Expected: Docker containers report `Seccomp: 2`, meaning a filter is active. The parent of `sleep` is `containerd-shim-runc-v2`, not the Docker daemon.

### Break it

- Add `"memory": {"limit": 20000000}` under `linux.resources` and run a program that uses more.
- Remove the `pid` namespace from `config.json`. What does `ps` show?
- Point `root.path` at a missing directory and read the error.

## A real incident: CVE-2019-5736

In February 2019 a flaw in runc up to 1.0-rc6 [was published](https://nvd.nist.gov/vuln/detail/CVE-2019-5736). A container running as root, either from a malicious image or one an attacker could already write to and then entered with `docker exec`, could overwrite the runc binary on the host, and so gain root there. The cause was file descriptor handling related to `/proc/self/exe`.

Lessons: the runtime is part of your security boundary and needs prompt patching, do not run containers as root without need, use user namespaces where possible and treat unknown images as hostile.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Pod stuck in `ContainerCreating` | Image pull, sandbox, network or volume | `kubectl describe pod` events |
| "failed to create pod sandbox" | CNI or runtime problem | Kubelet and containerd logs |
| `CreateContainerError` | Bad command, mount or configuration | The event message |
| Exit code 126 or 127 | Not executable, or not found | Entry point and image contents |
| Node `NotReady`, runtime unavailable | containerd down or hung | Service status and disk space |
| Containers survive a daemon restart | Normal: the shim is their parent | Nothing |

On a node, these help: `crictl pods`, `crictl ps -a`, `crictl logs`, `crictl inspect` and `journalctl -u containerd`.

## At scale

- Patch runtimes with a tested, rolling node upgrade.
- Watch pod start latency, broken down into scheduling, image pull, sandbox and container start.
- Keep disk and process limits healthy: a full image filesystem breaks starts.
- Use RuntimeClass to isolate untrusted workloads.
- Control who can reach runtime sockets and create privileged pods.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is the difference between Docker, containerd and runc?
2. What is the CRI?
3. What is the pause container for?

### Deeper

4. What happens between `docker run` and your process starting?
5. Why do containers keep running when the daemon restarts?
6. What did removing dockershim change?

### Senior and staff

7. How would you run untrusted customer code?
8. Pod start time has doubled. How do you investigate?

### Live

9. "A pod has been in `ContainerCreating` for ten minutes."

## Answer outlines

### 1. Layers

Developer tool, lifecycle and image manager, then the low level creator of the process.

### 2. CRI

The gRPC interface the kubelet uses, so that any conforming runtime can be plugged in.

### 3. Pause

Holds the pod's shared namespaces so that containers can restart without losing the network.

### 4. Start

Request, image, filesystem, network, bundle, shim, runc create and start, then runc exits.

### 5. Restart

The shim is the parent and holds the streams, not the daemon.

### 6. Dockershim

Nodes use a CRI runtime directly. Images are unchanged, and node tooling that relied on Docker had to change.

### 7. Untrusted code

Sandboxed or virtual machine runtime, separate nodes, no privileges, strict network policy, limits and fast patching.

### 8. Start latency

Split by phase from events and metrics, compare with a baseline, look at image size and registry, CNI timing, disk load and volume attachment.

### 9. Stuck pod

Read the events first. Follow the step named: scheduling is done, so check volume mounts, sandbox and CNI, then image pull. Look at kubelet and containerd logs on that node, and compare with a healthy node.

## Quick recall

- containerd manages, runc creates, the shim parents.
- A bundle is a root filesystem plus `config.json`.
- CRI is between kubelet and runtime.
- Sandbox first, then containers.
- `crictl` on nodes.
- The socket is root.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `config.json` describe?
2. What are the four lifecycle states you saw?
3. Why is there a shim?
4. Name a sandboxed runtime and its trade-off.
5. What could CVE-2019-5736 do?

## Wrapping up and further reading

When a container will not start, walk down the layers: the request, the runtime, the sandbox and network, then the process. Run step 1 once, and `config.json` stops being mysterious.

Further reading:

- [OCI runtime specification](https://github.com/opencontainers/runtime-spec/blob/main/spec.md)
- [Kubernetes: container runtime interface](https://kubernetes.io/docs/concepts/architecture/cri/)
- [Kubernetes: dockershim removal FAQ](https://kubernetes.io/blog/2022/02/17/dockershim-faq/)
- [containerd](https://containerd.io/docs/)
- [NVD: CVE-2019-5736](https://nvd.nist.gov/vuln/detail/CVE-2019-5736)
