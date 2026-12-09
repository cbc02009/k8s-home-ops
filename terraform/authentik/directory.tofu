resource "authentik_group" "users" {
  name = "users"
  attributes = jsonencode({
    storageQuota = "10GB"
  })
}

resource "authentik_group" "home" {
  name         = "home"
  is_superuser = false
}

resource "authentik_group" "infrastructure" {
  name         = "infrastructure"
  is_superuser = false
}

module "clusterops_user" {
  source     = "./modules/service_user"
  username   = "clusterops"
  name       = "Cluster Ops (agent)"
  email      = "clusterops@ctec.run"
  password   = module.secret_outline.fields["clusterops_password"]
  groups     = [authentik_group.users.id]
  attributes = jsonencode({ agent = true })
}

# Service identities for agent workflows. Their scope flows from the existing
# oauth2_application policy bindings (including `oauth2-outline`) via
# membership in `users` only.
#
# LiteLLM role source: group attribute litellm_role=proxy_admin => admin in the
# LiteLLM UI (see expressions/openid-scope-litellm-role.py). The value must
# match LiteLLM's LitellmUserRoles enum — the legacy "admin"/"user" roles were
# removed upstream, so "admin" was silently ignored and users stayed non-admin.
resource "authentik_group" "litellm-admin" {
  name         = "litellm-admin"
  is_superuser = false
  attributes   = jsonencode({ litellm_role = "proxy_admin" })
}
