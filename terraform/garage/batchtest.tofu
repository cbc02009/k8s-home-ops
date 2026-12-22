module "s3_batchtest" {
  source      = "./modules/garage"
  vault       = "k8s-home-ops"
  bucket_name = "batchtest"
  # The OP provider converts the fields with toLower!
  access_key = "access_key"
  secret_key = "secret_key"
}
