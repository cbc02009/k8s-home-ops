terraform {
    backend "pg" {
    conn_str = "postgres://postgres.ctec.run/terraform"
    schema_name = "authentik"
  }

  # backend "s3" {
  #   endpoints = {
  #     s3                        = "https://s3.ctec.run/"
  #   }
  #   bucket                      = "terraform"
  #   key                         = "garage/state.tfstate"
  #   region                      = "garage"
  #   use_path_style              = true
  #   skip_credentials_validation = true
  #   skip_metadata_api_check     = true
  #   skip_region_validation      = true
  # }

  required_providers {
    authentik = {
      source  = "goauthentik/authentik"
      version = "2026.8.2"
    }
  }
}

module "secret_authentik" {
  # Remember to export OP_CONNECT_HOST and OP_CONNECT_TOKEN
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "authentik"
}

module "secret_coder" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "coder"
}

module "secret_grimmory" {
  # Remember to export OP_CONNECT_HOST and OP_CONNECT_TOKEN
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "grimmory"
}

module "secret_karakeep" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "karakeep"
}

module "secret_immich" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "immich"
}

module "secret_grafana" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "grafana"
}

module "secret_litellm" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "litellm"
}

module "secret_hermes" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "hermes"
}

module "secret_forgejo" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "forgejo"
}

module "secret_mealie" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "mealie"
}

# Service account the agents sign into (OIDC username/password) to mint
# Outline API keys. Password lives in the same-named 1Password item.
resource "authentik_user" "svc_agents" {
  username   = "svc-agents"
  name       = "Agents (service)"
  email      = "svc-agents@ctec.run"
  path       = "agents"
  type       = "internal"
  password   = module.secret_svc_agents.fields["password"]
  groups     = [authentik_group.users.id]
  attributes = jsonencode({ agent = true })
}

module "secret_svc_agents" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "svc-agents"
}

module "secret_openwebui" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "open-webui"
}

module "secret_outline" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "outline"
}

module "secret_opencode" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "opencode"
}

module "secret_paperless" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "paperless"
}

module "secret_shelfmark" {
  source = "./modules/1password-item"
  vault  = "k8s-home-ops"
  item   = "shelfmark"
}

# module "secret_ocis" {
#   source = "./modules/1password-item"
#   vault  = "k8s-home-ops"
#   item   = "ocis"
# }

provider "authentik" {
  url   = module.secret_authentik.fields["endpoint"]
  token = module.secret_authentik.fields["tf_token"]
}
