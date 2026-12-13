output "fields" {
  description = "A map of all fields that are available in the 1Password Item"
  sensitive   = true
  # The 1Password provider only exposes fields inside sections (root-level custom fields are not returned by onepassword_item; 1Password/terraform-provider-onepassword#337) - always place custom fields (e.g. oidc_id, oidc_secret) in a section.
  value = merge(
    {
      username = data.onepassword_item.item.username
      password = data.onepassword_item.item.password
    },
    merge([
      for section in data.onepassword_item.item.section : merge([
        for field in section.field :
        {
          "${field.label}" = field.type == "CONCEALED" ? sensitive(field.value) : field.value
        }
      ]...)
    ]...)
  )
}
