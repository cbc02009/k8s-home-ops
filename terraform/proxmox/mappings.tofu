# docs: outline Homelab/home-ops-agent-docs/proxmox-opentofu
resource "proxmox_hardware_mapping_pci" "hba" {
  name    = "hba"
  comment = "IT-mode HBA for TANK (RAID-Z spinners) - whole controller, own IOMMU group"

  map = [
    {
      id          = "8086:0000" # PLACEHOLDER - real vendor:device from the pvesh PCI listing
      node        = var.pve_node
      path        = "0000:03:00.0"
      iommu_group = 0 # placeholder - must be a group with nothing else in it
    },
  ]
}

resource "proxmox_hardware_mapping_pci" "smoltank_nvme" {
  name    = "smoltank-nvme"
  comment = "SMOLTANK SSD (single NVMe) - ZFS must see the real drive for SMART"

  map = [
    {
      id          = "144d:0000" # PLACEHOLDER - real vendor:device from the pvesh PCI listing
      node        = var.pve_node
      path        = "0000:04:00.0"
      iommu_group = 0 # placeholder - must be a group with nothing else in it
    },
  ]
}
