# terraform/ — OpenTofu projects

`cloudflare/`, `authentik/`, `garage/` — OpenTofu (`.tofu` files; use the `tofu` CLI, not
Terraform). State is a shared PostgreSQL backend.

## Full agent guide

What each project owns, which records belong to external-dns/cert-manager instead, the
in-cluster tofu-controller flow and DNS coordination live in Wikindie:
`docs: wikindie Homelab/k8s-home-ops/Agents` (section `terraform/`).

## Rules that always apply

- **Never write secret values into `.tofu` files.** Credentials come from
  `terraform/secrets.sops.yaml` via `terraform/.envrc`.
- **Never commit state or plan files.**
- `imports.tofu` is a one-shot: delete it after the first apply.
- The in-cluster tofu-controller **plans but does not auto-apply** — plans wait for manual
  approval. State is shared with local runs, so both converge.
- Do not add records owned by external-dns (`k8s.*` TXTs, proxied tunnel CNAMEs) or
  cert-manager (`_acme-challenge.*` TXTs). Check both sides before adding a hostname.
