---
title: "RBAC and ServiceAccounts"
date: 2027-01-01
tags: cka, kubernetes, rbac, serviceaccount, security
---

A build system should be able to update one deployment, not read every password in the cluster. **Role-based access control** (RBAC) is how you say exactly that.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: manage role based access control.

## Four objects

| Object | Says | Scope |
|---|---|---|
| `Role` | What may be done | One namespace |
| `ClusterRole` | What may be done | Whole cluster, or reusable |
| `RoleBinding` | Who gets it | One namespace |
| `ClusterRoleBinding` | Who gets it | Whole cluster |

A role lists **permissions**. A binding connects a role to a **subject**: a user, a group or a ServiceAccount.

RBAC only allows. There is no deny rule, and anything not allowed is refused.

### The combinations

| Role type | Binding type | Result |
|---|---|---|
| Role | RoleBinding | Rights in that namespace |
| ClusterRole | RoleBinding | The ClusterRole's rights, but only in that namespace |
| ClusterRole | ClusterRoleBinding | Rights everywhere, including on objects outside namespaces |
| Role | ClusterRoleBinding | Not possible |

The second row is worth remembering. It lets you write one role and reuse it in many namespaces.

## A rule has three parts

```yaml
rules:
- apiGroups: ["apps"]
  resources: ["deployments", "deployments/scale"]
  verbs: ["get", "list", "watch", "update", "patch"]
```

- **apiGroups**: `""` is the core group, with pods, services, configmaps, secrets and nodes. Deployments are in `apps`. Find any with `kubectl api-resources`.
- **resources**: always plural. Some have parts of their own, such as `pods/log` and `pods/exec`.
- **verbs**: `get`, `list`, `watch`, `create`, `update`, `patch`, `delete`, `deletecollection`.

You can add `resourceNames` to limit a rule to named objects. That does not work for `create`, because the name is not known yet at that point.

## Users, groups and ServiceAccounts

Kubernetes has no user objects. A person is whoever a certificate or token says: with a client certificate, the common name (CN) is the user and the organisation (O) is the group. [Certificates](05-Certificates-and-kubeconfig.md) shows how to make one.

A **ServiceAccount** is an identity for programs and is a real object in a namespace. Its full name is `system:serviceaccount:NAMESPACE:NAME`. Every pod runs as one, `default` unless you choose.

## Hands-on lab

### Step 1: a role for a program

```bash
kubectl create namespace rbac
kubectl -n rbac create serviceaccount deployer
kubectl -n rbac create role deploy-editor --verb=get,list,watch,update,patch --resource=deployments.apps
kubectl -n rbac create rolebinding deployer --role=deploy-editor --serviceaccount=rbac:deployer
kubectl -n rbac get role deploy-editor -o yaml | sed -n '/^rules:/,$p'
```

`--serviceaccount` needs `namespace:name`. Forgetting the namespace is the usual typing error.

### Step 2: prove it

```bash
SA=system:serviceaccount:rbac:deployer
kubectl auth can-i update deployments -n rbac --as=$SA
kubectl auth can-i delete deployments -n rbac --as=$SA || true
kubectl auth can-i get secrets -n rbac --as=$SA || true
kubectl auth can-i list deployments -n default --as=$SA || true
kubectl auth can-i --list -n rbac --as=$SA | head -8
```

`yes`, `no`, `no`, `no`. Always test one thing that should work and one that should not.

### Step 3: the same from inside a pod

```bash
kubectl -n rbac create role pod-reader --verb=get,list --resource=pods
kubectl -n rbac create rolebinding deployer-pods --role=pod-reader --serviceaccount=rbac:deployer
kubectl -n rbac apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: caller}
spec:
  serviceAccountName: deployer
  containers:
  - name: c
    image: curlimages/curl:8.17.0
    command: [sleep, "3600"]
EOF
kubectl -n rbac wait --for=condition=Ready pod/caller --timeout=120s
cat > /tmp/call.sh <<'EOF'
D=/var/run/secrets/kubernetes.io/serviceaccount
for r in pods secrets; do
  curl -s -o /dev/null -w "$r %{http_code}\n" --cacert $D/ca.crt -H "Authorization: Bearer $(cat $D/token)" https://kubernetes.default.svc/api/v1/namespaces/rbac/$r
done
EOF
kubectl -n rbac exec -i caller -- sh < /tmp/call.sh
```

