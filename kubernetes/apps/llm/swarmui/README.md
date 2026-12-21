# SwarmUI

ComfyUI frontend for image generation, split into two pods in the `llm`
namespace. Design + lifecycle:
`docs: outline Homelab/k8s-home-ops/Apps/SwarmUI`

| Pod | Section | Role | GPU |
|---|---|---|---|
| `swarmui` (`app/`) | this app | UI + queue + route (`swarmui.ctec.run`); always up | none |
| `swarmui-backend` (`backend/`) | same Kustomization file | execution worker dispatched via a `Swarm-API-Backend` registration | `nvidia.com/gpu: 1`, `gpu-burst` (500) |
| `imgtagger` (llmkube) | — | tag bursts | `gpu-interactive` (1000), preempts the worker |

`ks.yaml` carries both Flux Kustomizations: `app/` is the always-up central
pod, `backend/` is the GPU worker (own 5Gi PVC, own OCIRepository, `dependsOn`
llmkube so `gpu-burst` exists before the Deployment applies). The dGPU is
arbitrated by priority classes plus the nvidia ModelPool's
`swapPolicy: reclaim-down` (parks imgtagger after 30m idle; warms it on the
next request through the nvidia router). The queue lives in the central pod,
which never restarts during a GPU handoff — so **prompts can be queued while
a tag burst holds the GPU**, and they drain when the worker rebinds.

## Worker access

`https://swarmui-backend.ctec.run` (envoy-internal, LAN/VPN only) reaches the
worker UI directly. It is needed for the one-time installer; afterwards it is
rarely used — day-to-day generation goes through the central UI, which
dispatches to this worker over the cluster-internal backend registration.
`backend/networkpolicy.yaml` admits only the central pod and the gpu-gate, so
using this route again means widening that policy first.

## Manual override

`just swarm <recipe>` drives the imgtagger InferenceService. The nvidia
ModelPool owns the tagger's replicas: a bare `kubectl scale` up is honored
as a slot request, but a bare scale down is reverted — the pool reads an
unmarked zeroed resident as broken and warms it back. Parking goes through
the pool's own drained state instead:

- `tag-down` — park the tagger so the worker can bind. Suspends the
  `llmkube-models` Kustomization (so Flux stops re-asserting `replicas: 1`
  from git), then writes replicas 0 + the pool's `modelpool-drained`
  annotation in one patch — the same state the pool's own reclaim leaves.
  Holds until `tag-up`.
- `tag-up` — warm the tagger (the pool clears the drained mark on the
  activation), wait for Ready, then resume the Kustomization.
- `force-swap` — warm the tagger now, preempting the worker; for when the
  30m idle-reclaim cooldown is too long. Does not touch the suspend state.

The automatic reclaim (`swapPolicy: reclaim-down`, 30m idle) still parks
the tagger on its own. While `llmkube-models` is suspended, Renovate bumps
to model manifests wait — run `tag-up` when done.

## First-boot setup (one-time)

1. Open `https://swarmui-backend.ctec.run` and run the installer (host
   `0.0.0.0`, "Just Yourself with LAN access" equivalent). Persists on the
   worker PVC.
2. In the **central** UI (`https://swarmui.ctec.run` → Server → Backends):
   disable the local ComfyUI backend, add a `Swarm-API-Backend` pointing at
   `http://swarmui-backend.llm.svc.cluster.local:7801`.
3. Test generation from the central UI; confirm it lands in the NFS Output.

Until step 2 is done, the central pod may still try to launch its own local
ComfyUI backend (CPU-side, harmless but useless) — the disable fixes it.

## Alerting

`SwarmUIActive` (app/prometheusrule.yaml) watches
`deployment=swarmui-backend` (the GPU holder) and routes to null + inhibits
the imgtagger down-family while the worker is up — a parked tagger is
intentional. It resolves when a tag burst evicts the worker.

## Data volumes and the ownership guard

Both pods run the same pinned image and share the same NFS
`models`/`output` exports (upstream's Swarm-API-Backend requires identical
model paths on both sides). Their `Data` PVCs are separate — two SwarmUI
instances must never share a `Data` dir. The image's entrypoint
(upstream `launch-standard-docker.sh`) prints "Detected folder ownership
issue" and exits without launching when `/SwarmUI/dlbackend` is
root-owned; the `subPath` directories on both PVCs are kubelet-created as
root, so each section carries a `fix-perms` init container that chowns its
four subPaths to uid/gid 1000 before every pod start. The NFS
`output`/`models` mounts are *not* chowned: `/mnt/smoltank/swarmui/
{output,models}` on `shana` must be writable by uid 1000, or SwarmUI
cannot save its images.
