# PCI hardware mappings for the two passthroughs (design doc pitfalls 1a/1b):
#   - TANK: the whole IT-mode HBA (NOT the controller holding PVE boot/VM disks)
#   - SMOLTANK: the whole NVMe device (m.2-to-U.2 adapter presents as NVMe PCI)
#
# Both must be in their OWN IOMMU group with nothing else in it - verify on the
# host BEFORE applying:
#   pvesh get /nodes/<node>/hardware/pci --pci-class-blacklist ""
#   find /sys/kernel/iommu_groups/*/devices/* -exec sh -c \
#     'echo "{}: $(lspci -ns $(basename {}))"' \; | sort
# Chipset-attached M.2 slots often share a group with NIC/USB - move the NVMe
# to a CPU-direct slot or accept an ACS override (kernel arg) first.
#
# Mapping creation itself is root@pam-only; the ssh { root_ticket } provider
# block above provides that session.
#
# `map` is a SET of device entries: id = PCI address, node = this node,
# path = /sys/bus/pci/devices/<addr>. iommu_group + subsystem_id are optional
# but PVE's UI always sets them; fill them from the pvesh PCI listing.
resource "proxmox_hardware_mapping_pci" "hba" {
  name    = "hba"
  comment = "IT-mode HBA for TANK (RAID-Z spinners) - whole controller, own IOMMU group"

  map = [
    {
      # id  = "8086:5916"  # vendor:device - set from the pvesh PCI listing
      id          = "8086:0000" # PLACEHOLDER - replace with the real vendor:device
      node        = var.pve_node
      path        = "0000:03:00.0"
      iommu_group = 0 # placeholder - verify no other device shares the group
    },
  ]
}

resource "proxmox_hardware_mapping_pci" "smoltank_nvme" {
  name    = "smoltank-nvme"
  comment = "SMOLTANK SSD (single NVMe) - ZFS must see the real drive for SMART"

  map = [
    {
      # id  = "144d:a808"  # vendor:device - set from the pvesh PCI listing
      id          = "144d:0000" # PLACEHOLDER - replace with the real vendor:device
      node        = var.pve_node
      path        = "0000:04:00.0"
      iommu_group = 0 # placeholder - verify no other device shares the group
    },
  ]
}
