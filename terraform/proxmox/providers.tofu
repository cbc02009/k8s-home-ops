# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
provider "proxmox" {
  endpoint  = var.pve_endpoint  # IP, not hostname: the node cert names the IP
  api_token = var.pve_api_token # token id terraform@pve!tofu
  insecure  = true              # self-signed node cert

  ssh {
    agent       = true
    username    = "root"
    root_ticket = true # PCI mappings + hostpci-by-ID are root@pam-only
  }
}

variable "pve_endpoint" {
  type        = string
  description = "PVE API endpoint, e.g. https://10.0.2.9:8006 (IP, not hostname)."
}

variable "pve_api_token" {
  type        = string
  sensitive   = true
  description = "API token id=terraform@pve!tofu with its secret."
}

variable "pve_node" {
  type    = string
  default = "shana" # hostname given at PVE install; adjust if it differs
}

variable "pve_nic" {
  type        = string
  default     = "enp1s0"
  description = "Physical NIC carrying the VLAN trunk; verify with `ip -br link` after install."
}

variable "pve_gateway" {
  type    = string
  default = "10.0.2.1"
}

locals {
  reserved_ips = {
    truenas_mgmt   = "10.0.2.4"          # NFS clients pin this
    nas_ops_jade   = "192.168.5.17"      # home-ops Cilium eBGP peer (bgp.conf)
    cilium_lb_pool = "10.0.2.151-160"    # home-ops Cilium LB pool
    docker_ipvlan  = "192.168.5.128-254" # traefik fixed .250
    home_ops_nodes = "10.0.2.10-13"      # uiharu/miri/sakura/mayne
  }

  # new assignments; must stay outside every reserved range above
  pve_mgmt_addr = "10.0.2.9/24" # PVE host mgmt, untagged native VLAN 20
  truenas_v60   = "192.168.5.6"
  docker_v60    = "192.168.5.5"
  docker_v20    = "10.0.2.5"
}
