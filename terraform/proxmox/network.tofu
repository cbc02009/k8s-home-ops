# VLAN-aware trunk bridge. The PVE installer creates vmbr0 (non-VLAN-aware,
# untagged mgmt) by hand - import it BEFORE the first apply or OpenTofu will
# fight the hand-built bridge:
#   tofu import proxmox_network_linux_bridge.vmbr0 <node>:vmbr0
resource "proxmox_network_linux_bridge" "vmbr0" {
  node_name  = var.pve_node
  name       = "vmbr0"
  address    = local.pve_mgmt_addr # untagged = native VLAN 20 (server subnet)
  gateway    = var.pve_gateway
  ports      = [var.pve_nic] # raw physical NIC - adjust to `ip -br link`
  vlan_aware = true
  comment    = "trunk VLAN 20 (servers) + 60 (containers); managed by opentofu"
}
