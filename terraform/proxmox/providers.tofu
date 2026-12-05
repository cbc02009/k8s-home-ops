# Provider + credentials.
#
# Two-token / credential model (mirrors the Proxmox MCP plan in the design doc):
#   - the API token is created manually on the host first:
#       pveum user add terraform@pve --comment "opentofu"
#       pveum acl modify / -user terraform@pve -role PVEVMAdmin
#       pveum acl modify /sdn -user terraform@pve -role PVEAuditor  # bridge reads
#       pveum user token add terraform@pve tofu --privsep 1
#   - PCI hardware mappings + hostpci-by-ID are root@pam-only: the provider mints
#     short-lived root tickets over SSH instead of storing a root password.
#     Requires a sudoers entry for the SSH user (bpg provider docs, "ssh user").
provider "proxmox" {
  endpoint  = var.pve_endpoint # https://10.0.2.9:8006 - use the IP; node cert names the IP
  api_token = var.pve_api_token
  insecure  = true # self-signed node cert

  ssh {
    agent       = true # mahoro-ai deploy key / user agent holds the host key
    username    = "root"
    root_ticket = true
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

# IP conservation (design doc): these are RESERVED and must never be assigned
# to any new PVE VM or the host itself.
locals {
  reserved_ips = {
    truenas_mgmt   = "10.0.2.4"          # TrueNAS mgmt (VLAN 20) - NFS clients pin this
    nas_ops_jade   = "192.168.5.17"      # jade - home-ops Cilium eBGP peer (bgp.conf)
    cilium_lb_pool = "10.0.2.151-160"    # home-ops Cilium LB pool
    docker_ipvlan  = "192.168.5.128-254" # docker ipvlan range, traefik fixed .250
    home_ops_nodes = "10.0.2.10-13"      # uiharu/miri/sakura/mayne
  }

  # New assignments proposed in the design doc (outside all reserved ranges).
  pve_mgmt_addr = "10.0.2.9/24" # PVE host mgmt (VLAN 20, untagged native)
  truenas_v60   = "192.168.5.6"
  docker_v60    = "192.168.5.5"
  docker_v20    = "10.0.2.5"
}
