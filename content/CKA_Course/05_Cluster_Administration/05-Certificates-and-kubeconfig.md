---
title: "Certificates and kubeconfig"
date: 2027-01-01
tags: cka, kubernetes, certificates, kubeconfig, csr, security
---

One year after a cluster was built, `kubectl` suddenly says `certificate has expired`. Nobody changed anything. That is exactly the problem: nobody renewed anything either.

Every part of Kubernetes proves its identity with a certificate. This lesson shows where they are, how to renew them, how to give a person access, and how to read a kubeconfig file.

Exam domain: Cluster Architecture, Installation and Configuration, 25%, and Troubleshooting, 30%.

## A short reminder

A **certificate** says "this public key belongs to this name", signed by a **certificate authority** (CA). Whoever trusts the CA trusts the certificate. The matching **private key** stays secret.

Kubernetes checks in both directions: the server shows a certificate to the client, and the client shows one to the server.

## The files

```bash
docker exec cka-control-plane sh -c 'ls /etc/kubernetes/pki /etc/kubernetes/pki/etcd /etc/kubernetes/*.conf'
```

| File in `/etc/kubernetes/pki` | Purpose |
|---|---|
| `ca.crt`, `ca.key` | The cluster's CA. The key can create any identity; guard it |
| `apiserver.crt` | What the API server shows to clients |
| `apiserver-kubelet-client.crt` | What the API server shows to kubelets |
| `apiserver-etcd-client.crt` | What the API server shows to etcd |
| `etcd/ca.crt`, `etcd/server.crt` | etcd has its own CA |
| `front-proxy-ca.crt` | For extra API servers, such as the metrics server |
| `sa.key`, `sa.pub` | Signs ServiceAccount tokens; not a certificate |

The kubelet's client certificate is on each node, in `/var/lib/kubelet/pki`, and renews itself.

### Read one

```bash
docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver.crt -noout -subject -issuer -dates
docker exec cka-control-plane openssl x509 -in /etc/kubernetes/pki/apiserver.crt -noout -ext subjectAltName
```

The **subject alternative names** are the names and addresses the certificate is valid for. "certificate is valid for 10.96.0.1, not 203.0.113.5" means you are using an address that is not on this list.

## Expiry and renewal

By default CAs last ten years and other certificates one year. `kubeadm upgrade` renews them, so clusters that are upgraded regularly never notice.

```bash
docker exec cka-control-plane kubeadm certs check-expiration
```

To renew by hand, on every control plane node:

```sh
kubeadm certs renew all
```

Then restart the control plane pods, because not every component reads new files by itself. They are static pods, so move the files out and back:

```sh
mkdir -p /root/m && mv /etc/kubernetes/manifests/*.yaml /root/m/
sleep 30
mv /root/m/*.yaml /etc/kubernetes/manifests/
```

`admin.conf` contains a certificate too and was renewed as well. Copy it to `~/.kube/config` again, or your `kubectl` keeps using the old one.

## Giving a person access

There are three parts: a key, a certificate signed by the cluster, and [RBAC](01-RBAC-and-ServiceAccounts.md).

### Step 1: a key and a request

A **certificate signing request** (CSR) asks a CA for a certificate. The common name becomes the user name, and the organisation the group:

```bash
openssl genrsa -out /tmp/asha.key 2048 2>/dev/null
openssl req -new -key /tmp/asha.key -out /tmp/asha.csr -subj '/CN=asha/O=developers'
```

### Step 2: let the cluster sign it

```bash
REQ=$(base64 < /tmp/asha.csr | tr -d '\n')
kubectl apply -f - <<EOF
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata:
  name: asha
spec:
  request: $REQ
  signerName: kubernetes.io/kube-apiserver-client
  expirationSeconds: 86400
  usages: [client auth]
EOF
kubectl get csr asha
kubectl certificate approve asha
sleep 2
kubectl get csr asha -o jsonpath='{.status.certificate}' | base64 -d > /tmp/asha.crt
openssl x509 -in /tmp/asha.crt -noout -subject -dates
```

