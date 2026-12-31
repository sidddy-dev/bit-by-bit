---
title: "FailedMount with no basic auth credentials after changing the ECR hostname"
date: 2026-12-31
tags: kubernetes, aws, ecr, csi, troubleshooting, interview
---

Your cluster on AWS mounts application code into pods as volumes. A CSI driver pulls that code from container images in ECR. You switch the image addresses from `*.dkr.ecr.*.amazonaws.com` to the dual-stack `*.dkr-ecr.*.on.aws` form, and pods stop becoming ready with `FailedMount: unable to pull image`, ending in `no basic auth credentials`. What do you check?

[Dual stack](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md) means a name can be reached over both IPv4 and IPv6, the old and new kinds of IP address. Here it matters because the hostname itself changes.

The short answer: find out who pulls the image and which login rules that component uses. A login is only fetched for hostnames that match a list of patterns. The driver can have its own copy of that list, so the nodes may know the new hostname while the driver does not. Add the new patterns to every copy, check that the login plugin is new enough, restart and retest with a pull that really happens.

## Why it matters

Changing a registry hostname looks like a find and replace. It is really a change to authentication, network path and every rule that matches image names. Interviewers like this question because the obvious suspects, IAM and the nodes, can both be fine.

It builds on [ECS, Fargate, EKS and ECR](../../AWS/Containers/EKS-ECS-Fargate-and-ECR.md), [container runtimes and CRI](../../DevOps/Containers/Container-Runtimes-runc-containerd-and-CRI.md), [volumes and CSI](../Volumes/Persistent-Volumes-Storage-Classes-and-CSI.md) and the [Kubernetes troubleshooting playbook](Troubleshooting-Playbook.md).

## The pieces involved

A **puller** is whatever downloads an image from the registry. ECR is private, so a puller needs a temporary password first.

A **pattern list** tells a puller when to get that password. It is a list of registry addresses, where `*` stands for one part of the address. It says: if the image address looks like one of these, get a password before pulling.

There are two pullers, and each reads its own file:

| Puller | What it pulls | Which list it reads |
|---|---|---|
| kubelet, the Kubernetes agent on each node | Container images | A configuration file on the node |
| CSI driver | Images mounted as volumes, which here hold your code | Its own file, here written by an init container |

Think of two security guards at two doors, each holding their own copy of a guest list. Adding a name to one copy does not add it to the other.

```mermaid
flowchart TD
    P["Pod"] --> Q{"What needs the image?"}
    Q -->|"A container"| K["kubelet<br/>node's pattern list"]
    Q -->|"A CSI volume"| D["CSI driver<br/>its own pattern list"]
    K -->|"hostname matches"| H["Credential provider plugin"]
    D -->|"hostname matches"| H
    H -->|"GetAuthorizationToken"| E["ECR"]
    K -->|"pull, with login"| C["containerd"]
    D -->|"pull, with login"| C
    C --> E
```

- **containerd**, the container runtime, downloads images. It takes instructions through the **CRI**, the Container Runtime Interface, and the caller supplies the login.
- A **credential provider** is a small program that fetches a registry login. For ECR it is `ecr-credential-provider`.
- **`matchImages`** is the list of hostname patterns that decides when to run it.
- A **CSI driver** plugs extra volume types into Kubernetes. Some mount a container image as a volume. They pull it themselves, so they must get the login themselves.

Suppose the node's list was updated for the new form and the driver's was not:

```text
Node's list, read by the kubelet:
  *.dkr.ecr.*.amazonaws.com       old form
  *.dkr-ecr.*.on.aws              new form

Driver's list, read by the CSI driver:
  *.dkr.ecr.*.amazonaws.com       old form only
```

Now both are asked for `123456789012.dkr-ecr.us-east-1.on.aws/app/code:v1`:

| Puller | Matches its list? | What happens |
|---|---|---|
| kubelet | Yes | It gets a password and the pull works |
| CSI driver | No | It gets no password and fails with `no basic auth credentials` |

A driver does not always have a separate list. It can be set to read the node's file, and then there is only one to update.

