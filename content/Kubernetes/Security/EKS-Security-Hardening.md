# EKS Hardening Checklist

We check one item at a time on your live cluster: understand it, check it, fix it, verify it. Tick an item once it is verified or you have accepted the risk.

## Access and exposure

- [ ] **1. API server endpoint:** private, or public only from known CIDRs
- [ ] **2. Cluster access:** access entries instead of `aws-auth`, few admins, a break-glass role
- [ ] **3. RBAC:** no unnecessary `cluster-admin` bindings or wildcard permissions
- [ ] **4. Pod AWS permissions:** one IAM role per workload (Pod Identity or IRSA)
- [ ] **5. Node IAM role:** minimum policies only
- [ ] **6. Instance metadata:** IMDSv2 required, hop limit 1

## Logging

- [ ] **7. Control plane logs:** at least `audit` and `authenticator`, with a retention period

## Workloads

- [ ] **8. Pod Security Standards:** `baseline` everywhere, `restricted` for application namespaces
- [ ] **9. Security context:** non-root, no privilege escalation, dropped capabilities, read-only filesystem
- [ ] **10. Service account tokens:** not mounted where unused
- [ ] **11. Resource requests and limits** on every workload

## Network

- [ ] **12. Network policies:** enforced, default deny, then explicit allows
- [ ] **13. Security groups and subnets:** private nodes, no unneeded inbound rules
- [ ] **14. Ingress and traffic:** only intended services exposed, TLS in place

## Data and secrets

- [ ] **15. Secrets:** stored and encrypted properly, read access restricted
- [ ] **16. Volumes:** EBS and EFS encrypted

## Images and nodes

- [ ] **17. Image scanning** and minimal base images
- [ ] **18. Admission control:** trusted registries, pinned or signed images
- [ ] **19. Nodes:** hardened and patched AMIs, SSM instead of SSH
- [ ] **20. Versions:** supported Kubernetes version, current add-ons

## Detection and recovery

- [ ] **21. GuardDuty** EKS Protection and Runtime Monitoring
- [ ] **22. CIS benchmark** run with `kube-bench`
- [ ] **23. Backup and incident response plan**, tested

---

## Instance metadata:** IMDSv2 required, hop limit 1
**Instance Metadata Service (IMDS)** is an address, `169.254.169.254`, that every EC2 instance can call to learn about itself. It also hands out temporary credentials for the instance's IAM role.

"Learn about itself": a freshly started server needs to know things like:
- What is my instance ID?
- Which region and zone am I in?
- What is my private IP?
- Which IAM role do I have?

From a terminal on an EC2 instance
```bash
TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 60")

curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/instance-id
```

### Why this matters for security.
It matters because IMDS also hands out the node's AWS credentials, not just facts like the instance ID. And it doesn't ask for a password: it trusts a request because it comes from the instance.

**What the node can do**    

Each EKS node has an IAM role. It typically allows things like pulling container images from your private registry (ECR) and managing pod networking. Teams sometimes add more, such as S3 or database access, and then every node has it.

How an attack could go
- Your app in a pod has a security bug.
- An attacker uses it to make the pod call `169.254.169.254`.
- IMDS replies with temporary keys for the node's role.
- The attacker copies those keys and uses them against your AWS account until they expire.

```
Attacker ──▶ buggy app in pod ──▶ IMDS ──▶ node's keys ──▶ your AWS account
```

## CIS benchmark** run with `kube-bench`

On EKS, AWS runs the control plane, so you can't inspect the API server or etcd. `kube-bench` covers the **worker node** checks (kubelet settings, file permissions, node config) and a list of **policy checks** (RBAC, network policies, secrets) that are mostly manual (WARN) and need a human to verify.

Two limits to know up front:
- **Fargate** nodes can't be scanned, and neither can **EKS Auto Mode** nodes, because you have no access to them
- It reads files on the node, so it assumes a standard layout. Bottlerocket and some custom AMIs can produce misleading FAILs.

Run it as a Job inside the cluster using the EKS variant from the project repo:
```bash
kubectl apply -f https://raw.githubusercontent.com/aquasecurity/kube-bench/main/job-eks.yaml
kubectl wait --for=condition=complete job/kube-bench --timeout=180s
kubectl logs job/kube-bench > kube-bench-$(date +%F).txt
```

**One Job only scans the node it lands on**. To cover every node group, run one Job per node (set `nodeName` or a `nodeSelector`), or deploy it as a DaemonSet temporarily. Skipping this is a common gap.