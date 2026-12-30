---
title: "Namespaces and cgroups: how Linux builds a container"
date: 2026-12-29
tags: linux, containers, namespaces, cgroups, kubernetes, interview
---

A container feels like a small separate machine. It has its own process list, its own IP address, its own filesystem and a memory limit. Yet if you look on the host, its processes are ordinary Linux processes. So what exactly is a container?

The short answer is that there is no "container" object in the Linux kernel. A container is a process, or a group of processes, set up with two features. Namespaces control what the processes can see. Cgroups (control groups) control how much they can use. A root filesystem image and a few security settings complete the picture.

## Why it matters

Docker and Kubernetes are built on these features. When a pod is killed for using too much memory, when a service is slow although the node is idle, or when you cannot reach a port inside a container, you are dealing with namespaces or cgroups. Interviewers often ask "what is a container?" and expect you to answer from the kernel upwards.

This article builds on [processes](Process_And_Threads.md), [filesystems](Filesystems-Inodes-and-the-Page-Cache.md), [permissions and capabilities](Permissions-Users-Sudo-and-Capabilities.md) and the cgroup limits in [systemd](Systemd-Services-Restarts-Timers-and-Resource-Limits.md).

## The pieces involved

```mermaid
flowchart TD
    R["Runtime: containerd and runc"] -->|creates| NS["Namespaces: what the process can see"]
    R -->|configures| CG["Cgroup: how much it can use"]
    R -->|mounts| FS["Root filesystem from the image"]
    R -->|applies| SEC["Capabilities, seccomp, security modules"]
    NS --> P["Your process"]
    CG --> P
    FS --> P
    SEC --> P
    P -->|system calls| K["One shared host kernel"]
```

The runtime prepares the surroundings and then runs your program inside them. Namespaces give it a private view. The cgroup meters and limits it. The image supplies the files it sees as `/`. Security settings narrow what it may ask the kernel to do.

The bottom box is the important one. Every container on a machine uses the same kernel. A virtual machine, in contrast, runs its own kernel on virtual hardware. That is why containers start fast and cost little, and also why their isolation is weaker.

## Namespaces one by one

A namespace gives a group of processes their own copy of one kind of global resource. There are eight kinds.

| Namespace | Isolates |
|---|---|
| Mount (`mnt`) | The list of mounted filesystems |
| Process ID (`pid`) | Process numbers |
| Network (`net`) | Interfaces, addresses, routes, firewall rules, ports |
| UTS | Hostname and domain name |
| IPC | System V shared memory and semaphores, POSIX message queues |
| User (`user`) | User and group IDs, and capabilities |
| Cgroup | The view of the cgroup tree |
| Time | The boot and monotonic clocks, not the wall clock |

Every process is in exactly one namespace of each kind. You can see which:

```console
$ ls -l /proc/self/ns
... net -> net:[4026532563]
... pid -> pid:[4026532561]
... uts -> uts:[4026532558]
```

Two processes with the same number in brackets share that namespace. The output is shortened.

Three system calls do the work. `clone` creates a process in new namespaces, `unshare` moves the current process into new ones and `setns` joins an existing one. The commands `unshare`, `nsenter` and `lsns` let you use them from a shell.

The examples below ran as root in a test container.

### UTS: the simplest one

```console
$ hostname
4c1d5024179d
$ unshare --uts sh -c 'hostname box; hostname'
box
$ hostname
4c1d5024179d
```

The change to `box` was visible only inside the new namespace.

### PID: your own process numbers

```console
$ unshare --pid --fork --mount-proc ps -o pid,ppid,comm
    PID    PPID COMMAND
      1       0 ps
```

The first process in a new PID namespace is PID 1 inside it, while the host sees it under a different number. That has consequences. PID 1 receives only those signals from inside its namespace that it has a handler for, it must reap orphaned children, and when it exits the kernel kills every other process in the namespace.

`--mount-proc` matters. `ps` reads `/proc`, so without a new `/proc` mount it sees the old namespace's process list. In the test, `ps` then failed with `fatal library error, lookup self`.

