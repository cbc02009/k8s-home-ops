# talos/ — Talos Linux machine configs

Cluster `home-ops` (API server `https://k8s.internal:6443`): `uiharu`/`miri`/`sakura` = control-plane (10.0.2.10–12), `mayne` = worker with dGPU (10.0.2.13).

## Sources of truth (topf)

- `topf.yaml` — the topf cluster definition: Talos and Kubernetes versions (Renovate-managed via `# renovate: datasource=docker depName=...` directives), node list with IPs/roles, `patchesDir: patches`, `secretsPath: secrets.sops.yaml`, and per-node `schematicId: "@schematics/<file>.yaml"`.
- `schematics/` — Talos Factory schematic requests (base image extensions): `control-plane.yaml` (Intel iGPU, ucode, nfsrahead, ...) and `mayne.yaml` (NVIDIA open kernel modules + container toolkit). topf resolves `@schematics/<file>.yaml` into a factory ID at render time; `just talos download-image <version> [node]` POSTs the same file to the factory to mint its ID.
- `patches/` — machine config patches, layered: `all/` (every node) → `control-plane/` / `worker/` (by role) → `node/<hostname>/` (per-host: volumes, network, install, kernel modules).
- `secrets.sops.yaml` — age-encrypted (user key only), decrypted by topf.

## Gitignored — never commit or echo

- `output/` — rendered per-node machine configs (contain secrets).
- `talosconfig` — topf-generated client config with an admin private key.

## Operations

- Render: `topf` (produces `output/<node>.yaml`; schematic IDs are resolved from `@schematics/<file>.yaml`).
- `just talos apply-node <node> [args]` — `talosctl apply-config` (add `--insecure` on first-ever apply).
- `just talos reboot-node <node>`, `upgrade-node <node>`, `upgrade-k8s <version>` (both confirm before acting).
- `just talos download-image <version> [node]` — fetches the factory ISO for the node's schematic (defaults to `control-plane.yaml`, `mayne` uses `mayne.yaml`).
- **Destructive:** `just talos reset-node <node>` / `reset-cluster` wipe node system state. Only with an explicit, current instruction from the user.

## Gotchas

- `just talos render-config` / `machine-controller` reference jinja templates that no longer exist (`machineconfig.yaml.j2`, `nodes/*.yaml.j2`) — do not use them.
- Adding a node: add it to `topf.yaml` (`nodes:`), create `patches/node/<hostname>/` (copy from an existing host of the same role), and a schematic if it needs different base extensions.
