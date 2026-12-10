# bootstrap/ — one-shot cluster bootstrap

Provisions a **brand-new** cluster end-to-end. Recipes live in `mod.just` (group
`just bootstrap`): `talos`, then `cluster` (k8s, kubeconfig, base, apps).

## Full agent guide

The ordered flow, what each step applies, and the readiness gates live in Outline:
`docs: outline Homelab/k8s-home-ops/Agents` (section `bootstrap/`).

## Rules that always apply

- **Fresh hardware only. Never run these recipes against the running `home-ops` cluster.**
- After bootstrap Flux takes over from `kubernetes/`. Anything bootstrap applies that is
  not also in `kubernetes/` will be pruned — keep the two in sync.
- `kustomize/personal/**/secret.yaml` files are sops-encrypted; regenerate with sops,
  never plaintext.
- `base` runs `just template` (minijinja + `op inject`), so every 1Password item it
  references must already exist.


Long-form notes that used to live as repo comment blocks (and the rules for
writing new comments): `docs: outline Homelab/home-ops-agent-docs`