### Network: a separate network stack

A new network namespace starts with only a loopback interface, and it is down. Some kernels also show unused tunnel devices. To connect it, you create a virtual Ethernet pair (veth), which behaves like a cable with a plug at each end, and move one end inside.

```mermaid
flowchart LR
    subgraph Host["Host network namespace"]
        H["veth-host 10.200.0.1"]
    end
    subgraph Demo["Namespace: demo"]
        D["veth-demo 10.200.0.2"]
    end
    H <-->|virtual cable| D
```

```bash
ip netns add demo
ip link add veth-host type veth peer name veth-demo
ip link set veth-demo netns demo
ip addr add 10.200.0.1/24 dev veth-host
ip link set veth-host up
ip -n demo addr add 10.200.0.2/24 dev veth-demo
ip -n demo link set veth-demo up
ip -n demo link set lo up
```

Both ends must be up. Before the inner end was up in the test, the host end showed `LOWERLAYERDOWN` and `ping` lost every packet. This pair is the basic building block of container networking. A bridge or routing rules then connect many pairs to each other and to the outside.

### User: root inside, nobody outside

```console
$ id -u
1001
$ unshare --user --map-root-user sh -c 'id -u; cat /proc/self/uid_map; hostname x'
0
         0       1001          1
hostname: you must be root to change the host name
```

Inside, the process is UID 0. The map says that UID 0 inside is UID 1001 outside, for a range of 1. It still could not change the hostname, because the hostname belongs to a UTS namespace owned by the original user namespace. Its root powers apply only to resources belonging to its own user namespace.

This is what makes rootless containers possible. Some distributions restrict unprivileged user namespaces, because they give ordinary users access to more kernel code.

### Mount: a private filesystem tree

With a mount namespace, mounts made inside do not have to appear outside. A runtime builds the container's root from the image layers, usually with overlayfs, then uses `pivot_root` to make it `/` and removes access to the old root. `chroot` only changes where path lookups start and is not a security boundary on its own.

Whether later mounts travel between namespaces is controlled by mount propagation (`private`, `shared` or `slave`), which matters for volume plugins.

### Joining a running container

`docker exec` and `kubectl exec` work by joining the existing namespaces. You can do the same from the host:

```bash
lsns -t net
sudo nsenter -t <pid> -n ip -brief addr
```

`-n` joins only the network namespace, so you can use the host's tools to debug a container that has none.

## Cgroup v2

A cgroup is a group of processes that the kernel measures and limits together. Version 2, the current one, is a single tree of directories under `/sys/fs/cgroup`. You manage it by creating directories and writing to files. Child processes start in their parent's cgroup.

```mermaid
flowchart TD
    Root["/sys/fs/cgroup"] --> S["system.slice"]
    Root --> K["kubepods.slice"]
    S --> A["sshd.service"]
    K --> P["pod cgroup"]
    P --> C1["container cgroup"]
    P --> C2["container cgroup"]
```

A limit on a parent applies to everything below it. The names above are what you typically see with systemd and Kubernetes.

### Controllers

A controller handles one resource. `cgroup.controllers` lists those available in a cgroup, and writing to `cgroup.subtree_control` enables them for its children:

```bash
echo "+cpu +memory +pids" > /sys/fs/cgroup/cgroup.subtree_control
```

One rule surprises people: apart from the root, a cgroup cannot both contain processes and enable resource controllers such as memory for its children. Processes live in the leaves.

| File | Meaning |
|---|---|
| `cgroup.procs` | Processes in the group. Write a PID to move it |
| `memory.current` | Memory in use now, including page cache |
| `memory.high` | Above this, reclaim and slow down |
| `memory.max` | Hard limit, then the OOM killer |
| `memory.events` | Counts of limit hits and kills |
| `cpu.max` | Quota and period, in microseconds |
| `cpu.weight` | Relative share when CPUs are busy |
| `cpu.stat` | Usage and throttling counters |
| `pids.max` | Maximum processes and threads |
| `io.max` | Rate limits per block device |

