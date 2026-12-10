# AGENTS.md

Agent guidance for `cbc02009/k8s-home-ops` — a GitOps homelab: a Talos Linux cluster
(3 control-plane + 1 dGPU worker) running Kubernetes, reconciled by Flux v2 from
`kubernetes/`, plus OpenTofu projects and doco-cd compose stacks. The repo **is** the
cluster. **Treat every change as a production change.**

## Full agent guide

Repository layout, toolchain, conventions, per-tree rules and gotchas live in Outline:
`docs: outline Homelab/k8s-home-ops/Agents`

Read it before editing this tree. The rules below are the load-bearing ones, repeated
here so they survive a wiki outage.

## Agent notes: what belongs in a comment

Long-form notes that used to sit as comment blocks in this repo — bench records, model
cycle logs, alert design, boot-wiring rationale, incident narratives — live in Outline:

`docs: outline Homelab/home-ops-agent-docs`

Keep manifest comments to what an editor needs at the edit site: an invariant, a failure
mode, or the one-line reason a non-obvious value is what it is. Anything longer goes on a
page there, linked back with that pointer. The full split (including which commented-out
blocks must be deleted rather than moved) is on `.../home-ops-agent-docs/repo-comment-policy`.

## Rules that always apply

- **Destructive operations need an explicit, current instruction from the user** — the
  `just * reset-node`/`reset-cluster` recipes and the one-shot manifests in `tools/`
  (`wipe-rook.yaml`, `delete-stuck-ns.sh`, …).
- **Never run `just bootstrap` against the running cluster** — fresh hardware only.
- Avoid `kube-system` (Cilium, CoreDNS), Rook-Ceph, and node resets unless explicitly asked.
- `prune: true` is the norm: deleting a file deletes the resource in-cluster. Keep paths
  and resource names stable when refactoring.
- Secrets only in `*.sops.yaml` / `*.sops.env` / ExternalSecret `op://` references. Never
  commit `kubeconfig`, `talosconfig`, terraform state, `talos/output/`, or age keys.
- Validate `kubernetes/**` before pushing (the same commands CI runs):
  ```bash
  flate test all --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  flate diff ks --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  ```
- Run `pre-commit run --all-files` before committing.
