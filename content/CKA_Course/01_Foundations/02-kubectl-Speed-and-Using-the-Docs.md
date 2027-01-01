---
title: "kubectl speed and using the docs"
date: 2027-01-01
tags: cka, kubernetes, kubectl, exam
---

You have two hours for 15 to 20 tasks, so about six or seven minutes each. People who fail often know the material but type every manifest by hand. This lesson is about not doing that.

The short version: generate YAML with `kubectl`, look up fields with `kubectl explain`, copy the rest from the official docs, and check your work before moving on.

## The first minute of every task

Each task names a host, and you must work on that host:

```sh
ssh cka-node-name
```

The exam hosts already have `kubectl`, the alias `k` and tab completion. When the task is done, type `exit` to get back to the `base` machine, because you cannot `ssh` from one host to another.

To get the same shortcuts on your own machine:

```sh
alias k=kubectl
source <(kubectl completion bash)
complete -o default -F __start_kubectl k
```

Use `completion zsh` if your shell is zsh. Two variables are worth typing in the exam when you start a long task:

```sh
export do="--dry-run=client -o yaml"
export now="--grace-period=0 --force"
```

Then `k run web --image=nginx $do` prints a manifest, and `k delete pod web $now` does not wait 30 seconds. Shell settings do not follow you to the next host, so do not spend long on them.

If `vim` is your editor, these settings stop most YAML indentation mistakes. Put them in `~/.vimrc`:

```text
set expandtab tabstop=2 shiftwidth=2 number
```

## Generate, do not type

`kubectl create` and `kubectl run` can build most objects. With `--dry-run=client -o yaml` they print the YAML without sending it to the cluster.

```bash
kubectl create namespace speed
kubectl -n speed run web --image=nginx:1.29 --port=80 --labels=app=web --dry-run=client -o yaml > /tmp/pod.yaml
kubectl -n speed apply -f /tmp/pod.yaml
kubectl -n speed create deployment api --image=nginx:1.29 --replicas=2
kubectl -n speed expose deployment api --port=80 --target-port=80
kubectl -n speed create configmap settings --from-literal=MODE=dev
kubectl -n speed create secret generic login --from-literal=password=example
kubectl -n speed create job once --image=busybox:1.36 -- sh -c 'echo done'
kubectl -n speed create cronjob tick --image=busybox:1.36 --schedule='*/5 * * * *' -- date
kubectl -n speed get all
```

What each generator covers:

| You need | Start with |
|---|---|
| Pod | `kubectl run` |
| Deployment, Job, CronJob | `kubectl create deployment`, `job`, `cronjob` |
| Service | `kubectl expose` |
| ConfigMap, Secret | `kubectl create configmap`, `create secret` |
| Role, RoleBinding, ServiceAccount | `kubectl create role`, `rolebinding`, `serviceaccount` |
| Ingress | `kubectl create ingress` |
| ResourceQuota, PriorityClass, PodDisruptionBudget | `kubectl create quota`, `priorityclass`, `pdb` |
| HorizontalPodAutoscaler | `kubectl autoscale` |

There is no generator for PersistentVolumes, claims, StorageClasses, NetworkPolicies, DaemonSets, StatefulSets or Gateway API objects. Copy those from the docs. For a DaemonSet, a fast trick is to generate a Deployment, change `kind`, and delete `replicas`, `strategy` and `status`.

## Change what already exists

```bash
kubectl -n speed set image deployment/api nginx=nginx:1.28
kubectl -n speed scale deployment api --replicas=3
kubectl -n speed set resources deployment api --requests=cpu=50m,memory=32Mi
kubectl -n speed label pod web tier=front
kubectl -n speed annotate pod web note=practice
kubectl -n speed patch deployment api -p '{"spec":{"minReadySeconds":5}}'
kubectl -n speed rollout status deployment api --timeout=120s
```

`kubectl edit` opens the live object in your editor and is often the fastest route of all. If it refuses a change because the field cannot be altered, it saves your version to a file in `/tmp`. Then use:

```sh
kubectl replace --force -f /tmp/kubectl-edit-12345.yaml
```

That deletes the object and creates it again. It is normal for a pod, and dangerous for something holding data.

## Look up fields without leaving the terminal

`kubectl explain` prints the fields of any object, straight from the cluster, including custom resources:

```bash
kubectl explain pod.spec.containers.livenessProbe | head -20
kubectl explain pod.spec.affinity --recursive | head -20
kubectl api-resources --namespaced=false | head
```

