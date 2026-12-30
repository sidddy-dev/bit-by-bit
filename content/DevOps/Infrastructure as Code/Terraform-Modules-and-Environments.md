---
title: "Terraform modules and environments"
date: 2026-12-29
tags: terraform, iac, modules, interview
---

Development, staging and production each have their own copy of the same two hundred lines. A security fix was applied to two of them. How do you describe infrastructure once and still let environments differ?

The short answer: put a repeated piece of infrastructure in a **module** with a small set of inputs and outputs, give every environment its **own state** and a thin configuration that calls a chosen **version** of the module.

## Why it matters

Structure decides how far a mistake spreads and how changes are promoted. Interviewers ask how you would organise Terraform for many teams.

This builds on [Terraform fundamentals](Terraform-Fundamentals.md) and [state](State-Drift-Import-and-Refactoring.md).

## The pieces involved

```mermaid
flowchart TD
    M["Module, version 1.4.0"] --> D["dev: own state"]
    M --> S["staging: own state"]
    M --> P["production: own state"]
```

A module is a directory of Terraform files. The one you run is the **root module**; those it calls are child modules.

```hcl
module "network" {
  source  = "git::https://example.com/modules.git//network?ref=v1.4.0"
  name    = "staging"
  cidr    = "10.20.0.0/16"
}
```

## Designing a module

- **One clear purpose**, such as "a service", not "everything".
- **Few inputs** with types, defaults and validation.
- **Outputs** for what callers need.
- **Safe defaults**: private, encrypted, tagged.
- No provider configuration inside reusable modules; pass it from the root.
- Avoid wrapping a single resource with no added value.

## Versioning

Pin a version or tag. Use semantic versioning: a major change may break callers, and a change that replaces resources is breaking even if inputs are the same. Promote one version from development to production.

## Separating environments

| Approach | How | Trade-off |
|---|---|---|
| Directory per environment | Separate root configuration and backend | Clear and isolated, some repetition |
| Workspaces | One configuration, several states | Little repetition, easy to apply to the wrong one, shared backend access |
| Repository per environment | Full separation | Strict control, more overhead |

For production, prefer separate directories or configurations, with separate backends and credentials. Workspaces suit short lived, similar copies such as previews.

Avoid environment checks such as `var.env == "prod" ? ...` scattered through modules. Pass explicit values.

## Splitting by layer

Separate slowly changing foundations (network, identity) from fast changing applications, each with its own state.

## Hands-on lab

Goal: reuse one module for two environments and see validation stop a bad input.

You need Terraform. Only the built-in resource is used.

```bash
LAB=$(mktemp -d)
cd "$LAB"
mkdir -p modules/service envs/dev envs/prod
cat > modules/service/main.tf <<'EOF'
variable "environment" { type = string }

variable "replicas" {
  type = number
  validation {
    condition     = var.replicas >= 1 && var.replicas <= 10
    error_message = "replicas must be between 1 and 10."
  }
}

resource "terraform_data" "instance" {
  count = var.replicas
  input = "${var.environment}-${count.index}"
}

output "names" {
  value = terraform_data.instance[*].output
}
EOF

for env in dev:1 prod:3; do
  name=${env%:*}
  cat > envs/$name/main.tf <<EOF
module "service" {
  source      = "../../modules/service"
  environment = "$name"
  replicas    = ${env#*:}
}

output "names" {
  value = module.service.names
}
EOF
  terraform -chdir=envs/$name init -input=false > /dev/null
  terraform -chdir=envs/$name apply -auto-approve -no-color | grep '^Apply'
  echo "$name: $(terraform -chdir=envs/$name output -json names)"
done

echo "--- separate state files"
find envs -name terraform.tfstate | sort

echo "--- bad input"
sed -i.bak 's/replicas    = 1/replicas    = 50/' envs/dev/main.tf
terraform -chdir=envs/dev plan -no-color 2>&1 | grep -E '^Error|replicas must'

echo "--- change the module once"
sed -i.bak 's/replicas    = 50/replicas    = 1/' envs/dev/main.tf
sed -i.bak 's/input = "${var.environment}-/input = "svc-${var.environment}-/' modules/service/main.tf
for name in dev prod; do
  echo "$name: $(terraform -chdir=envs/$name plan -no-color | grep '^Plan:')"
done
```

Expected: one instance for dev and three for prod, each with its own state file. A replica count of 50 is rejected before anything runs. One module edit changes every environment's plan, which is why production should pin a version instead of using the latest code.

### Break it

- Put `dev` and `prod` in workspaces and notice how little tells you which is selected.
- Change `count` to `for_each` and add `moved` blocks so nothing is recreated.
- Add a second major version of the module in another directory and move only dev to it.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Module changes not picked up | Not reinitialised | `terraform init -upgrade` |
| Unsupported argument | Version mismatch | Check the pinned version |
| Plan touches everything | Shared state or a renamed address | Split state, use `moved` |
| Applied to the wrong environment | Workspace confusion | Separate directories and credentials |

## Production notes

- Publish modules with a changelog and examples.
- Test modules before releasing.
- Review plans per environment in the pipeline.
- Give each environment its own credentials.
- Retire old major versions on a schedule.

## Interview questions

### Basic

1. What is a module?
2. Why pin module versions?

### Intermediate

3. Workspaces or directories?
4. What makes a good module interface?

### Senior and staff

5. Design Terraform structure for a company.
6. How do you roll out a breaking module change to 100 callers?

### Scenario

7. A module change caused production replacements. How do you prevent that next time?

## Answer outlines

### 1. Module

A reusable set of resources with inputs and outputs.

### 2. Pinning

So changes arrive when you choose.

### 3. Choice

Directories give isolation; workspaces give convenience for similar copies.

### 4. Interface

Small, typed, validated, with safe defaults.

### 5. Structure

Platform modules in a registry, a state per team, environment and layer, pipelines with policy and least privilege credentials.

### 6. Breaking change

New major version, migration notes and `moved` blocks, pilot callers, track adoption and set an end date.

### 7. Replacements

Promote through environments, review plans, fail the pipeline on destroys of protected types and version breaking changes.

## Quick recall

- One purpose per module.
- Pin versions.
- State per environment.
- Validate inputs.
- Promote the same version.

Review these after 1, 3, 7, 21 and 60 days:

1. Root or child module?
2. The risk with workspaces?
3. When is a change breaking?
4. Where should providers be configured?
5. Why split by layer?

## Wrapping up and further reading

A module is an interface other people depend on. Change it with the same care as an API.

Further reading:

- [Terraform: creating modules](https://developer.hashicorp.com/terraform/language/modules/develop)
- [Terraform: module sources](https://developer.hashicorp.com/terraform/language/modules/sources)
- [Terraform: workspaces](https://developer.hashicorp.com/terraform/language/state/workspaces)
- [Terraform: style guide](https://developer.hashicorp.com/terraform/language/style)