### Memory: hit the limit and the kernel kills

In a test cgroup with `memory.max` of 50 MB and swap disabled, a program that allocated 200 MB was killed:

```console
exit=137
$ cat memory.events
low 0
high 0
max 35
oom 1
oom_kill 1
oom_group_kill 0
```

Exit status 137 is 128 plus 9, the number of `SIGKILL`. `max` counts how often usage reached the limit, and `oom_kill` counts processes killed. See [memory under pressure](Linux_memory_under_pressure.md) for how the kernel chooses and reclaims.

### CPU: hit the limit and the process waits

CPU is different. Nothing is killed. With `cpu.max` set to `20000 100000`, a group may use 20 ms of CPU time in every 100 ms. A busy loop run for 5 seconds showed:

```console
usage_usec 1041176
nr_periods 51
nr_throttled 50
throttled_usec 3994994
```

It used about 1 second of CPU out of 5 and was stopped in 50 of 51 periods. [CFS throttling](../Kubernetes/Scaling/Why_HPA_Miss_CFS_Throttling.md) covers the effect on latency.

### PIDs: hit the limit and fork fails

With `pids.max` set to 5, a shell trying to start seven background jobs reported `Cannot fork`, and `pids.events` counted it. This contains fork bombs and runaway thread creation.

## Building a container by hand

Putting the pieces together takes a few lines. The root filesystem here is one static program, BusyBox, which provides many basic commands.

```bash
mkdir -p /tmp/root/bin /tmp/root/proc
cp /bin/busybox /tmp/root/bin/
for c in sh ps hostname ls ip mount cat id; do ln -s busybox /tmp/root/bin/$c; done

unshare --mount --uts --ipc --net --pid --fork chroot /tmp/root /bin/sh -c '
  export PATH=/bin
  mount -t proc proc /proc
  hostname box
  hostname; ps; ls /; ip link'
```

Inside, the test printed the hostname `box`, a process list where the shell was PID 1, a root directory holding only `bin` and `proc`, and a network with nothing connected. The host's hostname was unchanged.

What a real runtime adds on top:

```mermaid
sequenceDiagram
    participant C as containerd
    participant R as runc
    participant K as Kernel
    participant A as Your program
    C->>R: create from image and configuration
    R->>K: create namespaces
    R->>K: create cgroup and write limits
    R->>K: mount the root filesystem and pivot_root
    R->>K: drop capabilities, set seccomp filter and user
    R->>A: exec
    Note over R,A: runc exits and a small shim process stays to watch the container
```

The steps are simplified and not in exact order. The main additions are the image layers, `pivot_root`, fewer capabilities, a seccomp filter that blocks unneeded system calls, and often a SELinux or AppArmor profile. Your hand-made version has none of these protections, so treat it as a learning tool only.

## Common mistakes

### Believing a container is a security boundary like a virtual machine

Wrong: running untrusted code in an ordinary container and assuming it cannot reach the host. All containers share one kernel. Right: drop privileges, keep the runtime and kernel patched, and use a virtual machine or a sandboxed runtime for hostile code.

### Using --privileged to fix a permission error

Wrong:

```bash
docker run --privileged my-app
```

This removes most of the protections at once. Right: find the one capability or device needed and grant only that:

```bash
docker run --cap-add NET_ADMIN my-app
```

### Reading host resources from inside a container

Wrong: sizing worker pools from `nproc` or memory from `/proc/meminfo`. Inside a container these usually describe the host, not your limit. Right: read the cgroup files, or use a runtime that is aware of cgroups.

```bash
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
```

### Treating CPU and memory limits as the same

Too much CPU makes you slow. Too much memory gets you killed. Alert on each differently.

### Forgetting that PID 1 is special

A shell script as PID 1 may not pass `SIGTERM` to your program. Use the exec form of `ENTRYPOINT`, or a small init process. The [processes article](Process_And_Threads.md) shows both.

## Hands-on lab

Goal: isolate a hostname and process list, wire up a network namespace, and limit memory and CPU by hand.

