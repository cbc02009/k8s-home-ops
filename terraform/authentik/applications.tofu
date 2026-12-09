# module "proxy-frigate" {
#   source                = "./modules/proxy_application"
#   name                  = "Frigate"
#   description           = "DVR"
#   icon_url              = "https://raw.githubusercontent.com/blakeblackshear/frigate/dev/web/images/favicon-32x32.png"
#   group                 = "Home"
#   slug                  = "frigate"
#   domain                = var.public_domain
#   authorization_flow    = resource.authentik_flow.provider-authorization-implicit-consent.uuid
#   invalidation_flow     = resource.authentik_flow.provider-invalidation.uuid
#   auth_groups           = [authentik_group.home.id]
#   access_token_validity = "weeks=20"
# }

# module "proxy-mealieproxy" {
#   source             = "./modules/proxy_application"
#   name               = "Mealie Proxy"
#   description        = "Recipes"
#   icon_url           = "https://raw.githubusercontent.com/mealie-recipes/mealie/refs/heads/mealie-next/frontend/static/icons/icon-x64.png"
#   slug               = "mealie"
#   domain             = var.public_domain
#   authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
#   invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
#   auth_groups        = [authentik_group.users.id]
#   access_token_validity = "weeks=20"
# }

# module "proxy-shelfmarkproxy" {
#   source             = "./modules/proxy_application"
#   name               = "Shelfmark Proxy"
#   description        = "Book Downloads"
#   icon_url           = "https://raw.githubusercontent.com/calibrain/shelfmark/refs/heads/main/src/frontend/public/favicon.ico"
#   group              = "Downloads"
#   slug               = "shelfmark"
#   domain             = var.public_domain
#   authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
#   invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
#   auth_groups        = [authentik_group.users.id]
# }

module "oauth2-coder" {
  source             = "./modules/oauth2_application"
  name               = "Coder"
  icon_url           = "https://coder.com/favicon.ico"
  launch_url         = "https://coder.${var.public_domain}"
  description        = "Dev workspaces"
  newtab             = true
  group              = "AI"
  slug               = "coder"
  client_type        = "confidential"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_coder.fields["oidc_id"]
  client_secret      = module.secret_coder.fields["oidc_secret"]
  redirect_uris      = ["https://coder.${var.public_domain}/api/v2/users/oidc/callback"]
}

module "oauth2-Grimmory" {
  source             = "./modules/oauth2_application"
  name               = "Grimmory"
  icon_url           = "https://raw.githubusercontent.com/grimmory-tools/grimmory/refs/heads/develop/assets/logo.svg"
  launch_url         = "https://grimmory.${var.public_domain}"
  description        = "Books"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_grimmory.fields["oidc_id"]
  # client_secret      = module.secret_grimmory.fields["oidc_secret"]
  client_type        = "public"
  redirect_uris = [
    { matching_mode = "strict", url = "https://grimmory.${var.public_domain}/oauth2-callback" },
    { matching_mode = "regex", url = "https://grimmory.${var.public_domain}/*" }
  ]
}

