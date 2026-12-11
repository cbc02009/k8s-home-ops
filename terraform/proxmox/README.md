# Proxmox VE — OpenTofu

Guest fleet for the PVE host in the NAS re-platform: the VLAN-aware trunk
bridge, the two PCI passthrough mappings, and the TrueNAS / docker / jade VMs.

docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu

Bring-up order, credential model, IOMMU verification, the IP plan and the
per-guest post-provision runbook all live on that page. `bpg/proxmox` cannot
install PVE, create a cluster, run the TrueNAS installer or `zpool import`,
bootstrap doco-cd, or bring up jade — those steps stay manual.

Credentials: `TF_VAR_pve_endpoint`, `TF_VAR_pve_api_token`, `TF_VAR_ssh_pubkey`
come from `terraform/.envrc` / `terraform/secrets.sops.yaml` — sops-encrypted,
never committed in plain.

Placeholders to pin before apply: the PCI `id`s, the NIC name (`enp1s0`), and
jade's MAC. Confirm them against the real host with `ip -br link` and
`pvesh get /nodes/<node>/hardware/pci --pci-class-blacklist ""`.