Creating namespaces and cgroups needs privilege. This lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM.

```bash
docker run --rm -it --privileged --cgroupns=private ubuntu:24.04 bash
```

Inside the container, install the tools:

```bash
apt-get update && apt-get install -y iproute2 iputils-ping busybox-static python3 procps
```

### Part 1: namespaces

```bash
unshare --uts sh -c 'hostname box; hostname'; hostname
unshare --pid --fork --mount-proc ps -o pid,ppid,comm
```

Expected: `box` then your original hostname, and a process list where `ps` is PID 1.

### Part 2: a network namespace

```bash
ip netns add demo
ip link add veth-host type veth peer name veth-demo
ip link set veth-demo netns demo
ip addr add 10.200.0.1/24 dev veth-host
ip link set veth-host up
ip -n demo addr add 10.200.0.2/24 dev veth-demo
ip -n demo link set veth-demo up
ip -n demo link set lo up
ping -c 2 10.200.0.2
```

Expected: two replies.

### Part 3: a memory limit and a CPU limit

First move the shell's processes into a child group, so that controllers can be enabled:

```bash
mkdir /sys/fs/cgroup/init
for p in $(cat /sys/fs/cgroup/cgroup.procs); do echo $p > /sys/fs/cgroup/init/cgroup.procs; done 2>/dev/null
echo "+cpu +memory +pids" > /sys/fs/cgroup/cgroup.subtree_control
mkdir /sys/fs/cgroup/demo
```

Limit memory and exceed it:

```bash
echo 50M > /sys/fs/cgroup/demo/memory.max
echo 0 > /sys/fs/cgroup/demo/memory.swap.max
sh -c 'echo $$ > /sys/fs/cgroup/demo/cgroup.procs; exec python3 -c "x = bytearray(200*1024*1024)"'; echo "exit=$?"
cat /sys/fs/cgroup/demo/memory.events
```

Expected: `exit=137` and `oom_kill 1`.

Limit CPU and watch the throttling:

```bash
echo max > /sys/fs/cgroup/demo/memory.max
echo "20000 100000" > /sys/fs/cgroup/demo/cpu.max
sh -c 'echo $$ > /sys/fs/cgroup/demo/cgroup.procs; exec timeout 5 sh -c "while :; do :; done"'
cat /sys/fs/cgroup/demo/cpu.stat
```

Expected: `usage_usec` near 1,000,000 and `nr_throttled` close to `nr_periods`.

### Break it

A colleague's script builds a second network namespace, and the ping fails:

```bash
ip netns add broken
ip link add veth-a type veth peer name veth-b
ip link set veth-b netns broken
ip addr add 10.201.0.1/24 dev veth-a
ip link set veth-a up
ip -n broken addr add 10.201.1.2/24 dev veth-b
ip -n broken link set veth-b up
ping -c 2 -W 1 10.201.0.2
```

Find the cause using only `ip addr` and `ip route` on both sides, then fix it. Say which command showed you the problem and why.

### Cleanup

```bash
ip netns del demo
ip netns del broken
rmdir /sys/fs/cgroup/demo
exit
```

The container is removed when you exit.

## A real incident: a container escape in runc, 2024

This is a publicly disclosed vulnerability rather than a production outage. It was published on 31 January 2024 as CVE-2024-21626.

What it was: `runc`, the program that creates containers for Docker, containerd and Kubernetes setups, accidentally left some of its own file descriptors open when starting a process inside a container. One of them referred to a directory on the host.

Root cause: a file descriptor leak, combined with no check that the new process's working directory was inside the container. A process whose working directory was set to `/proc/self/fd/7/`, where the number could vary, started out on the host filesystem.

```mermaid
flowchart LR
    R["runc on the host"] -->|"leaks an open host directory"| I["new container process"]
    I -->|"working directory set through that descriptor"| H["host filesystem is reachable"]
```

Impact, according to the advisory: a malicious image, or a malicious process already in a container, could in certain conditions reach the host filesystem and overwrite host programs, leading to full control of the host. Affected versions were 1.0.0-rc93 to 1.1.11.

