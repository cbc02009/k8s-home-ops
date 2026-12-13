# Generic per-zone Cloudflare DNS module: resolves the zone by name via the API (no hardcoded zone IDs) and manages exactly the records passed in `records` - records owned by external-dns/cert-manager must NOT be added here (tofu would fight those managers).

locals {
  zone_id = data.cloudflare_zone.zone.zone_id

  fqdns = {
    for key, rec in var.records : key => (
      rec.name == "@" ? var.zone_name : "${rec.name}.${var.zone_name}"
    )
  }
}

data "cloudflare_zone" "zone" {
  filter = {
    name = var.zone_name
  }
}

resource "cloudflare_dns_record" "records" {
  for_each = var.records

  zone_id  = local.zone_id
  name     = local.fqdns[each.key]
  type     = each.value.type
  content  = each.value.content
  ttl      = each.value.ttl
  proxied  = try(each.value.proxied, null)
  priority = try(each.value.priority, null)
  comment  = try(each.value.comment, null)
}

output "zone_id" {
  description = "Resolved Cloudflare zone ID."
  value       = local.zone_id
}

output "record_ids" {
  description = "Live record IDs per record key (populated once imported/applied)."
  value       = { for key, rec in cloudflare_dns_record.records : key => rec.id }
}
