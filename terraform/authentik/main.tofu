terraform {
  backend "pg" {
    conn_str    = "postgres://postgres.ctec.run/terraform"
    schema_name = "authentik"
  }

  required_providers {
    authentik = {
      source  = "goauthentik/authentik"
      version = "2026.11.0"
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

provider "authentik" {
  url   = module.secret_authentik.fields["endpoint"]
  token = module.secret_authentik.fields["tf_token"]
}
