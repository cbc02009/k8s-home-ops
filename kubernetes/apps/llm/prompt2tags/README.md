# prompt2tags

Web UI for the prompt2tags story/image → Danbooru-tags converter
(idea-forge/prompt2tags on Forgejo), deployed in-cluster so it is reachable
from any LAN device at <https://prompt2tags.ctec.run> via the envoy-internal
gateway.

## Layout

- `app/configmap.yaml` — GENERATED: `prompt2tags.py` + `tagfit.py` verbatim
  from the Forgejo repo (source repo/commit/version recorded in annotations).
  Do not hand-edit; regenerate from the source repo on release and update the
  annotation commit. The app loads `tagfit.py` from its own directory, so both
  files must ship together.
- `app/helmrelease.yaml` — app-template Deployment: stock `python:3.13-alpine`
  image, script mounted read-only from the ConfigMap at `/app`, history file
  on the kopiur PVC at `/data` (via the script's `P2T_HISTORY` env override),
  probes on `GET /health`, route to the `envoy-internal` gateway.
- `app/externalsecret.yaml` — no new 1Password items; pulls
  `litellm`/`imgtags_api_key` and `swarmui`/`settings_upload_token` through
  the existing `onepassword-connect` store into `prompt2tags-secret`.
- The pod runs the same single hardcoded lanes as the laptop: LLM at
  `litellm.ctec.run/v1` · `imgtagger-pool`, SwarmUI bridge at
  `https://swarmui.ctec.run`.

## No auth

The UI is unauthenticated by design; the route is attached to the
envoy-internal gateway only (LAN/internal reachability, same class as
Forgejo). Anyone on the LAN can spend LLM tokens and trigger SwarmUI
generations through it.

## Upgrading the script

Bump in the Forgejo repo first (direct push to main is the established
practice there), then:

1. Regenerate `app/configmap.yaml` from the new `prompt2tags.py`/`tagfit.py`.
2. Update the three `prompt2tags.idea-forge/*` annotations (commit, version).
3. Validate: `kustomize build kubernetes/apps/llm/prompt2tags` + repo gates.
4. Flux applies; Reloader rolls the pod when the ConfigMap changes.