The request must be base64 on a single line, which is why `tr` is there. Use `kubectl certificate deny` to refuse one.

### Step 3: permissions and a kubeconfig

```bash
kubectl create namespace dev
kubectl -n dev create rolebinding developers --clusterrole=edit --group=developers
SERVER=$(kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.server}')
kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' | base64 -d > /tmp/ca.crt
K=/tmp/asha.kubeconfig
kubectl config --kubeconfig=$K set-cluster cka --server="$SERVER" --certificate-authority=/tmp/ca.crt --embed-certs=true
kubectl config --kubeconfig=$K set-credentials asha --client-certificate=/tmp/asha.crt --client-key=/tmp/asha.key --embed-certs=true
kubectl config --kubeconfig=$K set-context asha@cka --cluster=cka --user=asha --namespace=dev
kubectl config --kubeconfig=$K use-context asha@cka
kubectl --kubeconfig=$K auth whoami
kubectl --kubeconfig=$K create deployment hello --image=nginx:1.29
kubectl --kubeconfig=$K get pods -n default || true
```

`auth whoami` shows the user and groups that the API server sees. The deployment works through the **group**, and `default` is refused.

There is no way to cancel a client certificate early. That is why short lifetimes are good, and why companies normally use single sign-on for people.

### Clean up

```bash
kubectl delete namespace dev --timeout=120s
kubectl delete csr asha
rm -f /tmp/asha.* /tmp/ca.crt
```

## Reading a kubeconfig

Three lists and one pointer:

```yaml
apiVersion: v1
kind: Config
clusters:
- name: cka
  cluster:
    server: https://10.0.0.10:6443
    certificate-authority-data: BASE64
users:
- name: asha
  user:
    client-certificate-data: BASE64
    client-key-data: BASE64
contexts:
- name: asha@cka
  context: {cluster: cka, user: asha, namespace: dev}
current-context: asha@cka
```

A **context** joins a cluster, a user and a default namespace.

```bash
kubectl config get-contexts
kubectl config current-context
kubectl config view --minify
```

`kubectl` looks for its file in this order: the `--kubeconfig` option, the `KUBECONFIG` variable, then `~/.kube/config`.

Tasks may ask you to extract something, such as all context names or a user's certificate. Use `kubectl config get-contexts -o name`, or `kubectl config view --raw -o jsonpath='{.users[?(@.name=="asha")].user.client-certificate-data}' | base64 -d`. Without `--raw`, secret values are replaced by `DATA+OMITTED`.

## Troubleshooting

| Message | Meaning |
|---|---|
| `connection refused` | Wrong port, or the API server is down |
| `no route to host` or a timeout | Wrong address, or a firewall |
| `x509: certificate has expired or is not yet valid` | Expired, or the clock is wrong |
| `x509: certificate signed by unknown authority` | The CA in your kubeconfig is not this cluster's |
| `x509: certificate is valid for ..., not ...` | The address is missing from the certificate's names |
| `You must be logged in to the server (Unauthorized)` | The client certificate or token is not accepted |
| `Forbidden` | The identity is fine; it lacks RBAC rights |

The first four happen before Kubernetes knows who you are. The last two come after.

## Check yourself

1. Which field of a certificate becomes the user name, and which the group?
2. You renewed all certificates and `kubectl` still says expired. Why?
3. Where is the list of addresses the API server's certificate is valid for?

Answers: CN is the user and O is the group; `~/.kube/config` still has the old one, so copy `admin.conf` again; in its subject alternative names, shown by `openssl x509 -noout -ext subjectAltName`.

Next: [highly available control planes](06-Highly-Available-Control-Planes.md).

## Further reading

- [Certificate management with kubeadm](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/)
- [PKI certificates and requirements](https://kubernetes.io/docs/setup/best-practices/certificates/)
- [Issue a certificate for a user](https://kubernetes.io/docs/tasks/tls/certificate-issue-client-csr/)
- [Organising cluster access with kubeconfig files](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
