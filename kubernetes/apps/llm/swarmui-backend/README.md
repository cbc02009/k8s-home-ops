# swarmui-backend

The GPU execution worker of the split SwarmUI topology. Runs the **same**
`ghcr.io/cbc02009/swarmui` image as the central UI pod (`../swarmui`), but
this pod is the one that requests `nvidia.com/gpu: 1` and does inference. The
central pod holds the UI, the queue, and the route; this worker only executes.

## Arbitration (who owns mayne's dGPU)

| Workload | PriorityClass | value | role |
|---|---|---|---|
| imgtagger (llmkube) | `gpu-interactive` | `1000` | tag bursts; preempts this worker |
| swarmui-backend | `gpu-burst` | `500` | default GPU holder; image generation |
| swarmui (central) | — | — | no GPU request; never competes |

- The nvidia ModelPool (`../llmkube/models/nvidia-pool.yaml`) now runs
  `swapPolicy: reclaim-down`: after `reclaimAfter` (30m) of tagger idleness
  the pool itself releases imgtagger to zero replicas, freeing the GPU. This
  pod's Deployment then schedules its Pending pod automatically — **no
  suspend/scale/resume dance exists anymore**; nothing here is manually
  scaled.
- Manual override lives on the central app: `just swarm force-swap` /
  `just swarm tag-down` scale the imgtagger isvc directly (the pool honors
  outside scales as slot requests). Design + lifecycle:
  `docs: wikindie Homelab/k8s-home-ops/Apps/SwarmUI`
- When a tag burst arrives (router warm-up), imgtagger's higher priority
  evicts this pod. In-flight images die; everything queued in the central UI
  survives and drains when the worker returns.

## Layout

- `app/helmrelease.yaml` — app-template Deployment, same pinned image digest
  as central, `gpu: 1` + `runtimeClassName: nvidia` + dgpu nodeSelector +
  `llm-workload` toleration, `fix-perms` init container (same subPath chown
  repair as central), ClusterIP service on 7801, **no route**.
- `app/ocirepository.yaml` — app-template 5.3.0, cosign-verified.
- The kopiur component supplies this app's own 5Gi PVC (`swarmui-backend`,
  ceph-block, snapshots + restore). Its `Data` must be separate from the
  central pod's — two SwarmUI instances must never share a `Data` dir.
- `Models` and `Output` mount the **same NFS exports** as central
  (`smoltank/swarmui/{models,output}` on shana). Upstream's Swarm-API-Backend
  requires identical model paths on both sides; the shared mount satisfies
  that for free.

## First-boot setup (one-time, after first apply)

1. `kubectl port-forward svc/swarmui-backend -n llm 7801:7801` → open
   `http://localhost:7801` → run the installer (host `0.0.0.0`, "Just
   Yourself with LAN access" equivalent). Persists on the worker PVC.
2. In the **central** UI (`https://swarmui.ctec.run` → Server → Backends):
   disable the local ComfyUI backend, add a `Swarm-API-Backend` pointing at
   `http://swarmui-backend.llm.svc.cluster.local:7801`.
3. Verify: queue a test generation in the central UI; confirm it round-trips
   through this worker and lands in the NFS Output.

Until step 2 is done, the central pod may still try to launch its own local
ComfyUI backend (CPU-side, harmless but useless) — the disable fixes it.
