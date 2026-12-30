---
title: "Container security: limiting what a container can do"
date: 2026-12-29
tags: containers, security, capabilities, seccomp, interview
---

A dependency in your web application turns out to run any command an attacker sends. It is inside a container, so is everything else safe? That depends on who the process runs as, what it may ask the kernel to do, what is mounted into it and whether the kernel has a flaw.

The short answer is that containers share the host kernel, so you reduce risk in layers: trusted images, a non-root user, few capabilities, a system call filter, a security module, a read-only filesystem, tight network and secret access, and a patched host. Code you do not trust needs a stronger boundary.

## Why it matters

Security questions come up in platform and SRE interviews, often as "how would you harden this?" The strongest answers name what each control stops.

This builds on [namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md), [permissions and capabilities](../../Linux/Permissions-Users-Sudo-and-Capabilities.md) and [images and layers](Container-Images-and-Layers.md).

## The pieces involved

```mermaid
flowchart TD
    I["Image: trusted, small, scanned, signed"] --> P["Process: non-root, no new privileges"]
    P --> K["Kernel controls: capabilities, seccomp, AppArmor or SELinux"]
    K --> R["Resources: limits, read-only files, few mounts"]
    R --> N["Network and secrets: least access"]
    N --> H["Host: patched, monitored, minimal"]
```

Start with a threat model: what are you protecting, from whom, and what happens if this container is taken over?

## Root in a container

Without user namespaces, root in a container is user ID 0 to the kernel too. Namespaces and the other controls restrict it, but if something lets it out, it is root.

- Set a non-root user in the image and at run time.
- **Rootless** mode runs the daemon and containers as an ordinary user. A break out gains only that user's rights. Some features, such as low ports and certain networking, need extra setup.
- **User namespaces** map root inside to an unprivileged ID outside.

## Capabilities

Linux splits root's power into capabilities. Docker grants a default subset, not all.

| Run | Effective capabilities |
|---|---|
| Default | `00000000a80425fb`, a limited set |
| `--cap-drop=ALL` | None |
| `--privileged` | All |
| Non-root user | None effective |

Drop everything and add back only what is needed:

```bash
docker run --cap-drop=ALL --cap-add=NET_BIND_SERVICE myimage
```

`CAP_SYS_ADMIN` covers so many operations that adding it is close to giving root on the host.

## System calls and security modules

**seccomp** filters system calls. Docker's default profile blocks a number of risky ones, such as creating new user namespaces without privilege. Kubernetes applies the runtime's default only if you ask for `RuntimeDefault`, or configure the kubelet to use it by default.

**AppArmor** and **SELinux** restrict which files and operations a process may use, whatever its user. Disabling them to silence an error removes a real defence; read the denial and adjust the policy.

## no-new-privileges

A **setuid** program runs with its owner's rights, so an unprivileged process can become root by running one. `no-new-privileges` stops a process from gaining privileges that way. In Kubernetes it is `allowPrivilegeEscalation: false`.

## What breaks isolation

These give a container control of the host, directly or nearly:

| Setting | Why it is dangerous |
|---|---|
| `--privileged` | All capabilities, all devices, no seccomp |
| Mounting the runtime socket | Can start a privileged container |
| Mounting `/` or sensitive host paths | Can change the host |
| Host PID or network namespace | Sees or affects host processes and traffic |
| `CAP_SYS_ADMIN`, `CAP_SYS_PTRACE`, `CAP_SYS_MODULE` | Powerful kernel operations |

## The kernel is shared

A kernel flaw can bypass every container control. Patch hosts promptly. For hostile code, such as customers' scripts, use a sandbox like gVisor or a virtual machine based runtime, on separate nodes.

## Images and supply chain

- Use minimal, maintained base images and rebuild often.
- Scan for known vulnerabilities, and prioritise by whether they are reachable and exploitable.
- Keep secrets out of images.
- Record a software bill of materials, sign images and verify signatures at deployment.
- Allow only approved registries.

A scan finds known problems in known packages. It does not prove an image is safe.

## In Kubernetes

A hardened container looks like this:

```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 65532
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities:
    drop: ["ALL"]
  seccompProfile:
    type: RuntimeDefault
```

**Pod Security Standards** define `privileged`, `baseline` and `restricted` levels, and admission control can enforce them per namespace.

## Detecting problems

Prevention fails sometimes. Watch for shells started in containers, unexpected outbound connections, writes to unusual paths and new privileged pods. Tools such as Falco watch system calls for this. Keep audit logs, and have a plan to isolate a node.

## Common mistakes

### Running as root by default

Most applications do not need it.

### `--privileged` to fix a permission error

Find the one capability or device required.

### Believing a scan means secure

Configuration and runtime behaviour matter as much.

### Secrets in environment variables everywhere

They appear in inspection output and crash reports. Prefer mounted files or a secret manager, with short-lived credentials.

### No network policy

One compromised pod can reach everything.

## Hands-on lab

Goal: see each control take a power away.

You need Docker. One command uses `--privileged` to show what it grants, so use your own machine.

```bash
U=ubuntu:24.04
```

### Step 1: capabilities

```bash
for option in "" "--cap-drop=ALL" "--privileged" "--user 1000"; do
  printf '[%s] ' "$option"
  docker run --rm $option $U grep -E 'CapEff|Seccomp:' /proc/self/status | tr '\n' ' '
  echo
done
docker run --rm $U chown nobody /tmp && echo ok
docker run --rm --cap-drop=ALL $U chown nobody /tmp
```

