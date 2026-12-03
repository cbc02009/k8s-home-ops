#!/usr/bin/env bash
# pg-quiesce.sh — scale all main-postgres consumers down/up for a maintenance window.
#
# Targets verified live 2026-11-25: apps whose env/config points at the CNPG
# `postgres` cluster (postgres-rw.databases.svc / postgres.ctec.run).
# NOT included (different clusters, verified): immich -> postgres-immich,
# litellm/memini/open-webui/coder -> postgres-ai. Everything else in
# default/home (plex, qbittorrent, seerr, karakeep, frigate, ...) has no postgres.
#
# Usage: ./pg-quiesce.sh down|up|status
#
# Mechanism:
#   down: suspend the app's Flux Kustomization + HelmRelease (so nothing
#         re-applies replicas mid-window), delete the zeroscaler HPA if one
#         exists (kubectl scale does not stick against a live HPA), record
#         current replicas, scale deployments to 0, suspend the backup cronjob.
#   up:   scale back to recorded replicas, unsuspend cronjob, resume Flux.
#         Flux reconcile then re-creates the HPAs (min=0/max=1, by design).
#
# Requires: kubectl, flux, a kubeconfig with cluster-admin.
set -euo pipefail
STATE_FILE="${PG_STATE_FILE:-${TMPDIR:-/tmp}/pg-quiesce-state.tsv}"
# Toggle optional targets with INCLUDE_GATUS=0 / INCLUDE_PGADMIN=0
INCLUDE_GATUS="${INCLUDE_GATUS:-1}"
INCLUDE_PGADMIN="${INCLUDE_PGADMIN:-1}"
# ns: deployments (live-verified names)
TARGETS=(
  "default:animarr atuin lidarr mealie prowlarr radarr sonarr spoolman"
  "security:authentik-server authentik-worker"
  "home:home-assistant"
)
[ "$INCLUDE_GATUS" = "1" ] && TARGETS+=("observability:gatus")
[ "$INCLUDE_PGADMIN" = "1" ] && TARGETS+=("databases:pgadmin")
# apps with a zeroscaler HPA (min=0/max=1) — HPA must go before scaling
HPA_APPS=("default:animarr" "default:lidarr" "default:radarr" "default:sonarr")
# HelmRelease names are the app names, in the same namespaces
CRONJOB_NS="databases"; CRONJOB="postgres-backup"
hr_name() { echo "$1"; }   # Kustomization + HelmRelease share the app name
flux_suspend() { flux suspend kustomization "$1" -n "$2" >/dev/null 2>&1 || true; \
                 flux suspend helmrelease "$1" -n "$2" >/dev/null 2>&1 || true; }
flux_resume()  { flux resume helmrelease "$1" -n "$2" >/dev/null 2>&1 || true; \
                 flux resume kustomization "$1" -n "$2" >/dev/null 2>&1 || true; }
do_down() {
  : > "$STATE_FILE"
  for entry in "${TARGETS[@]}"; do
    ns="${entry%%:*}"; deploys="${entry#*:}"
    app="${deploys%% *}"                       # ks/hr name = first deploy's app
    echo "== $ns: suspending flux ($(hr_name "$app"))"
    flux_suspend "$(hr_name "$app")" "$ns"
  done
  for hp in "${HPA_APPS[@]}"; do
    ns="${hp%%:*}"; name="${hp#*:}"
    if kubectl -n "$ns" get hpa "$name" >/dev/null 2>&1; then
      echo "== deleting HPA $ns/$name (recreated by Flux on resume)"
      kubectl -n "$ns" delete hpa "$name"
    fi
  done
  for entry in "${TARGETS[@]}"; do
    ns="${entry%%:*}"; deploys="${entry#*:}"
    for d in $deploys; do
      cur="$(kubectl -n "$ns" get deploy "$d" -o jsonpath='{.spec.replicas}' 2>/dev/null || echo 0)"
      echo "$ns $d $cur" >> "$STATE_FILE"
      [ "$cur" != "0" ] && echo "== scaling $ns/$d ($cur -> 0)"
      kubectl -n "$ns" scale deploy "$d" --replicas=0
    done
  done
  echo "== suspending backup cronjob $CRONJOB_NS/$CRONJOB"
  flux_suspend "$CRONJOB" "$CRONJOB_NS"
  kubectl -n "$CRONJOB_NS" patch cronjob "$CRONJOB" --type=merge \
    -p '{"spec":{"suspend":true}}'
  echo
  echo "Down. State saved to $STATE_FILE"
  echo "Next: take the pre-restore dump, run the restore, then './pg-quiesce.sh up'."
}
do_up() {
  if [ -f "$STATE_FILE" ]; then
    while read -r ns d replicas; do
      echo "== scaling $ns/$d ($replicas)"
      kubectl -n "$ns" scale deploy "$d" --replicas="$replicas" 2>/dev/null \
        || echo "   (gone or already managed by flux: $ns/$d)"
    done < "$STATE_FILE"
  else
    echo "!! no state file — scaling all targets to 1"
    for entry in "${TARGETS[@]}"; do
      ns="${entry%%:*}"; deploys="${entry#*:}"
      for d in $deploys; do kubectl -n "$ns" scale deploy "$d" --replicas=1 || true; done
    done
  fi
  echo "== unsuspending backup cronjob"
  kubectl -n "$CRONJOB_NS" patch cronjob "$CRONJOB" --type=merge \
    -p '{"spec":{"suspend":false}}'
  for entry in "${TARGETS[@]}"; do
    ns="${entry%%:*}"; deploys="${entry#*:}"
    app="${deploys%% *}"
    echo "== resuming flux $ns/$(hr_name "$app") (recreates HPAs min=0/max=1)"
    flux_resume "$(hr_name "$app")" "$ns"
  done
  flux_resume "$CRONJOB" "$CRONJOB_NS"
  echo; echo "Up. Flux reconcile will settle replicas; HPAs return via the HelmReleases."
  do_status
}
do_status() {
  echo "NAMESPACE  DEPLOYMENT            REPLICAS  FLUX-SUSPENDED"
  for entry in "${TARGETS[@]}"; do
    ns="${entry%%:*}"; deploys="${entry#*:}"
    app="${deploys%% *}"
    susp="$(kubectl -n "$ns" get kustomization "$(hr_name "$app")" \
      -o jsonpath='{.spec.suspend}' 2>/dev/null || echo '-')"
    for d in $deploys; do
      reps="$(kubectl -n "$ns" get deploy "$d" \
        -o jsonpath='{.spec.replicas}/{.status.readyReplicas}' 2>/dev/null || echo 'gone')"
      printf '%-10s %-21s %-9s %s\n' "$ns" "$d" "${reps:-?}" "$susp"
    done
  done
  printf 'cronjob %s/%s suspend: %s\n' "$CRONJOB_NS" "$CRONJOB" \
    "$(kubectl -n "$CRONJOB_NS" get cronjob "$CRONJOB" -o jsonpath='{.spec.suspend}')"
}
case "${1:-}" in
  down)  do_down ;;
  up)    do_up ;;
  status) do_status ;;
  *) echo "usage: $0 down|up|status" >&2; exit 1 ;;
esac
