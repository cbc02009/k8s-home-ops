# jade - nas-ops Talos node (single-node cluster).
#
# Hard constraint: keep 192.168.5.17 EXACTLY. home-ops Cilium eBGP peers that
# IP directly (bgp.conf neighbor 192.168.5.17); BGP pins to the peer IP, not a
# hostname. Pinned MAC keeps the DHCP/static lease mapping stable across
# recreates; the Talos config itself (nas-ops talconfig) pins the IP.
#
# rawfile-localpv PVCs live on jade's own VM disk and DO NOT survive a
# recreate - take a kopiur backup of the old VM BEFORE destroying it, then
# restore onto the new disk (open decision A in the design doc).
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

  # Talos ignores cloud-init: this VM is only the shell. Boot media (Talos ISO
  # from Image Factory or a disk-image import) and the actual node bring-up
  # stay manual:
  #   talosctl apply-config --insecure --nodes 192.168.5.17 --file <config>
}
