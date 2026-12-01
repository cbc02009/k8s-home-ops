# Proxmox VE — OpenTofu

OpenTofu definitions for the PVE host's guest fleet as part of the
NAS re-platform (TrueNAS SCALE bare metal → PVE host + TrueNAS VM +
docker/doco-cd VM + nas-ops Talos node `jade`).

> Related: wikindie page "NAS -> Proxmox re-platform" (big-bang cutover
> design), `terraform/mikrotik`, `terraform/cloudflare` for conventions.

## What this does and does not manage

The **bpg/proxmox provider cannot**:

- install PVE on the host (manual ISO install on the new disks)
- create/join a PVE cluster (single node; manual if ever clustered)
- run the TrueNAS installer or `zpool import smoltank`
- the doco-cd hand-bootstrap and `talosctl apply-config`

This module manages, **after** the host exists:

- the VLAN-aware trunk bridge `vmbr0` (VLANs 20 + 60)
- PCI hardware mappings for the two passthroughs (HBA, NVMe)
- the TrueNAS SCALE VM with passthrough + static IPs (mgmt 10.0.2.4,
  containers 192.168.5.6)
- the Debian cloud-image docker VM (doco-cd host) with static IPs
- the jade Talos VM with a pinned MAC + static IP

## Bring-up order

1. **Install PVE** on the host (manual). Note the NIC name, set the mgmt
   address to `10.0.2.9/24` on VLAN 20.
2. Create the `terraform@pve` user + `tofu` API token on the host:

       pveum user add terraform@pve --comment "opentofu"
       pveum acl modify / -user terraform@pve -role PVEVMAdmin
       pveum acl modify /sdn -user terraform@pve -role PVEAuditor
       pveum user token add terraform@pve tofu --privsep 1

3. Create the `root@<host>` sudoers entry for the SSH user so the provider
   can mint short-lived root tickets (needed for PCI mapping + raw hostpci):
   see bpg docs → "SSH user". Use SSH agent (no password stored).
4. `tofu init` (creates the pg-backend state in schema `proxmox`).
5. **Import** the installer-created bridge before any apply:

       tofu import proxmox_virtual_environment_network_linux_bridge.vmbr0 <node>:vmbr0

6. Fill in the placeholder PCI ids from the real host:
   `pvesh get /nodes/<node>/hardware/pci --pci-class-blacklist ""`
   and confirm IOMMU groups are clean (one device per group for the HBA
   and the NVMe; move the NVMe to a CPU-direct slot or set the ACS-override
   kernel arg otherwise).
7. `tofu plan` → review, then `tofu apply`.
8. Console into each VM for the installer / post-provision steps called out
   in the per-file comments (TrueNAS install + pool import; doco-cd
   bootstrap; jade Talos bring-up via `talosctl apply-config --insecure`).

## Reserved IPs (never assign to a new VM/host)

| Purpose | IP |
| --- | --- |
| TrueNAS mgmt/NFS | 10.0.2.4 |
| jade (Talos / Cilium eBGP peer) | 192.168.5.17 |
| Cilium LB pool | 10.0.2.151-160 |
| docker ipvlan range | 192.168.5.128-254 |
| home-ops nodes (uiharu/miri/sakura/mayne) | 10.0.2.10-13 |

New assignments used here: PVE mgmt 10.0.2.9/24, TrueNAS VLAN 60
192.168.5.6, docker VLAN 60 192.168.5.5 + VLAN 20 10.0.2.5.

## Credentials

`TF_VAR_pve_endpoint`, `TF_VAR_pve_api_token`, `TF_VAR_ssh_pubkey` come
from `terraform/.envrc` / `terraform/secrets.sops.yaml` — sops-encrypted,
never committed in plain. Secrets only via external-secrets from 1Password.

## Caveats

- bpg/proxmox `0.x` minors break field names sometimes (the PCI mapping
  `maps` block shape is the one to verify on the 0.124.x docs).
- Interface names (`enp1s0`, MACs) are placeholders — confirm against the
  real host (`ip -br link`) and pin them before apply.
