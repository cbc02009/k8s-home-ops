# docker/ — doco-cd-managed compose stacks

Compose apps that [doco-cd](https://github.com/kimdre/doco-cd) reconciles onto non-k8s
docker hosts, one **instance** per host: `truenas/` (TrueNAS SCALE box "shana", shared
`app_ipvlan` network with fixed IPs) and `iot-pi/` (Zigbee + Z-Wave Pi, plain bridge,
`01-traefik` publishing 80/443 for `*.cnas.dev`).

## Full agent guide

How an instance works, the secret injection model, the full iot-pi bring-up (traefik,
serial devices, mosquitto, Z-Wave JS UI) and host ports live in Outline:
`docs: outline Homelab/k8s-home-ops/Agents` (section `docker/`).

## Rules that always apply

- `auto_discover_opts.delete: true` — **removing a stack dir from git removes it on the
  host** on the next sync. Same caution as Flux's `prune: true`: keep dir names stable.
- `<instance>/00-doco-cd/docker-compose.app.yaml` runs doco-cd itself and is **not managed
  by doco-cd**. Deploy it manually on the host and redeploy it yourself after editing.
- Secrets are 1Password `op://Homelab/<item>/<field>` references only — never plaintext
  (sops-pre-commit forbid-secrets + gitleaks will reject).
- Serial controllers must be mapped by `/dev/serial/by-id/...`, never `/dev/ttyUSBx`.
- `docker/.archive/` is retired stacks — never deploy from it.
- Compose style: `---` first line, then the compose-spec schema line, 2-space indent, LF.
  Images are Renovate-managed (tag + digest) — don't hand-bump them.

## Validating

No flate equivalent for this tree (flate only renders Flux trees) and CI only
lints/secrets-scans it, so run `pre-commit run --all-files` before pushing.


Long-form notes that used to live as repo comment blocks (and the rules for
writing new comments): `docs: outline Homelab/home-ops-agent-docs`
