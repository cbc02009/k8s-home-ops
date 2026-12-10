# kubernetes/ — Flux-managed cluster state

Everything Flux applies. Flux pulls this tree from the GitRepository `flux-system`; the
root Kustomization is `flux/cluster/ks.yaml` (`cluster-apps`).

## Full agent guide

Layout, `ks.yaml` conventions, the "adding a new app" procedure, chart/image rules and
gotchas live in Outline: `docs: outline Homelab/k8s-home-ops/Agents` (section
`kubernetes/`). Read it before adding or restructuring an app.

## Rules that always apply

- **Do not repeat the cluster-wide defaults** the root Kustomization injects via `patches`
  (HelmRelease `crds`, `cleanupOnFail`, remediation, and the `postBuild.substitute` vars
  `PUBLIC_DOMAIN`, `PRIVATE_DOMAIN`, `CONFIG_TRUENAS_HOST`, `CONFIG_TRUENAS_IP`, `CONFIG_TZ`).
- `prune: true` is the norm — deleting or renaming a file deletes the resource in-cluster.
  Exception: `flux-system/flux-operator` and `flux-system/flux-instance` use `prune: false`
  and must never be deleted. Change `flux-system/` last and with care.
- Secrets: sops-encrypted `*.sops.yaml` in-cluster, or an `externalsecret.yaml` pulling from
  `op://`. Apps with an ExternalSecret should `dependsOn` the external-secrets app.
- **The AI/LLM namespace is `llm`** — older files may say `ai`. Verify against the live
  cluster, not the file.
- Validate before pushing:
  ```bash
  flate test all --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  flate diff ks --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  ```
- Long explanations belong in Outline, not in the YAML: keep comments to the one-line
  intent plus a `# docs: outline Homelab/home-ops-agent-docs/<page>` pointer. Per-area
  pages (model lanes, proxy, hermes, memini, toolhive, authentik, observability) are
  indexed at `docs: outline Homelab/home-ops-agent-docs`