`pods 200` and `secrets 403`. Kubernetes mounts a short-lived token into the pod. If a pod does not need the API, set `automountServiceAccountToken: false`.

### Step 4: a user across the cluster

```bash
kubectl create clusterrole node-reader --verb=get,list,watch --resource=nodes
kubectl create clusterrolebinding asha-nodes --clusterrole=node-reader --user=asha
kubectl auth can-i list nodes --as=asha
kubectl -n rbac create rolebinding asha-view --clusterrole=view --user=asha
kubectl auth can-i list pods -n rbac --as=asha
kubectl auth can-i list pods -n default --as=asha || true
```

`view`, `edit`, `admin` and `cluster-admin` are ready-made ClusterRoles. `view` cannot read Secrets.

Nodes are outside namespaces, so a RoleBinding could never grant access to them.

### Clean up

```bash
kubectl delete namespace rbac --timeout=120s
kubectl delete clusterrolebinding asha-nodes
kubectl delete clusterrole node-reader
rm -f /tmp/call.sh
```

## Reading a refusal

```text
Error from server (Forbidden): pods is forbidden: User "system:serviceaccount:rbac:deployer"
cannot list resource "pods" in API group "" in the namespace "default"
```

Everything you need is there: who, which verb, which resource, which API group and which namespace. Turn it straight into a role.

## Finding who has what

```sh
kubectl get rolebindings,clusterrolebindings -A -o wide | grep deployer
kubectl describe clusterrole view
```

## Common mistakes

| Mistake | Result |
|---|---|
| Deployments with `apiGroups: [""]` | Refused; they are in `apps` |
| Role in one namespace, binding in another | The binding cannot find it |
| Editing `roleRef` in a binding | Not allowed; delete and recreate the binding |
| Giving `list` on Secrets but not `get` | `list` also returns their contents |
| Using `*` to make it work | Works, and fails any task that asks for least privilege |

A user also cannot grant rights they do not hold themselves. That blocks a quiet way to gain power.

## Exam-style practice

1. ServiceAccount `cicd` in a new namespace `app-team` must be able to create Deployments, StatefulSets and DaemonSets, in that namespace only, using a ClusterRole named `deploy-create`.

One solution:

```bash
kubectl create namespace app-team
kubectl -n app-team create serviceaccount cicd
kubectl create clusterrole deploy-create --verb=create --resource=deployments,statefulsets,daemonsets
kubectl -n app-team create rolebinding cicd --clusterrole=deploy-create --serviceaccount=app-team:cicd
kubectl auth can-i create daemonsets -n app-team --as=system:serviceaccount:app-team:cicd
kubectl auth can-i create daemonsets -n default --as=system:serviceaccount:app-team:cicd || true
kubectl delete namespace app-team --timeout=120s
kubectl delete clusterrole deploy-create
```

The word "only" in "in that namespace only" tells you to use a RoleBinding.

## Check yourself

1. A ClusterRole is bound with a RoleBinding. Where do the rights apply?
2. How do you test another identity's rights?
3. Which API group are pods in?

Answers: only in the binding's namespace; `kubectl auth can-i VERB RESOURCE --as=...`; the core group, written `""`.

Next: [installing a cluster with kubeadm](02-Installing-a-Cluster-with-kubeadm.md).

## Further reading

- [Using RBAC authorisation](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [ServiceAccounts](https://kubernetes.io/docs/concepts/security/service-accounts/)
- [Authentication, RBAC, pod security and admission](../../Kubernetes/Security/Authentication-RBAC-Pod-Security-and-Admission.md) in this notebook
