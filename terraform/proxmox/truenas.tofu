# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
# smoltank + TANK arrive via the passthrough mappings; never declared as VM disks.
resource "proxmox_download_file" "truenas_iso" {
  content_type = "iso"
  datastore_id = "local"
  node_name    = var.pve_node
  url          = "https://download.truenas.com/TrueNAS-SCALE-27.02.0.iso" # pin the exact installed version
}

resource "proxmox_virtual_environment_vm" "truenas" {
  name       = "truenas"
  node_name  = var.pve_node
  vm_id      = 100
  machine    = "q35"             # required for pcie passthrough
  boot_order = ["ide0", "scsi0"] # ISO first for install; flip after

  cpu {
    cores = 8
    type  = "host"
  }

  memory {
    dedicated = 32768
  }

  disk {
    datastore_id = "local-zfs" # PVE's own mirror - never smoltank
    interface    = "scsi0"
    size         = 64
  }

  hostpci {
    device  = "hostpci0"
    mapping = proxmox_hardware_mapping_pci.hba.name
    pcie    = true
    rombar  = false # no ROM-Bar for the HBA (design rule)
  }

  hostpci {
    device  = "hostpci1"
    mapping = proxmox_hardware_mapping_pci.smoltank_nvme.name
    pcie    = true
    rombar  = false
  }

  network_device {
    bridge  = proxmox_network_linux_bridge.vmbr0.name
    vlan_id = 20 # mgmt + NFS server net (10.0.2.4 static inside TrueNAS config)
  }

  network_device {
    bridge  = proxmox_network_linux_bridge.vmbr0.name
    vlan_id = 60 # containers-subnet link (192.168.5.6)
  }

  cdrom {
    file_id = proxmox_download_file.truenas_iso.id
  }
}
