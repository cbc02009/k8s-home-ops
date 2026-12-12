# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
terraform {
  backend "pg" {
    conn_str    = "postgres://10.6.0.20/terraform"
    schema_name = "proxmox"
  }

  required_version = ">= 1.9"

  required_providers {
    proxmox = {
      source  = "registry.terraform.io/bpg/proxmox" # bpg has no registry.opentofu.org entry
      version = "~> 0.125.0"                        # 0.x minors break; read the upgrade guide on bump
    }
  }
}
