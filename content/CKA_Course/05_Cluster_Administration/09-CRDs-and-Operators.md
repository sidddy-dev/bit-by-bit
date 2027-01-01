---
title: "CRDs and operators"
date: 2027-01-01
tags: cka, kubernetes, crd, operator, custom-resources
---

Kubernetes knows what a Deployment is. It does not know what a PostgreSQL cluster is, but you can teach it. A **custom resource** adds a new kind of object, and an **operator** is the program that makes that object do something.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: understand CRDs, and install and configure operators.

## Three words

| Word | Meaning | Compare with |
|---|---|---|
| **CRD**, CustomResourceDefinition | Defines a new kind | The idea of "Deployment" |
| **Custom resource**, or CR | One object of that kind | One deployment called `web` |
| **Operator** | A controller that watches those objects and acts | The Deployment controller |

A CRD alone only gives you a new sort of record to store. Without its operator, nothing happens when you create one. That is the same relationship as [Ingress and its controller](../03_Services_and_Networking/04-Ingress.md).

## Lab 1: define a kind

```bash
kubectl apply -f - <<'EOF'
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: backups.lab.example.com
spec:
  group: lab.example.com
  scope: Namespaced
  names:
    kind: Backup
    plural: backups
    singular: backup
    shortNames: [bk]
  versions:
  - name: v1
    served: true
    storage: true
    schema:
      openAPIV3Schema:
        type: object
        properties:
          spec:
            type: object
            required: [schedule]
            properties:
              schedule:
                type: string
                description: When to run, in cron format
              keep:
                type: integer
                minimum: 1
                default: 7
    additionalPrinterColumns:
    - {name: Schedule, type: string, jsonPath: .spec.schedule}
    - {name: Keep, type: integer, jsonPath: .spec.keep}
EOF
kubectl wait --for=condition=Established crd/backups.lab.example.com --timeout=30s
sleep 10
kubectl api-resources --api-group=lab.example.com
kubectl explain backup.spec
```

The CRD's name must be the plural name, a dot and the group. Now use it:

```bash
kubectl apply -f - <<'EOF'
apiVersion: lab.example.com/v1
kind: Backup
metadata: {name: nightly}
spec: {schedule: "0 2 * * *"}
EOF
kubectl get bk
kubectl apply -f - <<'EOF' || true
apiVersion: lab.example.com/v1
kind: Backup
metadata: {name: wrong}
spec: {keep: 0}
EOF
```

`keep` was filled in with 7. The second object is refused, because the schema checks it. And no backup will ever run, because no operator is watching.

New kinds work with [RBAC](01-RBAC-and-ServiceAccounts.md) as usual, with `apiGroups: ["lab.example.com"]` and `resources: ["backups"]`.

```bash
kubectl delete crd backups.lab.example.com
```

**Deleting a CRD deletes every object of that kind.** In production that can remove whole databases. Look with `kubectl get KIND -A` first.

## Lab 2: install and use an operator

cert-manager is a well-known operator that issues certificates. The method is the same for any operator: install, find its kinds, create an object, watch the result.

```bash
helm upgrade --install cert-manager oci://quay.io/jetstack/charts/cert-manager --version v1.22.0 \
  --namespace cert-manager --create-namespace --set crds.enabled=true --set startupapicheck.enabled=false >/dev/null
kubectl -n cert-manager wait --for=condition=Available deployment --all --timeout=300s
kubectl -n cert-manager get pods
kubectl get crds | grep cert-manager
```

`kubectl wait` replaces Helm's own `--wait` here. In this course's test runs, Helm v4.2.1 with `--wait` hung on this chart, past its own timeout, although all its pods were ready. If a Helm command seems stuck, look at the pods from a second terminal before you decide that something is broken.

Ask it for a self-signed certificate. The loop repeats until the operator's webhook is ready to answer. Until then you see `failed calling webhook ... certificate signed by unknown authority`, which took up to 90 seconds to clear in the test runs, although every pod was already `Running`:

```bash
kubectl create namespace certs
cat > /tmp/cert.yaml <<'EOF'
apiVersion: cert-manager.io/v1
kind: Issuer
metadata: {name: selfsigned}
spec:
  selfSigned: {}
---
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: web}
spec:
  secretName: web-tls
  dnsNames: [web.example.com]
  issuerRef: {name: selfsigned, kind: Issuer}
EOF
until kubectl -n certs apply -f /tmp/cert.yaml; do sleep 10; done
kubectl -n certs wait --for=condition=Ready certificate/web --timeout=60s
kubectl -n certs get certificate,secret
```

You wrote a `Certificate` and the operator produced a Secret. That is the operator pattern: you state the wish, and the program does the steps a person used to do.

### Questions a task may ask

"List all CRDs of this operator, and save the documentation of one field":

```bash
kubectl get crds -o name | grep cert-manager.io > /tmp/crds.txt
cat /tmp/crds.txt
kubectl explain certificate.spec.subject > /tmp/subject.txt
head -12 /tmp/subject.txt
```

`kubectl explain` works for custom kinds just as for built-in ones.

### Clean up

```bash
kubectl delete namespace certs --timeout=120s
helm uninstall cert-manager -n cert-manager
kubectl delete namespace cert-manager --timeout=120s
kubectl get crds -o name | grep cert-manager.io | xargs kubectl delete
rm -f /tmp/crds.txt /tmp/subject.txt /tmp/cert.yaml
```

`helm uninstall` deliberately leaves these CRDs, so that your certificates are not lost by accident.

## Ways to install an operator

| Way | Look for |
|---|---|
| One manifest | `kubectl apply -f https://.../install.yaml`; add `--server-side` if the CRDs are large |
| Helm chart | A value that controls CRDs |
| Operator Lifecycle Manager | A catalogue of operators, common on OpenShift |

Order matters: CRDs first, then the operator, then your custom resources.

## When an operator does nothing

1. Is its pod running? `kubectl get pods -A | grep NAME`.
2. What do its logs say? `kubectl logs -n NS deploy/NAME`.
3. What does your object's status say? `kubectl describe KIND NAME`.
4. Does its ServiceAccount have enough rights? Look for `forbidden` in the logs.
5. Does it watch your namespace? Some watch only their own.

| Message | Cause |
|---|---|
| `no matches for kind "X" in version "Y"` | The CRD is missing, or has another version |
| `unknown field "spec.x"` | A typing error; check `kubectl explain` |
| `failed calling webhook` | The operator's webhook pod is down, so creates are refused |
| Object stuck in `Terminating` | Its **finalizer** waits for the operator, which is gone. Bring the operator back rather than removing the finalizer |

## Check yourself

1. You created a custom resource and nothing happened. Why?
2. What happens to the objects when you delete a CRD?
3. How do you see the fields of a custom kind?

Answers: no operator is running for it, or it cannot act; they are all deleted; `kubectl explain KIND.spec`.

Next: [a method for troubleshooting](../06_Troubleshooting/01-A-Method-and-Broken-Applications.md).

## Further reading

- [Custom resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/)
- [Create a CustomResourceDefinition](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/)
- [Operator pattern](https://kubernetes.io/docs/concepts/extend-kubernetes/operator/)
- [Custom resources, controllers and operators](../../Kubernetes/Operators/Custom-Resources-Controllers-and-Operators.md) in this notebook
