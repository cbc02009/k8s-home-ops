terraform {
  required_providers {
    authentik = {
      source = "goauthentik/authentik"
    }
  }
}

variable "username" {
  type = string
}

variable "name" {
  type = string
}

variable "email" {
  type = string
}

# Password is read from a 1Password item upstream; never written inline.
variable "password" {
  type      = string
  sensitive = true
}

variable "groups" {
  type = list(string)
}

variable "path" {
  type    = string
  default = "agents"
}

variable "attributes" {
  type    = string
  default = "{}"
}

resource "authentik_user" "service_user" {
  username   = var.username
  name       = var.name
  email      = var.email
  path       = var.path
  type       = "internal"
  password   = var.password
  groups     = var.groups
  attributes = var.attributes
}

output "id" {
  value = authentik_user.service_user.id
}

output "uuid" {
  value = authentik_user.service_user.uuid
}