ECR has [two hostname forms](https://docs.aws.amazon.com/AmazonECR/latest/userguide/ecr-requests.html). The dual-stack one works over IPv4 and IPv6:

| Form | Hostname |
|---|---|
| IPv4 | `<account>.dkr.ecr.<region>.amazonaws.com` |
| Dual-stack | `<account>.dkr-ecr.<region>.on.aws` |
| Dual-stack, FIPS | `<account>.dkr-ecr-fips.<region>.on.aws` |

FIPS endpoints use cryptography validated to a US government standard. Note the change from `dkr.ecr` to `dkr-ecr`. It is not only a new suffix.

## How it works

### How a login is chosen

The kubelet compares the image with each [`matchImages` pattern](https://kubernetes.io/docs/tasks/administer-cluster/kubelet-credential-provider/). Each `*` covers one part of the domain between dots, and the number of parts must be the same. A pattern for `dkr.ecr...amazonaws.com` can never match a `dkr-ecr...on.aws` name.

No match is not an error. The plugin is not run, and the pull goes ahead without a login. ECR asks for one, containerd has none, and it reports [`no basic auth credentials`](https://github.com/containerd/containerd/blob/main/core/remotes/docker/authorizer.go). The message is written by the client, not by ECR or IAM.

### What the message does and does not prove

It proves that no login was sent. It does not prove that IAM is fine.

If the plugin runs and fails, for example because the role may not call `ecr:GetAuthorizationToken`, the kubelet logs the failure and pulls without a login. The pod event shows the same words. Only the logs of the component that called the plugin tell the two cases apart.

| Error in the event | Meaning | Look at |
|---|---|---|
| `no basic auth credentials` | No login was sent | Patterns, plugin present, plugin failures |
| `403 Forbidden` or `not authorized to perform` | A login was sent and refused | IAM and repository policy |
| `not found` | Wrong repository or tag | The image reference, replication |
| `no such host` or `i/o timeout` | The registry was not reached | DNS, routes, endpoints |

### Investigate

**1. Read the whole event.**

```bash
kubectl describe pod <pod> -n <namespace>
```

`FailedMount` rather than `ErrImagePull` is your first clue: a volume failed, so the volume's driver did the pull.

**2. Change one thing.** Try the same repository and tag with the old hostname. If only the new one fails, a missing image and most IAM mistakes become unlikely.

**3. Find the puller and read its logs.**

```bash
kubectl get pod <pod> -n <namespace> -o jsonpath='{.spec.volumes[*].csi.driver}{"\n"}'
kubectl get daemonset -A | grep -i <driver-name>
kubectl logs -n <driver-namespace> <driver-pod-on-the-same-node> -c <container> --since=10m
```

A CSI driver runs on each node, so read the pod on the node where your pod was scheduled.

**4. Read the driver's configuration.** In its DaemonSet, look for a credential provider flag, init containers, ConfigMaps and host paths. Then read the file the process actually uses:

```bash
kubectl get daemonset <driver> -n <driver-namespace> -o yaml
kubectl exec -n <driver-namespace> <driver-pod> -c <container> -- cat <config-path>
```

**5. Compare it with the node's copy.** On EKS's Amazon Linux images it is in `/etc/eks/image-credential-provider/`, and the current [node bootstrap code](https://github.com/awslabs/amazon-eks-ami/blob/main/nodeadm/internal/kubelet/image-credential-provider.go) already includes the dual-stack patterns.

```bash
kubectl debug node/<node> -it --profile=sysadmin --image=busybox:1.37
# then, inside the debug pod
cat /host/etc/eks/image-credential-provider/config.json
```

This creates a debug pod on the node. Delete it when you finish.

Do not assume that every driver matches patterns as the kubelet does. The open-source [container-image-csi-driver](https://github.com/warm-metal/container-image-csi-driver), used in the lab below, has [its own matcher](https://github.com/warm-metal/container-image-csi-driver/blob/v2.1.15/pkg/secret/plugin.go) where `*` can span dots.

**6. Check the plugin's version.** Releases of [`ecr-credential-provider`](https://github.com/kubernetes/cloud-provider-aws/tree/master/cmd/ecr-credential-provider) understand the `dkr-ecr` form from these versions:

| Release line | First version that reads `dkr-ecr` hostnames |
|---|---|
| 1.29 | 1.29.8 |
| 1.30 | 1.30.7 |
| 1.31 | 1.31.5 |
| 1.32 and later | 1.32.0 |

An older one, such as 1.30.0, cannot read the region from the new name and falls back to the default region. That can work by accident when the registry is in the same region, and fail when it is not. A driver that ships or copies its own binary needs this check too.

**7. Then check the rest.**

- DNS and route: does the new name resolve, and does traffic go where you expect? If you use private VPC endpoints, they must [support dual-stack](https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html). Image layers come from S3, so S3 needs a matching endpoint.
- IAM and repository policies that filter by source address need [IPv6 ranges](https://docs.aws.amazon.com/AmazonECR/latest/userguide/ecr-requests.html#ecr-request-ipv6-access-iam) if you now connect over IPv6.

### Fix it

Add the dual-stack patterns to every copy of the list, and keep the old ones while both forms are in use:

```json
"matchImages": [
  "*.dkr.ecr.*.amazonaws.com",
  "*.dkr.ecr-fips.*.amazonaws.com",
  "*.dkr-ecr.*.on.aws",
  "*.dkr-ecr-fips.*.on.aws"
]
```

`dkr-ecr` and `dkr-ecr-fips` are different names, so you need both lines.

Change the source that writes the file: the chart, ConfigMap or init container script. An edit on the node is overwritten. Then restart the driver, because it may read the list only when it starts. The lab driver does.

```bash
kubectl rollout restart daemonset/<driver> -n <driver-namespace>
kubectl rollout status daemonset/<driver> -n <driver-namespace>
```

Verify with a tag that is not already on the node. Test a new node and an existing one.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Replace the nodes | Fix the list the driver reads | Its init container writes the old list again |
| "The node config is correct, so logins are fine" | Ask who pulls | A driver can have its own list |
| "No basic auth, so it is not IAM" | Read the plugin caller's logs | A failed plugin gives the same message |
| Add only `*.dkr-ecr.*.on.aws` | Add the FIPS pattern too | It is a different name |
| Change the patterns only | Check the plugin version | Old releases cannot read the region |
| Edit the file on the node | Change what writes it | The next restart undoes your edit |
| Retest with an image already pulled | Use a new tag or force a pull | A cached image needs no login |

## Hands-on lab

Goal: reproduce a node that pulls the new hostname while a CSI volume fails, fix it, and see two ways to be fooled.

You need Docker, `kind`, `kubectl`, `helm`, `openssl` and internet access. Nothing touches AWS. A local password-protected registry pretends to be ECR, using the documentation account number `123456789012`, and a short script stands in for the AWS plugin. The lab keeps its own kubeconfig, so your other clusters are untouched.

### Setup: a registry and a cluster

```bash
LAB=$(mktemp -d) && cd "$LAB" && mkdir certs auth node
export KUBECONFIG="$LAB/kubeconfig"
OLD=123456789012.dkr.ecr.us-east-1.amazonaws.com
NEW=123456789012.dkr-ecr.us-east-1.on.aws
NODE=pull-lab-control-plane

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=lab-registry \
  -addext "subjectAltName=DNS:$OLD,DNS:$NEW" \
  -keyout certs/tls.key -out certs/tls.crt 2>/dev/null
docker run --rm --entrypoint htpasswd httpd:2.4-alpine -Bbn AWS lab-password > auth/htpasswd

kind create cluster --name pull-lab --wait 120s

docker run -d --name lab-registry --network kind \
  -v "$LAB/certs:/certs:ro" -v "$LAB/auth:/auth:ro" \
  -e REGISTRY_HTTP_ADDR=0.0.0.0:443 \
  -e REGISTRY_HTTP_TLS_CERTIFICATE=/certs/tls.crt \
  -e REGISTRY_HTTP_TLS_KEY=/certs/tls.key \
  -e REGISTRY_AUTH=htpasswd -e REGISTRY_AUTH_HTPASSWD_REALM=lab \
  -e REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd registry:3
sleep 3

for tag in v1 kubelet; do
  docker run --rm --network kind quay.io/skopeo/stable:latest copy --dest-tls-verify=false \
    --dest-creds AWS:lab-password docker://docker.io/library/busybox:1.37 \
    docker://lab-registry:443/app/code:$tag
done
```

Keep the `:443`. A name with no dot or port is read as a Docker Hub repository.

### Setup: logins on the node

The kubelet gets both patterns. A second file, for the driver, has only the old one.

```bash
cat > node/config.json <<'EOF'
{"apiVersion":"kubelet.config.k8s.io/v1","kind":"CredentialProviderConfig","providers":[
 {"name":"lab-ecr-provider","apiVersion":"credentialprovider.kubelet.k8s.io/v1",
  "defaultCacheDuration":"1m",
  "matchImages":["*.dkr.ecr.*.amazonaws.com","*.dkr-ecr.*.on.aws"]}]}
EOF
sed 's/,"\*\.dkr-ecr\.\*\.on\.aws"//' node/config.json > node/old-config.json

cat > node/lab-ecr-provider <<'EOF'
#!/bin/sh
# Stands in for ecr-credential-provider and returns the lab registry's login
host=$(sed -n 's/.*"image" *: *"\([^/"]*\).*/\1/p')
printf '{"apiVersion":"credentialprovider.kubelet.k8s.io/v1","kind":"CredentialProviderResponse",'
printf '"cacheKeyType":"Registry","cacheDuration":"0s","auth":{"%s":{"username":"AWS","password":"lab-password"}}}\n' "$host"
EOF
chmod +x node/lab-ecr-provider

docker cp node/. $NODE:/etc/lab-provider
docker cp certs/tls.crt $NODE:/etc/lab-registry.crt
REG_IP=$(docker inspect -f '{{.NetworkSettings.Networks.kind.IPAddress}}' lab-registry)

docker exec -i $NODE bash -s "$REG_IP" "$OLD" "$NEW" <<'EOF'
echo "$1 $2 $3" >> /etc/hosts
for h in "$2" "$3"; do
  mkdir -p /etc/containerd/certs.d/$h
  printf 'server = "https://%s"\n[host."https://%s"]\n  ca = "/etc/lab-registry.crt"\n' $h $h \
    > /etc/containerd/certs.d/$h/hosts.toml
done
mkdir -p /etc/lab-driver
cp /etc/lab-provider/old-config.json /etc/lab-driver/config.json
sed -i 's|^KUBELET_EXTRA_ARGS=|&--image-credential-provider-config=/etc/lab-provider/config.json --image-credential-provider-bin-dir=/etc/lab-provider |' /etc/default/kubelet
systemctl restart containerd kubelet
EOF
kubectl wait --for=condition=Ready node/$NODE --timeout=120s
```

### Setup: the CSI driver

The chart expects the configuration file to exist on the node. The patch adds an init container that writes it from a ConfigMap, as a platform team might.

```bash
curl -sL https://github.com/warm-metal/container-image-csi-driver/archive/refs/tags/v2.1.15.tar.gz | tar xz
kubectl create configmap driver-credentials -n kube-system \
  --from-file=config.json=node/old-config.json

helm install lab-csi container-image-csi-driver-2.1.15/charts/warm-metal-csi-driver \
  -n kube-system --set fullnameOverride=lab-csi --set podMonitor.enabled=false \
  --set imageCredentialProvider.enabled=true \
  --set imageCredentialProvider.configPath=/etc/lab-driver/config.json \
  --set imageCredentialProvider.binDir=/etc/lab-provider

kubectl patch daemonset lab-csi-nodeplugin -n kube-system -p '{"spec":{"template":{"spec":{
  "initContainers":[{"name":"write-credential-config","image":"busybox:1.37",
    "command":["cp","/source/config.json","/target/config.json"],
    "volumeMounts":[{"name":"credential-source","mountPath":"/source"},
                    {"name":"driver-config-dir","mountPath":"/target"}]}],
  "volumes":[{"name":"credential-source","configMap":{"name":"driver-credentials"}},
             {"name":"driver-config-dir","hostPath":{"path":"/etc/lab-driver"}}]}}}}'
restart_driver() {
  kubectl rollout restart daemonset/lab-csi-nodeplugin -n kube-system
  kubectl rollout status daemonset/lab-csi-nodeplugin -n kube-system --timeout=180s
}
kubectl rollout status daemonset/lab-csi-nodeplugin -n kube-system --timeout=180s

codepod() {  # usage: codepod <pod name> <image for the volume> [pull always]
  kubectl apply -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: $1
spec:
  terminationGracePeriodSeconds: 0
  containers:
    - name: app
      image: busybox:1.37
      command: ["sleep", "3600"]
      volumeMounts:
        - {name: code, mountPath: /code}
  volumes:
    - name: code
      csi:
        driver: container-image.csi.k8s.io
        volumeAttributes:
          image: "$2"
          pullAlways: "${3:-false}"
EOF
}
```

### Step 1: the old hostname works

```bash
codepod old $OLD/app/code:v1
kubectl wait --for=condition=Ready pod/old --timeout=120s
```

### Step 2: the new hostname

```bash
codepod new $NEW/app/code:v1
kubectl run direct --image=$NEW/app/code:kubelet -- sleep 3600
sleep 30
kubectl get pods
kubectl describe pod new | sed -n '/^Events/,$p'
```

Expected: `direct` is running, so the kubelet can pull from the new hostname. `new` is stuck in `ContainerCreating` with `FailedMount` and `no basic auth credentials`.

### Step 3: investigate

```bash
kubectl logs -n kube-system daemonset/lab-csi-nodeplugin -c csi-plugin \
  | grep -E 'does not match|No credentials' | tail -3
docker exec $NODE cat /etc/lab-provider/config.json
docker exec $NODE cat /etc/lab-driver/config.json
kubectl get daemonset lab-csi-nodeplugin -n kube-system \
  -o jsonpath='{.spec.template.spec.initContainers[*].name}{"\n"}'
```

Expected: the driver says the plugin does not match the image. The two files differ, and an init container writes the driver's file.

### Step 4: the tempting fix

Copy the good file over the driver's file, then restart, as a node replacement would.

```bash
docker exec $NODE cp /etc/lab-provider/config.json /etc/lab-driver/config.json
restart_driver
docker exec $NODE cat /etc/lab-driver/config.json
```

Expected: the old list is back.

### Step 5: fix the source

```bash
set_driver_config() {
  kubectl create configmap driver-credentials -n kube-system \
    --from-file=config.json=$1 --dry-run=client -o yaml | kubectl replace -f -
  restart_driver
}
set_driver_config node/config.json
kubectl delete pod new
codepod new $NEW/app/code:v1
kubectl wait --for=condition=Ready pod/new --timeout=120s
```

### Break it: a cached image hides the fault

Put the old list back, then mount the image the kubelet already pulled.

```bash
set_driver_config node/old-config.json
codepod cached $NEW/app/code:kubelet
codepod forced $NEW/app/code:kubelet true
sleep 30
kubectl get pods cached forced
```

Expected: `cached` runs although the driver is broken. `forced` fails, because it has to contact the registry.

### Break it: a failing plugin looks the same

Make the plugin fail as it would without IAM permission, then let the kubelet pull.

```bash
docker exec -i $NODE tee /etc/lab-provider/lab-ecr-provider >/dev/null <<'EOF'
#!/bin/sh
echo "AccessDeniedException: not authorized to perform ecr:GetAuthorizationToken" >&2
exit 1
EOF
kubectl run denied --image=$NEW/app/code:kubelet --image-pull-policy=Always -- sleep 3600
sleep 20
kubectl describe pod denied | grep -m1 'no basic auth'
docker exec $NODE journalctl -u kubelet --since '-2min' | grep -m1 AccessDeniedException
```

Expected: the event says only `no basic auth credentials`. The kubelet log shows the plugin's `AccessDeniedException`, under `Failed to provide credentials for image` in the release tested.

### Clean up

```bash
kind delete cluster --name pull-lab
docker rm -f lab-registry
cd / && rm -rf "$LAB"
unset KUBECONFIG
```

## A practice scenario

A team tries the dual-stack ECR hostname in a test cluster, and a pod cannot mount its code volume. The node configuration already lists the new patterns, so replacing the nodes is suggested.

The clue is in the word `FailedMount`. The kubelet was not pulling this image. The CSI driver was, and its DaemonSet had its own list, written by an init container, with only the old patterns. New nodes would have run the same init container and written the same list.

The fix is to add the two dual-stack patterns where the init container gets them, restart the driver and pull something that is not cached. The lesson: configuration that is copied drifts, and you must find the copy that the failing process reads.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Containers pull, image volumes fail | Driver has its own list | Driver logs and its configuration |
| Both fail on the new name | Patterns missing everywhere | Node list |
| Patterns match, still no login | Plugin failed or binary missing | Caller's logs, plugin path, IAM |
| Works in one region, fails in another | Old plugin using the default region | Plugin version |
| Works on some nodes only | Cached image or unfinished rollout | Pull policy, driver pod age |
| Edit disappears | Something rewrites the file | Init containers, bootstrap, GitOps |
| Login fine, pull times out | Endpoint or route for the new name | DNS, VPC endpoints, S3 |

## At scale

**Change the order.** Add the patterns and upgrade plugins everywhere first. Both are safe while you still use the old name. Switch image addresses last, one cluster at a time.

**List everything that knows registry hostnames:**

- kubelet and image volume driver configurations
- admission policies that allow registries or require signatures. An allow list can block the new name, and a signature rule that matches only the old name may no longer apply to your images
- image update automation, CI builders and registry mirrors
- network egress rules, proxies and VPC endpoints

**Keep one source for the patterns**, and render each component's copy from it.

**Test what users need.** Run a canary on each node group that mounts a volume with `pullAlways` enabled, and alert on repeated `FailedMount` and image pull events.

**Question the extra component.** Kubernetes has a built-in [image volume](https://kubernetes.io/docs/tasks/configure-pod-container/image-volumes/), stable from 1.36, that the kubelet pulls. That leaves one login list. It is read-only, needs runtime support and may not have every feature of your driver.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What does `no basic auth credentials` tell you, and what does it not?
2. How does the kubelet get a login for ECR?

### Deeper

3. After switching to the dual-stack ECR hostname, pods fail with `FailedMount: unable to pull image`, ending in `no basic auth credentials`. What do you check, in order?
4. The node configuration has the new patterns. How can the pull still go out without a login?
5. Why would replacing the nodes not help?

### Senior and staff

6. Your retest passes. Why might you not trust it?
7. How would you migrate a fleet to the new hostname safely?
8. How would you remove this class of problem?

## Answer outlines

### 1. The message

The registry asked for a login and the client had none. Missing patterns, a missing plugin and a plugin that failed, including on IAM, all lead there.

### 2. Kubelet and ECR

It matches the image against `matchImages`, runs the provider plugin, which calls `GetAuthorizationToken` with the node's AWS identity, and passes the login to the runtime.

### 3. The failure

Read the event. Compare the old and new names for the same tag. Find who pulls, here the CSI driver. Read its logs and the list it actually uses, and compare with the node's. Check the plugin version. Then DNS, endpoints and policies. Fix at the source, restart and verify with an uncached image.

- Follow-up: which patterns? `*.dkr-ecr.*.on.aws` and `*.dkr-ecr-fips.*.on.aws`.
- Follow-up: the patterns are right and it still fails? Look for plugin errors and IAM, then the binary.

### 4. Correct node, failing pull

The node's list is only for the kubelet. Another caller, such as a driver, reads its own.

### 5. Replacing nodes

A new node starts a new driver pod, whose init container writes the same old list. Replacement resets node state, not the DaemonSet's configuration.

### 6. A passing retest

The image may be cached, the pod may have landed on a different node, or the driver may not have restarted. Check that a pull happened.

### 7. Migration

Inventory every component that matches hostnames. Prepare patterns, plugin versions, network and policies first. Canary with forced pulls, move cluster by cluster, keep the old form working for rollback.

### 8. Removing the class

One source for registry patterns, a canary that exercises real pulls, fewer components with private logins, and possibly the built-in image volume.

## Quick recall

- Ask who pulls the image before you ask why the login failed.
- No match means no login, and no error until the registry asks.
- A failed plugin and a missing pattern give the same pod event.
- Fix what writes the file, not the file.
- A cached image proves nothing about logins.

Review these after 1, 3, 7, 21 and 60 days:

1. Why does `*.dkr.ecr.*.amazonaws.com` not match a dual-stack name?
2. Which two patterns do you add?
3. Where else than the kubelet can a pattern list live?
4. How do you tell an IAM failure from a missing pattern?
5. How do you make sure a retest really pulls?

## Wrapping up and further reading

When logins work for one caller and not another, compare their configuration, not only their permissions. Run the lab through step 4 to see why new nodes would not have helped.

Further reading:

- [AWS: making requests to Amazon ECR, including dual-stack](https://docs.aws.amazon.com/AmazonECR/latest/userguide/ecr-requests.html)
- [AWS: Amazon ECR VPC endpoints](https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html)
- [Kubernetes: configure a kubelet image credential provider](https://kubernetes.io/docs/tasks/administer-cluster/kubelet-credential-provider/)
- [Kubernetes: use an image volume with a pod](https://kubernetes.io/docs/tasks/configure-pod-container/image-volumes/)
- [Source: the ECR credential provider](https://github.com/kubernetes/cloud-provider-aws/tree/master/cmd/ecr-credential-provider)
- [Source: containerd's registry authorizer](https://github.com/containerd/containerd/blob/main/core/remotes/docker/authorizer.go)
- [container-image-csi-driver](https://github.com/warm-metal/container-image-csi-driver)
