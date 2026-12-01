# Proxmox VE host + guest fleet — OpenTofu
#
# Part of the NAS re-platform (TrueNAS SCALE bare-metal -> Proxmox VE host,
# TrueNAS VM with HBA passthrough, docker/doco-cd VM, nas-ops Talos node).
# Design: wikindie page "NAS -> Proxmox re-platform" (big-bang cutover).
#
# What OpenTofu does NOT do here (bpg/proxmox hard limits):
#   - install PVE on the host (manual ISO install on the new disks)
#   - create/join a PVE cluster (single node here; manual if ever clustered)
#   - run the TrueNAS installer / `zpool import smoltank` (console work)
#   - the doco-cd hand-bootstrap and talosctl apply-config (post-provision)
#
# Conventions: HCL files are `*.tofu`; credentials via TF_VAR_* from
# terraform/secrets.sops.yaml (terraform/.envrc); state = pg backend, schema
# "proxmox" (create the schema once: psql -c 'CREATE SCHEMA proxmox;').
terraform {
  backend "pg" {
    conn_str    = "postgres://10.6.0.20/terraform"
    schema_name = "proxmox"
  }

  required_version = ">= 1.9"

  required_providers {
    proxmox = {
      # bpg/proxmox: NOT on registry.opentofu.org naming - use the terraform
      # registry host (opentofu resolves it via registry.opentofu.org mirror).
      source  = "registry.terraform.io/bpg/proxmox"
      version = "~> 0.124.0" # 0.x minor may break; read upgrade guide on bump
    }
  }
}
