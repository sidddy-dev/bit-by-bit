---
title: "Logs and resource usage"
date: 2027-01-01
tags: cka, kubernetes, troubleshooting, logs, metrics, monitoring
---

Two short exam competencies live here: finding the right line in a log, and finding which pod uses the most. They are quick marks once you know the options.

Exam domain: Troubleshooting, 30%. Competencies: manage and evaluate container output streams, and monitor cluster and application resource usage.

## How logs work

A container writes to **standard output** and **standard error**. The runtime saves both in a file on the node, and `kubectl logs` reads that file through the kubelet.

What follows from that:

- An application that writes to its own file shows nothing in `kubectl logs`. Add a [sidecar](../01_Foundations/04-Pods-Labels-and-Namespaces.md) that prints the file.
- Logs disappear with the pod. The previous container's log is kept only until the next restart.
- The kubelet starts a new file when one reaches 10 MiB, by default, and `kubectl logs` shows only the newest file. Older lines may still be in `/var/log/pods` on the node.

## Lab: the options that matter

```bash
kubectl create namespace logs
kubectl -n logs create deployment talk --image=busybox:1.36 --replicas=2 -- sh -c 'i=0; while true; do i=$((i+1)); echo "INFO request $i"; [ $((i % 5)) -eq 0 ] && echo "ERROR payment $i failed" >&2; sleep 1; done'
kubectl -n logs rollout status deployment talk --timeout=90s
sleep 12
P=$(kubectl -n logs get pod -l app=talk -o jsonpath='{.items[0].metadata.name}')
kubectl -n logs logs "$P" --tail=3
kubectl -n logs logs "$P" --since=5s --timestamps | tail -3
kubectl -n logs logs -l app=talk --prefix --tail=2
kubectl -n logs logs "$P" | grep ERROR > /tmp/errors.txt
cat /tmp/errors.txt
```

| Option | Does |
|---|---|
| `-c NAME` | Chooses the container |
| `--all-containers` | All containers in the pod |
| `--previous`, `-p` | The run before the current one; use it when the container is running again |
| `--tail=N`, `--since=10m` | Limits how much |
| `--timestamps` | Adds times |
| `--prefix` | Adds the pod's name, useful with `-l` |
| `-f` | Follows |

`kubectl logs deployment/NAME` reads only **one** pod of the deployment. Use `-l` for several. With `-l`, only the last 10 lines of each pod are shown unless you set `--tail`.

### Logs outside kubectl

| Source | Where |
|---|---|
| kubelet, containerd | `journalctl -u kubelet`, `journalctl -u containerd` |
| Any container, when the API is down | `crictl logs ID`, or `/var/log/containers/` |
| Kernel, for example memory kills | `dmesg -T`, `journalctl -k` |

```bash
docker exec cka-worker sh -c 'ls /var/log/containers | head -5'
docker exec cka-worker sh -c 'tail -n 2 $(ls /var/log/containers/talk* 2>/dev/null | head -1)' || true
```

Each line in the file has a time, the stream (`stdout` or `stderr`) and `F` for a full line, or `P` for part of a long one.

## Events

Events are the cluster's diary. They are kept for only one hour by default.

```bash
kubectl -n logs get events --sort-by=.lastTimestamp | tail -5
kubectl get events -A --field-selector type=Warning | tail -5
kubectl -n logs events --for deployment/talk
```

"Write a script that shows the latest events in the whole cluster, sorted by time" is a natural small task:

```sh
echo "kubectl get events -A --sort-by=.metadata.creationTimestamp" > /opt/events.sh
```

## Resource usage

`kubectl top` shows what is used **now**, from the metrics server:

```bash
kubectl top nodes --sort-by=memory
kubectl top pods -A --sort-by=cpu | head -5
kubectl top pods -A --sort-by=memory | head -5
kubectl -n kube-system top pods --containers -l k8s-app=kube-dns
```

A typical task is "find the pod with label `x` that uses the most CPU and write its name to a file":

```bash
kubectl -n kube-system top pods -l k8s-app=kube-proxy --sort-by=cpu --no-headers | head -1 | awk '{print $1}' > /tmp/top-pod.txt
cat /tmp/top-pod.txt
```

Check the sorting with your eyes before you write the answer.

### Three numbers that are not the same

| Number | Command |
|---|---|
| Used now | `kubectl top` |
| Requested | `kubectl describe node`, under "Allocated resources" |
| Capacity | `kubectl describe node`, under "Allocatable" |

A pod can be `Pending` for lack of CPU while `kubectl top nodes` shows 5% used, because scheduling counts requests.

### If `kubectl top` does not work

```bash
kubectl get apiservice v1beta1.metrics.k8s.io
kubectl -n kube-system get pods -l k8s-app=metrics-server
kubectl -n kube-system logs deployment/metrics-server --tail=3
```

| Message | Cause |
|---|---|
| `Metrics API not available` | Not installed, or the APIService is not `Available` |
| `x509: cannot validate certificate` in its log | Self-signed kubelet certificates; the lab flag `--kubelet-insecure-tls` avoids the check |
| `metrics not available yet` | Wait a minute |

The metrics API became stable (`metrics.k8s.io/v1`) in Kubernetes v1.37. The metrics server version in this course still registers `v1beta1`, and you will see both names in documentation.

### Clean up

```bash
kubectl delete namespace logs --timeout=120s
rm -f /tmp/errors.txt /tmp/top-pod.txt
```

## Beyond the exam

`kubectl top` and `kubectl logs` keep almost no history. Real clusters send metrics to a system such as Prometheus and logs to a central store. The exam does not ask you to build those.

## Check yourself

1. How do you read the log of a container that has just crashed?
2. Why does `kubectl logs` show nothing for a busy application?
3. How do you list pods in all namespaces by memory?

Answers: `kubectl logs POD`, or with `--previous` if it has already started again; it writes to a file instead of standard output, or you chose the wrong container; `kubectl top pods -A --sort-by=memory`.

Next: [practice tasks by domain](../07_Exam_Practice/01-Practice-Tasks-by-Domain.md).

## Further reading

- [Logging architecture](https://kubernetes.io/docs/concepts/cluster-administration/logging/)
- [Resource metrics pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