`kubectl api-resources` is how you find the short name, the API group and whether a kind lives in a namespace.

## Ask precise questions

Some tasks want one value written to a file. Three ways to extract data:

```bash
kubectl get nodes -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.nodeInfo.kubeletVersion}{"\n"}{end}'
kubectl get pods -A --sort-by=.metadata.creationTimestamp | tail -3
kubectl -n speed get pods -o custom-columns=NAME:.metadata.name,NODE:.spec.nodeName,IMAGE:.spec.containers[0].image
kubectl get pods -A --field-selector spec.nodeName=cka-worker
kubectl -n speed get pods -l app=api -o name
```

**JSONPath** is a small language for picking fields out of an object. When you cannot remember a path, print the object with `-o yaml` and read down from the top. The exam hosts also have `yq`.

If the task says "write the command", put the command in the file, not its output. Read those sentences twice.

## Use the docs well

During the exam you may open `kubernetes.io/docs`, `kubernetes.io/blog`, `helm.sh/docs`, the Gateway API site and any links in the task's Quick Reference box. You may use the search box on `kubernetes.io/docs`, but must not open results that lead elsewhere. Rules change, so read the [current list](https://docs.linuxfoundation.org/tc-docs/certification/certification-resources-allowed) in the week of your exam.

Search terms that land on a page with YAML worth copying:

| You need | Search for |
|---|---|
| PersistentVolume, claim and pod together | "configure pod persistent volume storage" |
| NetworkPolicy | "network policies" |
| Node affinity | "assign pods nodes affinity" |
| Upgrade steps | "upgrading kubeadm clusters" |
| etcd backup and restore | "operating etcd clusters" |
| Ingress with TLS | "ingress" |
| Gateway and HTTPRoute | "gateway api" |
| Sidecar container | "sidecar containers" |
| Many commands on one page | "kubectl quick reference" |

Practise with the docs open and nothing else. If you prepare with a search engine or an assistant, you are training a skill the exam does not allow.

## Verify before you leave

Marks come from the state of the cluster, not from your intentions. A ten-second check for each kind of task:

| Task | Proof |
|---|---|
| Workload | `kubectl get pods` shows `Running` and `READY` full |
| Service | `kubectl get endpointslices` lists addresses, and a `curl` works |
| RBAC | `kubectl auth can-i ... --as=...` |
| Network policy | One allowed and one blocked connection |
| Storage | Claim is `Bound`, and the file is there from inside the pod |
| Node repair | `kubectl get nodes` shows `Ready`, and the service is enabled |

## Common mistakes

| Mistake | Do this instead |
|---|---|
| Working on the wrong host or namespace | Run the given `ssh` line, and put `-n` in every command |
| Typing manifests from memory | Generate, then edit |
| Spending 15 minutes on one task | Flag it and move on after about eight |
| Forgetting `exit` | Look at the prompt before each task |
| Trusting `created` as success | Check the result |

## Clean up

```bash
kubectl delete namespace speed
rm -f /tmp/pod.yaml
```

## Practice

Do these against the clock, five minutes in total:

1. Create a namespace `drill` with a deployment `site` of three `nginx:1.29` replicas.
2. Expose it on port 8080, sending traffic to port 80.
3. Write the names of its pods, one per line, to `/tmp/site-pods.txt`.
4. Write the name of the node with the oldest creation time to `/tmp/oldest-node.txt`.

One solution:

```bash
kubectl create namespace drill
kubectl -n drill create deployment site --image=nginx:1.29 --replicas=3
kubectl -n drill expose deployment site --port=8080 --target-port=80
kubectl -n drill rollout status deployment site --timeout=120s
kubectl -n drill get pods -l app=site -o custom-columns=N:.metadata.name --no-headers > /tmp/site-pods.txt
kubectl get nodes --sort-by=.metadata.creationTimestamp -o jsonpath='{.items[0].metadata.name}' > /tmp/oldest-node.txt
cat /tmp/site-pods.txt /tmp/oldest-node.txt
kubectl delete namespace drill
```

Next: [how a cluster works](03-How-a-Cluster-Works.md).

## Further reading

- [kubectl quick reference](https://kubernetes.io/docs/reference/kubectl/quick-reference/)
- [JSONPath support](https://kubernetes.io/docs/reference/kubectl/jsonpath/)
- [Exam instructions for CKA and CKAD](https://docs.linuxfoundation.org/tc-docs/certification/tips-cka-and-ckad)
