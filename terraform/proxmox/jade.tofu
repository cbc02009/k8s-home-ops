# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
# Must stay at 192.168.5.17: home-ops Cilium eBGP peers that IP, not a hostname.
# rawfile-localpv PVCs live on this VM disk and do not survive a recreate.
resource "proxmox_virtual_environment_vm" "jade" {
  name      = "jade"
  node_name = var.pve_node
  vm_id     = 102

  cpu {
    cores = 4
    type  = "host"
  }

  memory {
    dedicated = 8192
  }

  disk {
    datastore_id = "local-zfs"
    interface    = "scsi0"
    size         = 120 # rawfile-localpv capacity + headroom
  }

  network_device {
    bridge      = proxmox_network_linux_bridge.vmbr0.name
    vlan_id     = 60
    mac_address = "BC:24:11:AA:BB:CC" # placeholder - pin a real MAC at apply
  }
}
