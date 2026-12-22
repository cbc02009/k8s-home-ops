module "onepassword_item_volsync" {
  source = "github.com/bjw-s/terraform-1password-item?ref=main"
  vault  = "k8s-home-ops"
  item   = "volsync"
}

# Orphaned key from the retired volsync S3 bucket (module removed 2026-04); imported so tofu owns it.
resource "garage_key" "volsync" {
  name              = "volsync"
  id                = module.onepassword_item_volsync.fields["access_key"]
  secret_access_key = module.onepassword_item_volsync.fields["secret_key"]
}
