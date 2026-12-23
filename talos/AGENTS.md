# talos/ — Talos Linux machine configs

Cluster `home-ops` (`https://k8s.internal:6443`): `uiharu`/`miri`/`sakura` control-plane
(10.0.2.10–12), `mayne` worker with dGPU (10.0.2.13). Rendered by topf from `topf.yaml`,
`schematics/` and `patches/`, with secrets in `secrets.sops.yaml`.

## Full agent guide

The topf source-of-truth layout, schematic handling, patch layers, operations and the
add-a-node procedure live in Outline: `docs: outline Homelab/k8s-home-ops/Agents`
(section `talos/`).

## Rules that always apply

- **Never commit or echo `output/` or `talosconfig`** — rendered machine configs contain
  secrets and `talosconfig` carries an admin private key.
- **Destructive:** `just talos reset-node <node>` / `reset-cluster` wipe node system state.
  Only with an explicit, current instruction from the user.
- Talos/Kubernetes versions are Renovate-managed via `# renovate:` directives — do not
  hand-edit them.
- `topf apply` reaches first-boot (maintenance-mode) nodes itself — there is no
  `--insecure` step.


Long-form notes that used to live as repo comment blocks (and the rules for
writing new comments): `docs: outline Homelab/home-ops-agent-docs`
