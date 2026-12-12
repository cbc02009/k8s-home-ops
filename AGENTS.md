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

Comments answer *why*, never *what* or *how*. Keep them sparse, one line each, and only
for code that is actually present: the reason a non-obvious value is what it is, or the
failure mode a future editor would otherwise rediscover. Never restate what the line below
already says — a trailing `# <what this var is>` is noise — and never document an absence
(the key that deliberately isn't there needs no comment). Organizing headers that group a
long list are the one exception, because they make the file more readable rather than
describing code. Anything longer goes on a page there, linked back with that pointer. The
full split (including which commented-out blocks must be deleted rather than moved) is on
`.../home-ops-agent-docs/repo-comment-policy`.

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
- **ExternalSecret env vars belong in `target.template.data`.** Template the var there
  under the name the workload actually reads, and let `data:`/`dataFrom:` carry only the
  raw fetches the template renders (`secretKey` + `remoteRef`) or whole-item extracts —
  never a bare env var that could have been templated. Once a Secret grows past a handful
  of vars, group them with one-line header comments so the file stays scannable
  (`# --- Usage-reader keys ---`, `# --- Discord bot ---`, `# Database`). Those headers are
  the sanctioned comment form here; an individual key earns a comment only for a
  non-obvious *why*, never to restate its value. Group
  rationale longer than a line goes on the page under `.../home-ops-agent-docs`, pointed
  at with one `# docs: outline Homelab/home-ops-agent-docs/<page>` line — never a
  multi-line paragraph above a key, group, or block. Reference:
  `kubernetes/apps/llm/hermes/app/externalsecret.yaml`.
- Validate `kubernetes/**` before pushing (the same commands CI runs):
  ```bash
  flate test all --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  flate diff ks --path kubernetes/flux/cluster --allow-missing-kinds Secret --supply .github/flate-supply/secrets.yaml
  ```
- Run `pre-commit run --all-files` before committing.