Expected: fewer capabilities with each restriction, and `chown` refused once they are dropped, even as root. The `--privileged` line also shows `Seccomp: 0`.

### Step 2: mounts and system calls

```bash
docker run --rm $U mount -t tmpfs none /mnt
docker run --rm --privileged $U sh -c 'mount -t tmpfs none /mnt && echo mounted'
docker run --rm $U unshare -U true
docker run --rm --security-opt seccomp=unconfined $U sh -c 'unshare -U true && echo userns-ok'
```

Expected: mounting fails without privilege. The default seccomp profile blocks `unshare -U`, and removing it allows the call, if your kernel permits.

### Step 3: setuid

```bash
S='cp /usr/bin/id /tmp/myid; chmod u+s /tmp/myid; setpriv --reuid=1000 --regid=1000 --clear-groups /tmp/myid'
docker run --rm $U bash -c "$S"
docker run --rm --security-opt no-new-privileges $U bash -c "$S"
```

Expected: the first prints `euid=0(root)` for an ordinary user. With `no-new-privileges` there is no `euid=0`.

### Step 4: devices

```bash
docker run --rm $U sh -c 'ls /dev | wc -l'
docker run --rm --privileged $U sh -c 'ls /dev | wc -l'
```

Expected: far more devices when privileged, including host disks.

### Break it

- Run a web server with `--read-only --cap-drop=ALL --user 1000` and fix each failure without removing a control.
- Explain why `--cap-drop=ALL` does not stop a process reading a secret mounted into the container.
- Scan an image with a scanner of your choice and decide which finding to fix first.

## A real incident: Dirty Pipe, 2022

Max Kellermann [described](https://dirtypipe.cm4all.com/) CVE-2022-0847, a Linux kernel flaw present since version 5.8 that allowed overwriting data in files the process could only read. It was fixed in 5.16.11, 5.15.25 and 5.10.102.

Why it matters for containers: they share the host's kernel, and often share read-only image files. A flaw like this sits below namespaces, capabilities and user settings.

Lessons: have a way to patch and reboot every node quickly, keep an inventory of kernel versions and isolate untrusted workloads with a stronger boundary.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| "Operation not permitted" | Missing capability or seccomp block | Which call failed, using a trace in a test environment |
| "Permission denied" on a file that looks readable | AppArmor or SELinux | Audit log denials |
| Cannot bind port 80 | Non-root without the capability | Use a high port |
| Pod rejected at creation | Pod Security admission | The admission message |
| App fails with read-only root | Writes to `/tmp` or cache paths | Mount an `emptyDir` there |

## At scale

- Make the secure settings the default in templates, and enforce them at admission.
- Offer a reviewed exception process with an expiry date.
- Set vulnerability fix times by severity and exposure.
- Separate sensitive workloads onto their own nodes or clusters.
- Practise incident response: isolate, capture evidence, rotate credentials.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Is a container a security boundary?
2. Why run as non-root?
3. What are capabilities?

### Deeper

4. What does seccomp do, and how does it differ from AppArmor?
5. Why is mounting the Docker socket dangerous?
6. What does `allowPrivilegeEscalation: false` prevent?

### Senior and staff

7. How would you secure a multi-tenant cluster that runs customer code?
8. A critical vulnerability is announced in a base image used by 300 services. What do you do?

### Live

9. "A container is making connections to an unknown address."

## Answer outlines

### 1. Boundary

A useful one, weaker than a virtual machine because the kernel is shared.

### 2. Non-root

Limits damage and many escape paths.

### 3. Capabilities

Separate pieces of root's power, granted individually.

### 4. seccomp and AppArmor

seccomp filters which system calls can be made. AppArmor and SELinux control access to objects such as files.

### 5. Socket

Whoever can use it can start a container with the host filesystem mounted.

### 6. Escalation

Gaining privileges through setuid programs and similar.

### 7. Multi-tenant

Sandboxed runtimes, node or cluster separation, restricted pod policy, network isolation, quotas, no shared credentials, audit and patching.

### 8. Base image

Assess exploitability, find affected images from the inventory, rebuild the base, roll out by exposure, add temporary mitigations and report progress.

### 9. Unknown connections

Treat as an incident. Restrict egress, preserve evidence, identify the process and image, check for new files and credentials used, rotate secrets, replace from a clean image and find how it got in.

## Quick recall

- Shared kernel.
- Non-root, drop all capabilities.
- Default seccomp profile.
- No privilege escalation.
- Never casually privileged or socket mounts.
- Patch hosts.
- Sandbox untrusted code.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `--privileged` change?
2. Write the hardened `securityContext`.
3. How can an unprivileged user become root through a file?
4. Name three settings that break isolation.
5. Why did Dirty Pipe matter for containers?

## Wrapping up and further reading

Container security is a set of small refusals. Add them by default, know what each one stops, and keep the host patched. Run the lab until you can predict each result.

Further reading:

- [Docker: seccomp security profiles](https://docs.docker.com/engine/security/seccomp/)
- [Docker: rootless mode](https://docs.docker.com/engine/security/rootless/)
- [Kubernetes: Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Linux man pages: capabilities](https://man7.org/linux/man-pages/man7/capabilities.7.html)
- [NIST SP 800-190: application container security guide](https://csrc.nist.gov/pubs/sp/800/190/final)
- [The Dirty Pipe vulnerability](https://dirtypipe.cm4all.com/)
