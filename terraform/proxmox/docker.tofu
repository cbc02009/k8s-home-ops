# Docker/doco-cd VM (Debian cloud image). Hosts the doco-cd-managed compose
# stacks; Forgejo data stays on smoltank NFS mounts, NOT on this VM disk.
#
# Post-provision (manual, per design doc):
#   - NFS mounts of smoltank at the same /mnt/smoltank/apps/... paths
#   - place the 1Password token at /mnt/smoltank/apps/doco-cd/secrets/1pw_token
#   - deploy 00-doco-cd by hand (`docker compose up -d`) - it cannot manage itself
#   - compose ipvlan `parent:` change in docker/truenas/01-traefik lands as a
#     repo PR pointing at this VM's VLAN 60 interface (eth0 below)
resource "proxmox_download_file" "debian" {
  content_type = "import" # qcow2 disk image; verify= false not needed (https)
  datastore_id = "local"
  node_name    = var.pve_node
  url          = "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-generic-amd64.qcow2"
}

resource "proxmox_virtual_environment_vm" "docker" {
  name      = "docker"
  node_name = var.pve_node
  vm_id     = 101
  agent {
    enabled = true
  }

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
    size         = 100
    import_from  = proxmox_download_file.debian.id
  }

  network_device {
    bridge  = proxmox_network_linux_bridge.vmbr0.name
    vlan_id = 60 # containers: ipvlan parent (192.168.5.5) + traefik .250
  }

  network_device {
    bridge  = proxmox_network_linux_bridge.vmbr0.name
    vlan_id = 20 # server: NFS client to TrueNAS 10.0.2.4 (10.0.2.5)
  }

  initialization {
    dns {
      domain  = "ctec.internal"
      servers = ["192.168.5.1"]
    }

    ip_config {
      ipv4 {
        address = "${local.docker_v60}/24"
        gateway = "192.168.5.1"
      }
    }

    ip_config {
      ipv4 {
        address = "${local.docker_v20}/24"
        gateway = var.pve_gateway
      }
    }

    user_account {
      username = "ops"
      keys     = [var.ssh_pubkey]
    }
  }
}

variable "ssh_pubkey" {
  type        = string
  description = "Authorized key for the ops user on the docker VM."
}
