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

# One shared service identity for the Outline MCP gateway: per-agent Outline users multiplied gateway health-check traffic 9x against Outline's per-IP /mcp rate limit without adding enforceable attribution.
module "clusterops_user" {
  source     = "./modules/service_user"
  username   = "clusterops-agent"
  name       = "Cluster Ops (agent)"
  email      = "clusterops-agent@ctec.run"
  password   = module.secret_outline.fields["clusterops_password"]
  groups     = [authentik_group.users.id]
  attributes = jsonencode({ agent = true })
}

# Coder MCP machine identity; `users` is the group oauth2-coder authorizes.
module "hermes_agents_user" {
  source     = "./modules/service_user"
  username   = "hermes-agents"
  name       = "Hermes agents"
  email      = "hermes-agents@ctec.run"
  password   = module.secret_coder.fields["agent_password"]
  groups     = [authentik_group.users.id]
  attributes = jsonencode({ agent = true })
}

# Agent scope flows only from `users` group membership (via its oauth2_application policy bindings); LiteLLM role from the litellm_role=proxy_admin group attribute must match LitellmUserRoles - legacy "admin"/"user" values are removed upstream and silently ignored (see expressions/openid-scope-litellm-role.py).
# docs: outline Homelab/home-ops-agent-docs/authentik
resource "authentik_group" "litellm-admin" {
  name         = "litellm-admin"
  is_superuser = false
  attributes   = jsonencode({ litellm_role = "proxy_admin" })
}