Detection: the advisory does not describe a way to detect exploitation. Start by finding out which `runc` version each node runs.

Fix: upgrade to runc 1.1.12 or later. The patch verifies that the working directory is inside the container, closes internal descriptors before running the program, and fixes the specific leaks.

Lessons:

- Namespaces limit what a process can name. An open descriptor to something outside goes around that.
- Treat the container runtime as security-critical software with a patching plan.
- Do not run images you do not trust, especially on shared nodes.

Source: [runc security advisory GHSA-xr7r-f8xq-vfvv](https://github.com/opencontainers/runc/security/advisories/GHSA-xr7r-f8xq-vfvv).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Container exits with 137 | `SIGKILL`, often the memory limit | `memory.events`, kernel log, the runtime's reason |
| Slow although the node is idle | CPU quota throttling | `nr_throttled` in `cpu.stat` |
| `Cannot fork` or `Resource temporarily unavailable` | `pids.max` reached | `pids.current`, `pids.events` |
| Cannot reach a port in a container | Program listens on `127.0.0.1` in its own namespace, or link or route problem | `nsenter -t <pid> -n ss -lntp` and `ip route` |
| `ps` shows the wrong processes after `unshare` | `/proc` not remounted | `--mount-proc` |
| `Operation not permitted` inside a container | Missing capability or a seccomp filter | `CapEff` in `/proc/self/status`, runtime security settings |
| Volume files owned by the wrong user | UID mapping differs | `/proc/<pid>/uid_map`, `ls -ln` |
| Container stops slowly | PID 1 ignores `SIGTERM` | Which process is PID 1 |

To go from a container to its cgroup on the host, find the process ID and read `/proc/<pid>/cgroup`. The path after `0::` is under `/sys/fs/cgroup`.

## At scale

### How Kubernetes uses these

Containers in a pod share a network namespace, so they reach each other on `localhost`, along with IPC and the hostname. A small "pause" process typically holds the namespaces so they survive container restarts. PID sharing is optional, with `shareProcessNamespace`.

Resource requests and limits become cgroup settings. A CPU limit becomes `cpu.max`, a memory limit becomes `memory.max`, and a CPU request mainly becomes `cpu.weight`.

Pods can also ask for a user namespace with `hostUsers: false`, where the cluster version, runtime and filesystem support it.

### Trade-offs

| Isolation | You gain | You pay |
|---|---|---|
| Plain containers | Fast start, high density | Shared kernel |
| Containers with user namespaces and strict profiles | Much smaller escape impact | Some software and volumes need changes |
| Sandboxed runtimes such as gVisor | A second layer between app and kernel | Compatibility and performance cost |
| Micro virtual machines such as Firecracker or Kata Containers | Separate kernel per workload | More memory and slower start |
| Separate nodes or clusters | Strong separation | Lower utilisation, more to operate |

### What a staff engineer watches

- Throttled periods and OOM kills per workload, not only average usage.
- How many pods run privileged, as root or with host namespaces, and whether policy blocks new ones.
- Kernel and runtime versions across the fleet, and how fast a critical fix can reach every node.
- Resources reserved for the node itself, so that workloads cannot starve the kubelet and runtime.
- Whether limits come from measurements. Guessed limits cause both waste and outages.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is a container?
   - Follow-up: how is it different from a virtual machine?
2. What is the difference between a namespace and a cgroup?
   - Follow-up: name the namespace types.

### Intermediate

3. What happens when a container exceeds its memory limit, and its CPU limit?
   - Follow-up: how would you prove which one happened?
4. Two containers in a pod talk over `localhost`. How does that work?
   - Follow-up: what keeps the network alive if one container restarts?
5. Why does PID 1 behave differently?
   - Follow-up: what happens to the other processes when it exits?

### Senior and staff

6. What happens between `docker run` and your program starting?
   - Follow-up: which parts provide security?
7. Is root in a container the same as root on the host?
   - Follow-up: what does a user namespace change, and what does it not fix?
8. You must run customers' code on shared hardware. How do you isolate it?
   - Follow-up: how do you patch a runtime vulnerability across thousands of nodes?

### Live troubleshooting

9. A service in a container listens on port 8080, yet connections from the host are refused. Talk through how you would find the cause.

## Answer outlines

### 1. Container and virtual machine

Ordinary processes isolated with namespaces, limited with cgroups, given their own root filesystem and restricted by security settings. They share the host kernel. A virtual machine runs its own kernel on virtual hardware, with a stronger boundary and more overhead.

### 2. Namespace and cgroup

Namespaces limit what you see, cgroups limit and measure what you use. Mount, PID, network, UTS, IPC, user, cgroup and time.

### 3. Exceeding limits

Memory: reclaim first, then an OOM kill, often seen as exit 137 and in `memory.events`. CPU: throttling, seen in `cpu.stat`, with higher latency and no kill. Exit 137 alone proves only `SIGKILL`, so confirm with the counters or logs.

### 4. localhost in a pod

The containers share one network namespace, so they share interfaces and port space. A pause process holds the namespace. Two containers cannot listen on the same port.

### 5. PID 1

The kernel ignores signals from its namespace that it has no handler for, it inherits orphans and must reap them, and when it exits the kernel kills everything else in the namespace.

### 6. From docker run

The client asks the daemon, which has containerd prepare the image and configuration. A shim calls runc, which sets up namespaces, cgroup, mounts, `pivot_root`, capabilities, seccomp and user, then executes the program. Capabilities, seccomp, security modules and user namespaces provide the protection.

### 7. Container root

Without a user namespace it is UID 0 to the kernel, restricted by capabilities and filters. With one, it maps to an unprivileged host user. That reduces the damage from an escape but does not remove kernel bugs, and can expose more kernel code to unprivileged users.

### 8. Untrusted code

Assume a container alone is not enough. Use micro virtual machines or a sandboxed runtime, separate nodes per tenant, no privileges, network isolation, limits on every resource and short-lived credentials. For patching: know versions, replace nodes in waves with automatic stop on failure, and have a faster path for critical fixes.

### 9. Connection refused

Check that the program is running and which address it listens on with `nsenter -t <pid> -n ss -lntp`. `127.0.0.1` inside the container is not reachable through its network interface, so bind to `0.0.0.0`. Then check port publishing, the container's address and routes, and firewall rules.

## Quick recall

- Container: processes plus namespaces, cgroup, root filesystem and security settings.
- Namespaces control what is visible. Cgroups control how much is usable.
- `unshare` creates, `nsenter` joins, `lsns` lists.
- A veth pair is a virtual cable between network namespaces.
- Over memory: killed. Over CPU: throttled. Over PIDs: fork fails.
- Cgroup v2 is one tree, and processes live in the leaves.
- All containers share the kernel.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the eight namespace types.
2. Why does `ps` need a new `/proc` mount?
3. What does `cpu.max` of `50000 100000` mean?
4. What does exit status 137 tell you, and what does it not?
5. What does `pivot_root` do that `chroot` does not?
6. Which namespaces do containers in a pod share by default?
7. What does a user namespace map?
8. What was leaked in CVE-2024-21626?

## Wrapping up and further reading

Once you see a container as a process with a restricted view and a budget, container problems become ordinary Linux problems. Ask what it can see, what it may use and what it is allowed to do, then check each on the host. That is also the clearest way to answer "what is a container?" in an interview.

Further reading:

- [namespaces(7) manual page](https://man7.org/linux/man-pages/man7/namespaces.7.html)
- [user_namespaces(7) manual page](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
- [pid_namespaces(7) manual page](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html)
- [Linux kernel documentation: Control Group v2](https://docs.kernel.org/admin-guide/cgroup-v2.html)
- [OCI Runtime Specification](https://github.com/opencontainers/runtime-spec)
- [runc security advisory, January 2024](https://github.com/opencontainers/runc/security/advisories/GHSA-xr7r-f8xq-vfvv)
