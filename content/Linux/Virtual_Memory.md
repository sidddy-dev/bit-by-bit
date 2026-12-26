---
title: Understanding Linux virtual memory
date: 2026-12-26
---

`top` says your process is using 8 GB of virtual memory on a machine with 4 GB of RAM. How is that possible, and should you worry?

Usually you should not. Every process gets its own private range of addresses. The kernel gives an address real RAM only when the process actually uses it. The number to watch first is resident memory (RSS), the part that is in RAM right now.

## The pieces involved

```mermaid
flowchart LR
    P[Process: virtual addresses] --> M[MMU]
    M --> T{TLB has the translation?}
    T -->|Yes| RAM[Physical RAM]
    T -->|No| PT[Walk the page table]
    PT -->|Page present| RAM
    PT -->|Not present or not allowed| F[Page fault: kernel steps in]
    F --> RAM
    F <--> D[Files and swap on disk]
```

Memory is handled in fixed-size blocks called pages. The page table maps virtual pages to physical ones, and the TLB caches recent translations in the CPU.

```console
$ getconf PAGESIZE
4096
```

## Step 1: Look at a process's address space

```console
$ head -8 /proc/self/maps
55b0ba616000-55b0ba618000 r--p 00000000 fe:00 863    /usr/bin/head
55b0ba618000-55b0ba61e000 r-xp 00002000 fe:00 863    /usr/bin/head
...
55b0f2d54000-55b0f2d75000 rw-p 00000000 00:00 0      [heap]
7f44aac00000-7f44aac28000 r--p 00000000 fe:00 44     /usr/lib/x86_64-linux-gnu/libc.so.6
```

Each line is a region with its address range, permissions and backing file. Regions with no file, such as the heap, are called anonymous memory.

## Step 2: See that allocating is not using

Save this as `vm_demo.py`. It maps 512 MB, then writes one byte to every 4 KB page.

```python
import mmap, resource

SIZE = 512 * 1024 * 1024

def show(label):
    fields = {}
    with open("/proc/self/status") as f:
        for line in f:
            key, value = line.split(":", 1)
            fields[key] = value.strip()
    faults = resource.getrusage(resource.RUSAGE_SELF).ru_minflt
    print(f"{label:<10} VmSize={fields['VmSize']:>10}  VmRSS={fields['VmRSS']:>10}  minor faults={faults}")

show("start")
buf = mmap.mmap(-1, SIZE, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
show("mapped")
for offset in range(0, SIZE, mmap.PAGESIZE):
    buf[offset] = 1
show("touched")
buf.close()
show("closed")
```

```console
$ python3 vm_demo.py
start      VmSize=  36212 kB  VmRSS=  12416 kB  minor faults=731
mapped     VmSize= 560500 kB  VmRSS=  12416 kB  minor faults=731
touched    VmSize= 560500 kB  VmRSS= 536704 kB  minor faults=34267
closed     VmSize=  36212 kB  VmRSS=  12416 kB  minor faults=34267
```

After mapping, the virtual size grew by 512 MB and RSS did not move. RSS grew only when the pages were written.

## Step 3: Understand page faults

```mermaid
sequenceDiagram
    participant P as Process
    participant C as CPU
    participant K as Kernel
    P->>C: write to a new address
    C->>K: page fault, no mapping yet
    K->>K: check the address is valid
    K->>K: allocate and zero a page, update the page table
    K-->>C: return
    C-->>P: the write is retried and succeeds
```

A minor fault is resolved without reading from disk. A major fault needs a disk read and is far slower. An access outside any valid region gets the process a segmentation fault.

The demo touched 131,072 pages of 4 KB but took only about 33,500 faults. The test machine had 16 KB transparent huge pages set to `always`, so one fault could fill four small pages. On your machine the count may be close to 131,000 or far lower.

## Step 4: Read system memory correctly

```console
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           7.8Gi       339Mi       7.5Gi        16Mi       180Mi       7.5Gi
Swap:             0B          0B          0B
```

Look at `available`, not `free`. Linux uses spare RAM to cache files (the page cache) and can reclaim much of it when programs need memory. A busy server with little `free` memory can be perfectly healthy.

## Step 5: Watch for real pressure

Swap is disk space where the kernel can move anonymous pages that are not being used. Some used swap is not a problem by itself. Constant movement in and out is.

```console
$ vmstat 1 3
```

Check the `si` (swap in) and `so` (swap out) columns. They should be at or near zero most of the time.

```console
$ cat /proc/pressure/memory
some avg10=0.00 avg60=0.00 avg300=0.00 total=0
full avg10=0.00 avg60=0.00 avg300=0.00 total=0
```

This shows the share of time tasks were stalled waiting for memory. `full` means all non-idle tasks were stalled at once.

## Overcommit and the OOM killer

Linux can promise more memory than it has, because most programs never touch everything they ask for.

```console
$ cat /proc/sys/vm/overcommit_memory
0
```

Mode 0 is heuristic overcommit, mode 1 always allows, and mode 2 enforces a limit (`CommitLimit` in `/proc/meminfo`). If memory runs out and nothing can be reclaimed, the kernel's OOM killer ends a process.

```mermaid
flowchart TD
    A[Memory is needed] --> B{Free pages?}
    B -->|Yes| C[Allocate]
    B -->|No| D{Can cache be dropped or pages swapped?}
    D -->|Yes| E[Reclaim, then allocate]
    D -->|No| F[OOM killer picks a process]
```

In containers, a cgroup memory limit can trigger this even when the host has plenty of free RAM. An exit code of 137 means the process got SIGKILL, which is often but not always an OOM kill. Check `memory.events` in the cgroup (v2), or the `OOMKilled` reason in Kubernetes.

## Try it yourself

1. Run `python3 vm_demo.py` and compare the `mapped` and `touched` lines.
2. Change the loop step to `mmap.PAGESIZE * 16`. Expect RSS after `touched` to be much lower than before, though the exact value depends on your huge page settings.
3. Change `buf[offset] = 1` to `buf[offset]` (read only). Expect RSS to stay low, because untouched anonymous pages can all point to a shared zero page.

## Troubleshooting

| What you see | Likely cause | What to check |
|---|---|---|
| Huge virtual size, small RSS | Reserved but unused address space | Usually nothing to fix |
| Little `free` memory | Page cache | The `available` column |
| RSS grows without stopping | A leak or an unbounded cache | `/proc/<pid>/smaps_rollup` over time, a language profiler |
| Slow, with non-zero `si` and `so` | Swapping | `vmstat 1`, memory pressure, largest processes |
| Process killed suddenly | OOM killer | `dmesg` or `journalctl -k`, cgroup `memory.events` |

## Wrapping up

Virtual size is what a process has asked for, and RSS is what it currently holds in RAM. When memory looks tight, check `available`, swap activity and pressure before adding more RAM.