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
`backend/networkpolicy.yaml` admits only the central pod and the gpu-arbiter, so
using this route again means widening that policy first.

## Manual override

None: imgtagger's replicas and the `gpu-slot` Lease accept writes only from
gpu-arbiter (`ValidatingAdmissionPolicy` `gpu-arbiter-imgtagger-writers` /
`gpu-arbiter-lease-writers`, in `llm/gpu-arbiter/app/admission.yaml`). Ask the
reservation lane instead — the `gpu_lease_*` MCP tools or `gpuctl` — with
`class: interactive` to warm the tagger now and `class: batch` to park it.
The nvidia ModelPool still reclaims an idle tagger on its own
(`swapPolicy: reclaim-down`, 30m idle).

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