module "oauth2-forgejo" {
  source             = "./modules/oauth2_application"
  name               = "Forgejo"
  icon_url           = "https://codeberg.org/forgejo/forgejo/raw/branch/forgejo/assets/favicon.svg"
  launch_url         = "https://git.ctec.run"
  description        = "Git Repo"
  newtab             = true
  group              = "Infrastructure"
  auth_groups        = [authentik_group.infrastructure.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_forgejo.fields["oidc_id"]
  client_secret      = module.secret_forgejo.fields["oidc_secret"]
  # Forgejo (git.ctec.run — the git.cnas.dev docker instance was removed
  # in #6255); the callback URI below is the live instance's.
  redirect_uris = [
    "https://git.ctec.run/user/oauth2/Authentik/callback",
  ]
}

module "oauth2-grafana" {
  source             = "./modules/oauth2_application"
  name               = "Grafana"
  icon_url           = "https://raw.githubusercontent.com/grafana/grafana/main/public/img/icons/mono/grafana.svg"
  launch_url         = "https://grafana.${var.public_domain}"
  description        = "Infrastructure graphs"
  newtab             = true
  group              = "Infrastructure"
  auth_groups        = [authentik_group.infrastructure.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_grafana.fields["oidc_id"]
  client_secret      = module.secret_grafana.fields["oidc_secret"]
  redirect_uris      = ["https://grafana.${var.public_domain}/login/generic_oauth"]
}

module "oauth2-hermes" {
  source             = "./modules/oauth2_application"
  name               = "Hermes Agent"
  icon_url           = "https://raw.githubusercontent.com/NousResearch/hermes-agent/refs/heads/main/assets/icon-master-dark.svg"
  launch_url         = "https://hermes.${var.public_domain}"
  description        = "Learning Agent"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  slug               = "hermes"
  client_type        = "public"
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_hermes.fields["oidc_id"]
  redirect_uris = [
    "https://hermes.${var.public_domain}/auth/callback",      # Webapp (gateway-served)
    "https://hermes-dash.${var.public_domain}/auth/callback", # standalone dashboard
  ]
}

module "oauth2-immich" {
  source             = "./modules/oauth2_application"
  name               = "Immich"
  icon_url           = "https://github.com/immich-app/immich/raw/main/docs/static/img/favicon.png"
  launch_url         = "https://photos.${var.public_domain}"
  description        = "Photo managment"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.home.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_immich.fields["oidc_id"]
  client_secret      = module.secret_immich.fields["oidc_secret"]
  redirect_uris = [
    "https://photos.${var.public_domain}/auth/login",
    "app.immich:///oauth-callback"
  ]
}

module "oauth2-karakeep" {
  source             = "./modules/oauth2_application"
  name               = "Karakeep"
  icon_url           = "https://raw.githubusercontent.com/karakeep-app/karakeep/refs/heads/main/docs/static/img/favicon.ico"
  launch_url         = "https://karakeep.${var.public_domain}"
  description        = "bookmark managment"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_karakeep.fields["oidc_id"]
  client_secret      = module.secret_karakeep.fields["oidc_secret"]
  redirect_uris      = ["https://karakeep.${var.public_domain}/api/auth/callback/custom"]
}

module "oauth2-litellm" {
  source                       = "./modules/oauth2_application"
  name                         = "LiteLLM"
  launch_url                   = "https://litellm.${var.public_domain}/ui"
  description                  = "LLM Proxy"
  newtab                       = true
  group                        = "AI"
  slug                         = "litellm"
  auth_groups                  = [authentik_group.users.id]
  authorization_flow           = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow            = resource.authentik_flow.provider-invalidation.uuid
  client_id                    = module.secret_litellm.fields["oidc_id"]
  client_secret                = module.secret_litellm.fields["oidc_secret"]
  additional_property_mappings = [authentik_property_mapping_provider_scope.litellm-role.id]
  redirect_uris                = ["https://litellm.${var.public_domain}/sso/callback"]
}

module "oauth2-Mealie" {
  source             = "./modules/oauth2_application"
  name               = "Mealie"
  icon_url           = "https://raw.githubusercontent.com/mealie-recipes/mealie/refs/heads/mealie-next/frontend/static/icons/icon-x64.png"
  launch_url         = "https://mealie.${var.public_domain}"
  description        = "Recipes"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_mealie.fields["oidc_id"]
  client_secret      = module.secret_mealie.fields["oidc_secret"]
  redirect_uris = [
    "https://mealie.${var.public_domain}/login",
    "https://mealie.${var.public_domain}/login?direct=1"
  ]
}

module "oauth2-opencloud" {
  source             = "./modules/oauth2_application"
  name               = "OpenCloud"
  icon_url           = "https://raw.githubusercontent.com/opencloud-eu/docs/refs/heads/main/static/img/oc-favicon.svg"
  launch_url         = "https://opencloud.${var.public_domain}"
  description        = "OpenCloud"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  client_type        = "public"
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = "web"
  # additional_property_mappings = formatlist(authentik_scope_mapping.openid-nextcloud.id)
  redirect_uris = [
    "https://opencloud.${var.public_domain}",
    "https://opencloud.${var.public_domain}/oidc-callback.html",
    "https://opencloud.${var.public_domain}/oidc-silent-redirect.html"
  ]
}

module "oauth2-opencloud-desktop" {
  source             = "./modules/oauth2_application"
  name               = "OpenCloudDesktop"
  launch_url         = "blank://blank"
  auth_groups        = [authentik_group.users.id]
  client_type        = "public"
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = "OpenCloudDesktop"
  redirect_uris = [
    { matching_mode = "regex", url = "http://127.0.0.1(:.*)?" },
    { matching_mode = "regex", url = "http://localhost(:.*)?" }
  ]
}

module "oauth2-opencloud-android" {
  source             = "./modules/oauth2_application"
  name               = "OpenCloudAndroid"
  launch_url         = "blank://blank"
  auth_groups        = [authentik_group.users.id]
  client_type        = "public"
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = "OpenCloudAndroid"
  redirect_uris      = ["oc://android.opencloud.eu"]
}

module "oauth2-opencloud-ios" {
  source             = "./modules/oauth2_application"
  name               = "OpenCloudIOS"
  launch_url         = "blank://blank"
  auth_groups        = [authentik_group.users.id]
  client_type        = "public"
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = "OpenCloudIOS"
  redirect_uris      = ["oc://ios.opencloud.eu"]
}

module "oauth2-opencode" {
  source             = "./modules/oauth2_application"
  name               = "OpenCode"
  icon_url           = "https://opencode.ai/favicon.ico"
  launch_url         = "https://opencode.${var.public_domain}"
  description        = "AI coding agent"
  newtab             = true
  group              = "AI"
  slug               = "opencode"
  client_type        = "confidential"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_opencode.fields["oidc_id"]
  client_secret      = module.secret_opencode.fields["oidc_secret"]
  redirect_uris      = [
    "https://opencode.${var.public_domain}/oauth2/callback",
    "https://opencode-code.${var.public_domain}/oauth2/callback",
  ]
}

module "oauth2-openwebui" {
  source             = "./modules/oauth2_application"
  name               = "Open-WebUI"
  icon_url           = "https://raw.githubusercontent.com/opencloud-eu/docs/refs/heads/main/static/img/oc-favicon.svg"
  launch_url         = "https://opencloud.${var.public_domain}"
  description        = "OpenWebUI"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_openwebui.fields["oidc_id"]
  client_secret      = module.secret_openwebui.fields["oidc_secret"]
  redirect_uris = [
    "https://chat.${var.public_domain}/oauth/oidc/callback"
  ]
}

# Outline: the redirect is /auth/oidc.callback (built from the OIDC plugin id),
# and Authentik's integration guide asks for username-based subjects.
module "oauth2-outline" {
  source             = "./modules/oauth2_application"
  name               = "Outline"
  icon_url           = "https://raw.githubusercontent.com/outline/outline/main/public/images/favicon-32.png"
  launch_url         = "https://outline.${var.public_domain}"
  description        = "Knowledge base"
  newtab             = true
  group              = "AI"
  slug               = "outline"
  sub_mode           = "user_username"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_outline.fields["oidc_id"]
  client_secret      = module.secret_outline.fields["oidc_secret"]
  redirect_uris = [
    "https://outline.${var.public_domain}/auth/oidc.callback"
  ]
}

module "oauth2-paperless" {
  source             = "./modules/oauth2_application"
  name               = "Paperless"
  icon_url           = "https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/dev/resources/logo/web/svg/Color%20logo%20-%20no%20background.svg"
  launch_url         = "https://documents.${var.public_domain}"
  description        = "Documents"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_paperless.fields["oidc_id"]
  client_secret      = module.secret_paperless.fields["oidc_secret"]
  redirect_uris      = ["https://documents.${var.public_domain}/accounts/oidc/authentik/login/callback/"]
}

module "oauth2-Shelfmark" {
  source             = "./modules/oauth2_application"
  name               = "Shelfmark"
  icon_url           = "https://raw.githubusercontent.com/calibrain/shelfmark/refs/heads/main/src/frontend/public/favicon.ico"
  launch_url         = "https://shelfmark.${var.public_domain}"
  description        = "Books"
  newtab             = true
  group              = "Selfhosted"
  auth_groups        = [authentik_group.users.id]
  authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
  invalidation_flow  = resource.authentik_flow.provider-invalidation.uuid
  client_id          = module.secret_shelfmark.fields["oidc_id"]
  client_secret      = module.secret_shelfmark.fields["oidc_secret"]
  redirect_uris      = ["https://shelfmark.${var.public_domain}/api/auth/oidc/callback"]
}

# module "oauth2-pgadmin" {
#   source = "./modules/oauth2_application"
#   name = "PGadmin"
#   icon_url = "https://codeberg.org/forgejo/forgejo/raw/branch/forgejo/public/assets/img/forgejo.svg"
#   launch_url = "https://git.${var.public_domain}"
#   description = "Database Access"
#   newtab = true
#   group = "Infrastructure"
#   auth_groups = [authentik_group.admins.id]
#   authorization_flow = resource.authentik_flow.provider-authorization-implicit-consent.uuid
#   client_id          = module.secret_pgadmin.fields["oidc_id"]
#   client_secret      = module.secret_pgadmin.fields["oidc_secret"]
#   redirect_uris = ["https://git.${var.public_domain}/accounts/oidc/authentik/login/callback/"]
# }
