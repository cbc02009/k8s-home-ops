# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
# vmbr0 is hand-created by the PVE installer - import it before the first apply.
resource "proxmox_network_linux_bridge" "vmbr0" {
  node_name  = var.pve_node
  name       = "vmbr0"
  address    = local.pve_mgmt_addr # untagged = native VLAN 20 (server subnet)
  gateway    = var.pve_gateway
  ports      = [var.pve_nic] # raw physical NIC - adjust to `ip -br link`
  vlan_aware = true
  comment    = "trunk VLAN 20 (servers) + 60 (containers); managed by opentofu"
}
