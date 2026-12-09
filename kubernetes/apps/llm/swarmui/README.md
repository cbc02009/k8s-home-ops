# SwarmUI

ComfyUI frontend for image generation, split into two pods in the `llm`
namespace. Design + lifecycle:
`docs: wikindie Homelab/k8s-home-ops/Apps/SwarmUI`

| Pod | Role | GPU |
|---|---|---|
| `swarmui` (this app) | UI + queue + route (`swarmui.ctec.run`); always up, `replicas: 1` | none |
| `swarmui-backend` (sibling app) | execution worker dispatched via a `Swarm-API-Backend` registration | `nvidia.com/gpu: 1`, `gpu-burst` (500) |
| `imgtagger` (llmkube) | tag bursts | `gpu-interactive` (1000), preempts the worker |

The dGPU is arbitrated by priority classes plus the nvidia ModelPool's
`swapPolicy: reclaim-down` (parks imgtagger after 30m idle; warms it on the
next request through the nvidia router). The queue lives in this pod, which
never restarts during a GPU handoff — so **prompts can be queued while a
tag burst holds the GPU**, and they drain when the worker rebinds.

## Manual override

`just swarm <recipe>` drives the imgtagger InferenceService directly —
manual scales are honored by the nvidia ModelPool as external slot
requests (never reverted):

- `force-swap` — warm the tagger now, preempting the worker; for when the
  30m idle-reclaim cooldown is too long. Waits for tagger Ready.
- `tag-down` — park the tagger immediately so the worker can bind.
- `tag-up` — warm the tagger without waiting for readiness.

## Post-apply setup (one-time)

1. Port-forward the **worker** once and run its installer (see
   `../swarmui-backend/README.md`).
2. Server → Backends in this UI: disable the local ComfyUI backend, add a
   `Swarm-API-Backend` → `http://swarmui-backend.llm.svc.cluster.local:7801`.
3. Test generation from this UI; confirm it lands in the NFS Output.

## Alerting

`SwarmUIActive` (prometheusrule.yaml) watches `deployment=swarmui-backend`
(the GPU holder) and routes to null + inhibits the imgtagger down-family
while the worker is up — a parked tagger is intentional. It resolves when
a tag burst evicts the worker.

## Data volume and the ownership guard

The SwarmUI image's entrypoint (upstream `launch-standard-docker.sh`) prints
"Detected folder ownership issue" and exits without launching when
`/SwarmUI/dlbackend` is root-owned — a guard left over from the image running
as root inside the container. The four `subPath` directories on the `swarmui`
PVC (20Gi, `ceph-block`, kopiur snapshots/restore) are created by the kubelet
as root, and the pod's `fsGroup` is not applied to subPath subdirectories, so
a `fix-perms` init container (runs as root, the image's own `fixch` repair)
chowns those four subPaths to the app's uid/gid before every pod start. The
NFS `output`/`models` mounts are *not* chowned:
`/mnt/smoltank/swarmui/{output,models}` on `shana` must be owned by (or
writable by) uid 1000, or SwarmUI will not be able to save its images. The
worker app carries the identical guard on its own PVC.
