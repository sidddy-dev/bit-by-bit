---
title: "Helm and Kustomize"
date: 2027-01-01
tags: cka, kubernetes, helm, kustomize, packaging
---

Installing a real component may take thirty YAML files with your own settings in five of them. Copying and editing by hand works once. **Helm** and **Kustomize** are two answers to doing it repeatedly.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: use Helm and Kustomize to install cluster components.

## The difference

| | Helm | Kustomize |
|---|---|---|
| Idea | Templates filled with values | Plain YAML plus changes on top |
| Unit | A **chart**, often from the internet | A folder |
| Remembers installs | Yes, as **releases** you can roll back | No |
| Tool | `helm` | Built into `kubectl` |
| Good for | Installing other people's software | Small differences between your environments |

## Helm

- A **chart** is a package of templates and default values.
- A **repository** is a place to download charts.
- A **release** is one installation of a chart, with a name.
- **Values** are the settings you change.

### Lab

```bash
helm repo add traefik https://traefik.github.io/charts
helm repo update traefik
helm search repo traefik/traefik --versions | head -4
helm show values traefik/traefik --version 43.4.0 | grep -n -A6 '^deployment:'
```

Render without installing. This is also the answer to "save the chart's manifests to a file":

```bash
helm template demo traefik/traefik --version 43.4.0 --namespace demo --set deployment.replicas=2 > /tmp/demo.yaml
grep -c '^kind:' /tmp/demo.yaml
grep -E '^  replicas:' /tmp/demo.yaml
```

Make a tiny chart of your own, and see the whole life of a release:

```bash
rm -rf /tmp/site && helm create /tmp/site >/dev/null
helm lint /tmp/site
helm install site /tmp/site --namespace helm-lab --create-namespace --set replicaCount=1 --wait --timeout 3m >/dev/null
helm list -n helm-lab
helm upgrade site /tmp/site -n helm-lab --set replicaCount=3 --wait --timeout 3m >/dev/null
kubectl -n helm-lab get deployment
helm get values site -n helm-lab
helm history site -n helm-lab
helm rollback site 1 -n helm-lab --wait --timeout 3m
kubectl -n helm-lab get deployment
helm uninstall site -n helm-lab
kubectl delete namespace helm-lab --timeout=120s
```

Commands to know:

| You want | Command |
|---|---|
| Find charts in added repositories | `helm search repo NAME --versions` |
| See the settings | `helm show values CHART` |
| Install, or upgrade if present | `helm upgrade --install NAME CHART -n NS --create-namespace` |
| Set values | `--set key=value`, or `-f values.yaml` |
| Pin a version | `--version X.Y.Z` |
| See releases everywhere | `helm list -A` |
| See what was installed | `helm get manifest NAME -n NS` |

Three things that trip people:

- **Releases belong to a namespace.** `helm list` without `-n` or `-A` may show nothing.
- **An upgrade without your old values may drop them.** Pass them all again, or add `--reuse-values`.
- **CRDs.** A chart's `crds/` folder is installed the first time, but not upgraded or removed later. Some tasks ask you to skip CRDs: use `--skip-crds`, or the chart's own setting if it has one. Read `helm show values` to find out.

To check the difference between Helm 3 and Helm 4 on your host, run `helm version`. The commands above work in both.

## Kustomize

A **base** holds the common YAML. An **overlay** holds the changes for one environment.

```bash
rm -rf /tmp/app && mkdir -p /tmp/app/base /tmp/app/overlays/prod
cd /tmp/app/base
kubectl create deployment web --image=nginx:1.28 --dry-run=client -o yaml > deployment.yaml
kubectl create service clusterip web --tcp=80:80 --dry-run=client -o yaml > service.yaml
cat > kustomization.yaml <<'EOF'
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
- deployment.yaml
- service.yaml
EOF
cd ../overlays/prod
cat > kustomization.yaml <<'EOF'
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: prod
resources:
- ../../base
labels:
- pairs: {env: prod}
images:
- name: nginx
  newTag: "1.29"
replicas:
- name: web
  count: 3
configMapGenerator:
- name: settings
  literals:
  - MODE=production
patches:
- target: {kind: Deployment, name: web}
  patch: |-
    - op: add
      path: /spec/template/spec/containers/0/envFrom
      value:
      - configMapRef: {name: settings}
EOF
kubectl kustomize /tmp/app/overlays/prod
```

Read the output. The ConfigMap has a suffix, such as `settings-7g8c2kf6h9`, and the Deployment refers to that exact name. When the content changes, the name changes, so the pods are replaced automatically.

Apply and check:

```bash
kubectl create namespace prod
kubectl apply -k /tmp/app/overlays/prod
kubectl -n prod rollout status deployment web --timeout=120s
kubectl -n prod get deployment web -o jsonpath='{.spec.replicas} {.spec.template.spec.containers[0].image}{"\n"}'
kubectl -n prod exec deploy/web -- printenv MODE
kubectl diff -k /tmp/app/overlays/prod && echo "no difference"
```

`kubectl diff` compares the files with the cluster before you apply.

| Field in `kustomization.yaml` | Does |
|---|---|
| `resources` | Files, folders or addresses to include |
| `namespace`, `namePrefix`, `labels` | Applied to everything |
| `images`, `replicas` | Change these without a patch |
| `patches` | Change anything else |
| `configMapGenerator`, `secretGenerator` | Create them with a changing name |

`commonLabels`, `patchesStrategicMerge` and `bases` are older names. Use `labels`, `patches` and `resources`.

A resource that you remove from the files is **not** deleted from the cluster by `apply -k`. Delete it yourself.

## Clean up

```bash
kubectl delete namespace prod --timeout=120s
rm -rf /tmp/app /tmp/site /tmp/demo.yaml
```

## Troubleshooting

| Message | Cause |
|---|---|
| `cannot re-use a name that is still in use` | The release exists; use `upgrade --install` |
| `context deadline exceeded` with `--wait` | Pods are not ready; look at them, not at Helm |
| `invalid ownership metadata` | The object exists and does not belong to this release |
| `no matches for kind ... ensure CRDs are installed first` | Install the CRDs before the chart or the overlay |
| Values have no effect | Wrong key; compare with `helm show values` |

## Check yourself

1. How do you see a chart's YAML without installing it?
2. Which command applies a Kustomize folder?
3. Why does Kustomize add a suffix to a ConfigMap's name?

Answers: `helm template`; `kubectl apply -k FOLDER`; so that a change in content gives a new name and starts a rollout.

Next: [CNI, CSI and CRI](08-CNI-CSI-and-CRI.md).

## Further reading

- [Helm documentation](https://helm.sh/docs/), which is allowed during the exam
- [Kustomize in the Kubernetes docs](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
