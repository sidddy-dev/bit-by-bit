---
title: "ConfigMaps and Secrets"
date: 2027-01-01
tags: cka, kubernetes, configmap, secret, configuration
---

The same image should run in test and production. What differs is the settings: a log level, a database address, a password. Kubernetes keeps those outside the image, in ConfigMaps and Secrets.

Exam domain: Workloads and Scheduling, 15%. Competency: use ConfigMaps and Secrets to configure applications.

## The two objects

A **ConfigMap** holds plain settings. A **Secret** holds sensitive ones. They are used in almost the same way.

Secret values are encoded with base64, which is not encryption. Anyone who can read the Secret can read the password:

```sh
echo cGFzc3dvcmQ= | base64 -d
```

What protects a Secret is who may read it (RBAC) and whether etcd is encrypted on disk. See [ConfigMaps, Secrets and encryption at rest](../../Kubernetes/Security/ConfigMaps-Secrets-and-Encryption-at-Rest.md).

| Secret type | Used for |
|---|---|
| `Opaque` | Anything; the default, made with `create secret generic` |
| `kubernetes.io/tls` | A certificate and key, made with `create secret tls` |
| `kubernetes.io/dockerconfigjson` | Registry login, made with `create secret docker-registry` |

## Creating them

```bash
kubectl create namespace conf
kubectl -n conf create configmap app --from-literal=LOG_LEVEL=info --from-literal=COLOR=blue
printf 'server.port=8080\nserver.name=demo\n' > /tmp/app.properties
kubectl -n conf create configmap files --from-file=/tmp/app.properties
kubectl -n conf create secret generic db --from-literal=username=app --from-literal=password='S3cret!'
kubectl -n conf get configmap app files -o yaml | head -30
kubectl -n conf get secret db -o jsonpath='{.data.password}' | base64 -d; echo
```

- `--from-literal` makes one key per flag.
- `--from-file` makes one key named after the file, holding all of it. Use `--from-file=newname=path` to choose the key.
- `--from-env-file` makes one key for each `KEY=value` line of a file.

In a Secret's YAML, `data` needs base64 values, while `stringData` takes plain text and converts it. `stringData` is the safer one to type. If you must encode by hand, use `echo -n`, because a hidden newline inside a password is a miserable bug.

## Using them in a pod

There are three ways.

| Way | YAML | When the source changes |
|---|---|---|
| One variable | `env` with `valueFrom` | Not updated until the pod restarts |
| All keys as variables | `envFrom` | Not updated until the pod restarts |
| Files | `volumes` and `volumeMounts` | Updated after a delay, usually within a minute or two |

One pod showing all three:

```bash
kubectl -n conf apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: demo
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: [sleep, "3600"]
    env:
    - name: DB_PASSWORD
      valueFrom:
        secretKeyRef:
          name: db
          key: password
    envFrom:
    - configMapRef:
        name: app
    volumeMounts:
    - name: config
      mountPath: /etc/app
    - name: creds
      mountPath: /etc/creds
      readOnly: true
  volumes:
  - name: config
    configMap:
      name: files
  - name: creds
    secret:
      secretName: db
      defaultMode: 0400
EOF
kubectl -n conf wait --for=condition=Ready pod/demo --timeout=90s
kubectl -n conf exec demo -- sh -c 'env | grep -E "LOG_LEVEL|COLOR|DB_PASSWORD"'
kubectl -n conf exec demo -- cat /etc/app/app.properties
kubectl -n conf exec demo -- ls /etc/creds
```

Notice the small differences that cost marks: a volume uses `configMap.name` but `secret.secretName`.

### Mounting one file into a folder that already has files

Mounting a volume on a folder hides what the image put there. To add a single file, use `subPath`:

```yaml
    volumeMounts:
    - name: config
      mountPath: /etc/nginx/conf.d/extra.conf
      subPath: extra.conf
```

The cost is that a `subPath` file is never updated while the pod runs.

## Changing configuration

```bash
kubectl -n conf patch configmap app -p '{"data":{"COLOR":"green"}}'
kubectl -n conf exec demo -- sh -c 'echo $COLOR'
```

It still prints `blue`. Environment variables are fixed when the container starts. For a Deployment, run `kubectl rollout restart deployment NAME`.

### Immutable objects

Adding `immutable: true` to a ConfigMap or Secret stops all changes to its data. It guards against accidents and reduces load on the API server. It cannot be undone: to change one, delete it, create it again and restart the pods.

```bash
kubectl -n conf patch configmap app -p '{"immutable":true}'
kubectl -n conf patch configmap app -p '{"data":{"COLOR":"red"}}' || true
```

The second command is refused.

## When the reference is wrong

```bash
kubectl -n conf run broken --image=nginx:1.29 --overrides='{"spec":{"containers":[{"name":"broken","image":"nginx:1.29","envFrom":[{"configMapRef":{"name":"missing"}}]}]}}'
sleep 8
kubectl -n conf get pod broken
kubectl -n conf describe pod broken | tail -4
```

| Symptom | Cause |
|---|---|
| `CreateContainerConfigError` | A variable refers to a missing ConfigMap, Secret or key |
| Stuck in `ContainerCreating`, event `FailedMount` | A volume refers to a missing ConfigMap or Secret |
| Works, but the value is empty | The reference is marked `optional: true` |

Create the missing object and the pod recovers by itself. The object must be in the same namespace as the pod.

## Clean up

```bash
kubectl delete namespace conf --timeout=120s
rm -f /tmp/app.properties
```

## Exam-style practice

1. In namespace `cfg`, create a Secret `api` with key `token` and value `abc123`. Run a pod `client` from `nginx:1.29` that has the token both as the variable `API_TOKEN` and as the file `/etc/api/token`.

One solution:

```bash
kubectl create namespace cfg
kubectl -n cfg create secret generic api --from-literal=token=abc123
kubectl -n cfg apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: client
spec:
  containers:
  - name: client
    image: nginx:1.29
    env:
    - name: API_TOKEN
      valueFrom:
        secretKeyRef: {name: api, key: token}
    volumeMounts:
    - {name: api, mountPath: /etc/api, readOnly: true}
  volumes:
  - name: api
    secret: {secretName: api}
EOF
kubectl -n cfg wait --for=condition=Ready pod/client --timeout=90s
kubectl -n cfg exec client -- sh -c 'echo $API_TOKEN; cat /etc/api/token; echo'
kubectl delete namespace cfg --timeout=120s
```

## Check yourself

1. Is a Secret encrypted?
2. You changed a ConfigMap and the application still shows the old value. Name two reasons.
3. What does `CreateContainerConfigError` point to?

Answers: not by itself, only base64 encoded, unless encryption at rest is set up; it is used as an environment variable, or mounted with `subPath`, or the application reads the file only at start; a missing ConfigMap, Secret or key.

Next: [self-healing, probes and other controllers](03-Self-Healing-Probes-and-Other-Controllers.md).

## Further reading

- [Configure a pod to use a ConfigMap](https://kubernetes.io/docs/tasks/configure-pod-container/configure-pod-configmap/)
- [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
