# prompt2tags

Story/paragraph prompts to Danbooru tag lists via the imgtagger-pool vision
rung, with a web UI. Source: `idea-forge/prompt2tags` (Forgejo); image is
`git.ctec.run/idea-forge/prompt2tags:<commit>` built by the
`idea-forge/container-images` CI from a pinned ref — an image bump is one
VERSION commit there.

Migrated 2026-12-09 from the NAS cluster (`nas-ops`
`selfhosted/prompt2tags`): in the home cluster the app sits next to the
`imgtagger` InferenceService it drives, so scale-on-send uses the pod's own
projected serviceAccount token — no cross-cluster credential, no
PushSecret/ExternalSecret hop. `app/rbac.yaml` grants the serviceAccount
`get` on the `imgtagger` isvc and `get/update/patch` on its scale
subresource, nothing else.

- Host: `prompt2tags.ctec.run` (envoy-internal gateway)
- Image: `git.ctec.run/idea-forge/prompt2tags:2.12.0` (v2.12.0 — the Civitai
  import is its own tab and every resource row can download itself through
  SwarmUI's WebSocket-only downloader; `/civitai` still returns checkpoint +
  LoRAs with weights and download links, and the seed stays off by default
  and never reaches SwarmUI)
- Keys via ExternalSecret: `litellm/imgtags_api_key`,
  `swarmui/settings_upload_token`, `prompt2tags/civitai_api_key`
- History on a 1Gi kopiur PVC at `/data` (`P2T_HISTORY`)
- GPU lifecycle: `/translate` scales imgtagger to 1 before a send, releases
  it after `P2T_IDLE_MINUTES` (30m) idle; header hold/warm/release overrides.
  The residency dot reads the SwarmUI worker (probe) and the tagger
  (1-token completion).

# docs: outline Homelab/home-ops-agent-docs/prompt2tags-releases
# docs: outline Homelab/k8s-home-ops/Apps/SwarmUI
