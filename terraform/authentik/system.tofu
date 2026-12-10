data "authentik_certificate_key_pair" "generated" {
  name = "authentik Self-signed Certificate"
}

resource "authentik_brand" "home" {
  domain         = var.public_domain
  default        = false
  branding_title = "Authentik"

  flow_authentication = authentik_flow.authentication.uuid
  flow_invalidation   = authentik_flow.invalidation.uuid
  flow_recovery       = authentik_flow.recovery.uuid
  flow_user_settings  = authentik_flow.user-settings.uuid
}

data "authentik_service_connection_kubernetes" "local" {
  name = "Local Kubernetes Cluster"
}

## External outposts use shm-only sessions -> embedded store; revisit if that changes.

# `authentik_system_settings` intentionally unmanaged: provider v2026.5.0 can't
# read /api/v3/admin/settings/ here (API omits flags.core_default_app_access).
# Uncomment the resource once that mismatch is fixed.
# docs: outline Homelab/home-ops-agent-docs/authentik
