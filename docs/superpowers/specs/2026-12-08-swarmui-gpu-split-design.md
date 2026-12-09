# SwarmUI / imgtagger GPU cooperation redesign

**Status:** approved in conversation with the user, 2026-12-08
**Scope:** kubernetes/apps/llm/{swarmui,llmkube,prompt2tags} + idea-forge/prompt2tags
**Ordering contract:** ship in two phases. Phase 1 (worker/central split) is a
prerequisite of Phase 2 (prompt2tags scale integration); prompt2tags
scale-on-send is *tested* only against the Phase-1 topology.

## Intent and why

Today, one SwarmUI pod = UI + queue + GPU engine. Because that pod requests
`nvidia.com/gpu: 1`, running the imgtagger (llmkube InferenceService,
Qwen3-VL-8B, ~10.3 GB resident) means scaling SwarmUI to 0 — the UI and its
queue die with the engine. The user wants:

1. The UI to stay up (and keep queueing prompts) while the tagger runs.
2. The tagger to hold the GPU **by default**, with the image worker as the one
   that gets preempted. Rationale: the tagger model is small (~10.3 GB) and
   loads fast; SDXL loads slow, and the tag burst wins over a dead in-flight
   image.
3. prompt2tags to drive the tagger's scale up/down itself, via RBAC, so no
   manual kubectl is needed.

## Goals / non-goals / anti-goals

**Goals**

- SwarmUI central UI pod: `replicas: 1` committed, no GPU request, no priority
  class, no runtimeClass — schedulable anywhere, always up.
- New worker pod `swarmui-backend` = second SwarmUI instance, same image, NFS
  models mounted identically, committed **at replicas: 1** in git. It is the
  default GPU holder: whenever the tagger is down, the worker's pod holds the
  GPU; when the tagger preempts it, its pod goes Pending and binds again
  automatically the moment the GPU frees. No manual scaling, ever.
- Preemption direction: **imgtagger preempts the worker.** imgtagger at
  priority 1000 (`gpu-interactive`), worker at a new `gpu-burst` PriorityClass
  (value 500, PreemptLowerPriority) so imgtagger always wins when scaled up.
- prompt2tags scales imgtagger via a dedicated Role/serviceAccount:
  scale-on-send + idle-release timer + manual hold/release toggle in the UI.
- Keep: the mahoro-ai SSH push path, PR review board flow, kopiur PVC +
  snapshots, pre-commit + flate validation.

**Non-goals (v1)**

- No KEDA/queue-depth autoscaling (phase 3 possibility later).
- No SwarmUI fork; use upstream `Swarm-API-Backend` registration.
- No time-slicing; the GPU stays exclusively allocated, one heavy pod at a
  time.

**Known risk, spike first**

- llmkube operator tolerance of `replicas: 0` on the imgtagger InferenceService,
  **and what re-asserts `spec.replicas` at runtime.** Three writers could
  fight the scale subresource: (a) the llmkube operator reconciling
  `spec.replicas`, (b) the `llmkube-models` Flux Kustomization re-applying
  `imgtagger.yaml` on its reconcile interval (a mid-session re-apply would
  silently undo a scale-down/up and kill a running tag batch), (c) the
  nvidia ModelPool (`swapPolicy: reclaim`). Candidate manifest form that
  sidesteps (b): **omit `spec.replicas` from `imgtagger.yaml` entirely**
  so git never asserts the field and runtime (operator default +
  scale-subresource callers) owns it — but this only works if the
  operator's default-when-absent is sane and SSA field ownership behaves.
  Spike: on the live cluster, prove empirically which writer re-asserts
  the field (scale it down, watch it across a Kustomization reconcile
  interval, check events + field ownership), and read the llmkube source
  (defilantech/LLMKube, open source) for how `spec.replicas` absent vs 0
  is reconciled. Fallback (plan B) if 0-in-git fights: keep `replicas: 1`
  in the manifest and drive up/down purely via `kubectl scale isvc` /
  the scale subresource from prompt2tags, accepting the Kustomization
  re-apply hazard and shortening the Kustomization's exposure (or
  dropping `replicas` there anyway if the spike shows SSA does not
  re-assert it).

## Approaches considered

1. **Co-residency via time-slicing + VRAM arbitration** — rejected: loses
   PriorityClass preemption, OOM risk on hi-res, most moving parts.
2. **SwarmUI central/worker split, worker preempts tagger** — right shape,
   wrong preemption direction for this user's usage (tagger should win).
3. **Both workloads ephemeral, no code changes** — rejected: no queueing
   during tagging; every run touches kubectl.
4. **#2 reshaped by the user's inversion: worker holds GPU by default;
   tagger preempts.** Chosen. It also deletes the suspend/resume dance
   entirely: the central pod is always up, and once the tagger scales down,
   the worker's Deployment schedules its Pending replacement pod
   automatically — no `just swarm` command and no Flux suspend/resume needed
   for the worker either.

## Design questions — resolved

1. **Game sessions:** none — the "yield to default-priority game sessions" line
   is a holdover from a copied repo. The ladder stays as designed:
   tagger `gpu-interactive` (1000) > worker `gpu-burst` (500).
2. **imgtags key consumers:** prompt2tags only. No other caller hard-fails
   when the tagger parks.

## Spike result (2026-12-09, live cluster): the ModelPool owns spec.replicas

managedFields on the live isvc: `kustomize-controller` (Apply) owns every
spec field **except** `f:spec.replicas`; **`llmkube-modelpool` (Update)
owns `f:spec.replicas`**. The Kustomization never re-asserts replicas
(it doesn't manage the field, despite `replicas: 1` sitting in
imgtagger.yaml), and the operator only writes status. The writer that
scaled the spike's manual scale-down back up was the **nvidia ModelPool**
(`swapPolicy: reclaim` + `default: imgtagger` = "always resident" —
reclaim returns the slot to its default member on idle).

**Consequence:** no external scale-down can stick while the pool owns
the field under `reclaim`. Neither plan A (replicas in git) nor plan B
(subresource-only writes) is viable as originally drawn.

**Resolution — use the operator's own release policy.** llmkube ships
`swapPolicy: reclaim-down` (validated in the CRD, tested in #1896, #1942,
#2240, #2578): *releases the slot to zero on idle; must be combined with
no `default`*. Changing nvidia-pool.yaml to `reclaim-down` (drop
`default: imgtagger`, keep/tune `reclaimAfter`) makes the pool itself
park imgtagger after idle and free the GPU — the scale-down becomes the
pool's native behavior instead of a fight, and the router's swap
machinery (swapBudget 240s) warms imgtagger on the next request, evicting
the worker as designed. PR A therefore also rewrites the pool manifest;
PR B's prompt2tags RBAC shrinks to a hold/keep-alive concern (preventing
idle-reclaim mid-batch), possibly no scale verb at all — pending
verification that router-triggered warm-up works against the eviction
worker topology. The isvc's `idleTimeoutSeconds: 86400` becomes moot
(the pool's reclaimAfter is the idle dial) and should be dropped or
drastically shortened in PR A.

## Phase 2 topology reality (verified 2026-12-09)

The live prompt2tags deployment is **not** in this repo's cluster: it runs
from the NAS cluster (`nas-ops` repo, `kubernetes/apps/selfhosted/
prompt2tags`, `https://prompt2tags.cnas.dev`, image-based via
`idea-forge/container-images`, pinning prompt2tags 2.9.1). Its lanes
(litellm.ctec.run, swarmui.ctec.run) point at this cluster over the LAN.
Consequences:

- The in-cluster serviceAccount-token design above cannot engage from the
  NAS pod — its SA token belongs to the wrong cluster. As deployed,
  scale-on-send is honestly inert (`/gpu-status` reports
  `scale.available: false, reason: "no serviceAccount token mounted"`),
  and this is harmless until Phase 1 makes the tagger park by default.
- The configmap-based home-ops app dir on branch `feat/prompt2tags-app`
  (PR #6395) is superseded by the NAS deployment's image-based pattern.
  Either #6395 is closed, or it is reworked to the image-based pattern
  as a *migration* — user decision, see below.
- Resolution options: **(a) migrate** prompt2tags to this cluster
  (rework #6395 to image-based, native SA + RBAC, retire the nas-ops
  copy, URL moves cnas.dev → ctec.run); or **(b) remote mode**: keep NAS
  hosting, extend `p2t/gpuscale.py` with a remote-API mode driven by an
  ESO-injected home-ops credential scoped to the scale verb. (b) keeps
  the URL but adds a long-lived cross-cluster credential; (a) is cleaner
  but retires fresh nas-ops work. Decision pending the user; nothing
  here blocks Phase 1.

# Phase 1 — the split

## Topology

```
[SwarmUI central]  --HTTP-->  [SwarmUI worker] --CUDA--> dGPU (mayne)
 no GPU request               gpu:1, runtimeClass nvidia
 replicas:1 committed         replicas:1 committed (default GPU holder)
 no priority class            priorityClass gpu-burst (500)
 any schedulable node         nodeSelector topology.kubernetes.io/dgpu
                              + llm-workload toleration
 keeps route, URL, PVC(Data)  own small PVC (its Data), no route
 NFS Models + Output mounts   same NFS Models + Output mounts
```

Both pods run the same custom image `ghcr.io/cbc02009/swarmui` at the pinned
digest the current HelmRelease uses, so the worker honors the same models
(file paths must match identically for `Swarm-API-Backend` — satisfied by
sharing the NFS models mount).

## Repo changes

- **`kubernetes/apps/llm/swarmui/`**: HelmRelease edited — `replicas: 1`;
  `nvidia.com/gpu` requests/limits removed; `priorityClassName` +
  `runtimeClassName` removed from `defaultPodOptions`; the fix-perms init
  container stays; memory request re-tuned (no more 10.5Gi GPU-adjacent
  sizing; modest UI pod request). README rewritten for the new topology.
- **New `kubernetes/apps/llm/swarmui-backend/`** app dir (ks.yaml +
  HelmRelease + ocirepository.yaml), kopiur component for a small (~5Gi)
  PVC, `gpu-burst` PriorityClass registered in the app's kustomization
  `resources:` (a PriorityClass no kustomization references is inert), GPU
  request + nvidia runtimeClass + dgpu nodeSelector + llm-workload
  toleration, committed parked at `replicas: 0`, ClusterIP service only,
  no route. Registered in `kubernetes/apps/llm/kustomization.yaml`.
- **`kubernetes/apps/llm/swarmui/mod.just`**: no longer the GPU switch. The
  worker is not manually scaled at all in steady state — its pod exists
  whenever the GPU is free. Keep the module only if a manual worker toggle
  proves necessary after live testing; delete otherwise.
- **`kubernetes/apps/llm/llmkube/models/imgtagger.yaml`**: InferenceService
  `priorityClassName` flips from `gpu-preemptible` to `gpu-interactive`
  (the tagger becomes the preemptor). This file is outside the swarmui
  dirs but is part of PR A — the priority flip and the worker's new
  `gpu-burst` class must land together.
- **PriorityClass hygiene**: `gpu-interactive` (1000) stays owned by
  imgtagger; `gpu-burst` is new, owned by the worker. Both must be
  referenced by a kustomization to exist.
- **OPEN (see Design questions):** whether the default-priority game-session
  tier must keep winning the GPU changes this ladder — if yes, the tagger
  cannot sit above it and the values change (see Design questions).

## Backend registration (one-time, on the central pod)

1. Bring the worker up by committing it at `replicas: 1` in the PR itself —
   on merge/apply it schedules (and, after the imgtagger priority flip has
   applied, goes Pending behind the tagger as designed). Expect one
   transient GPU swap during convergence: if the worker pod is created
   while imgtagger still carries its old `gpu-preemptible` class, the
   worker briefly evicts it; once `imgtagger.yaml` applies
   `gpu-interactive`, the tagger takes the GPU back and the worker parks
   Pending. No Flux suspend/resume is involved — the worker is never
   manually scaled again.
2. Worker first boot: host `0.0.0.0`, "LAN access" equivalent, headless
   (no installer UI in the container path — pre-seed its settings via its
   Data PVC or env if the stock image demands interactive first-boot;
   spike this).
3. On the central pod (Server → Backends, or its settings file on the
   central PVC): disable the local ComfyUI backend, add one
   `Swarm-API-Backend` pointing at `http://swarmui-backend.llm.svc:7801`.
4. Verify: test generation from the central UI round-trips through the
   worker and lands in the NFS Output mount.

## Lifecycle after Phase 1

- Steady state: central up; worker committed at 1 — its pod holds the GPU
  whenever the tagger is down, and sits Pending while the tagger is up;
  tagger parked at 0 replicas (plan-A) or scaled down (plan-B).
- User wants to tag: prompt2tags (Phase 2) or `just tag up` scales the
  imgtagger isvc to 1 → kubelet evicts the worker pod (worker = 500 <
  tagger = 1000) → tagger loads (~minutes).
- Tag session ends: scale to 0 (Phase 2 idle-release timer does this
  automatically; plan-B fallback keeps it manual) → tagger pod goes away →
  worker's Pending replacement pod binds the GPU and reloads SDXL.
- During the whole cycle the central UI accepts prompts; the queue drains
  when the worker returns. In-flight images die at eviction — accepted,
  user-triggered.

## Phase 1 verification

- flate test + diff on kubernetes/flux/cluster (repo gates).
- **Spike/live-test item: queue persistence.** Verify upstream behavior —
  with the worker pod evicted (or scaled away), the central UI must hold
  queued jobs for the unreachable `Swarm-API-Backend` and drain them when
  it returns. If SwarmUI instead fails jobs against an offline backend,
  the topology does not deliver the queueing goal and the plan reopens.
- Live: worker parked → central up with no GPU request → tagger up
  preempts worker → tagger down → worker auto-returns → central UI queues
  during the cycle → test generation lands in NFS output.

# Phase 2 — prompt2tags drives the tagger

## Forgejo side (idea-forge/prompt2tags; direct push to main is that
repo's practice, then regenerate the ConfigMap here)

In `prompt2tags.py`'s stdlib HTTP handler:

- **Scale-on-send**: before the LLM call on `/translate`, ensure the
  imgtagger isvc has `spec.replicas >= 1`; if it was 0, scale it up and
  poll the isvc/pod readiness until healthy or timeout (surface an honest
  error, never a fake answer). Auth: the pod's own serviceAccount token
  via the standard in-cluster env vars (`KUBERNETES_SERVICE_HOST`,
  token file at `/var/run/secrets/.../token`, CA bundle) — stdlib
  `urllib` + `ssl` only, no kubernetes client lib (the image is
  `python:3.13-alpine`, read-only rootfs).
- **Idle-release**: after a successful send, don't scale down immediately.
  Start/restart an N-minute idle timer (default 30m); each new send resets
  it; when it fires, scale the isvc to 0. Expose the timer as a query
  param (`?keep=30`) for long batches.
- **Manual hold/release toggle** in the web UI: a button that scales the
  isvc 1/0 directly ("GPU: hold / release"). This is the override for
  batch runs and for parking the GPU when automation misjudges.
- All three paths call one internal helper with the same RBAC-scoped
  client; failures are loud (HTTP 5xx on the API path, banner in the UI).

## k8s side (this repo, same PR as the ConfigMap regen)

- prompt2tags HelmRelease gains a dedicated serviceAccount + Role (the
  gatus app in this repo is the pattern):

  ```yaml
  rbac:
    roles:
      imgtagger-scaler:
        type: Role
        rules:
          - apiGroups: ["inference.llmkube.dev"]
            resources: ["inferenceservices", "inferenceservices/scale"]
            verbs: ["get", "update", "patch"]
    bindings:
      imgtagger-scaler:
        type: RoleBinding
        roleRef:
          kind: Role
          name: imgtagger-scaler
        subjects:
          - identifier: prompt2tags
  serviceAccount:
    prompt2tags: {}
  ```

  Namespaced to `llm`; touches only the imgtagger isvc's scale
  subresource. Controllers reference the serviceAccount by name.
- The deployment runs non-root already (uid 568); serviceAccount token
  automount works as-is. Verify automount wiring under app-template
  (controller-level `serviceAccount` field) during implementation.

## Security note (accepted by design)

prompt2tags is LAN-open by design (no auth; anyone on the LAN can already
spend LLM tokens and trigger generations). Granting it scale verbs extends
that: anyone on the LAN can park/unpark the GPU. Blast radius is
annoyance-grade, not data-grade; accepted in this design rather than
papered over later. If it ever matters, the fix is auth on prompt2tags,
not narrower RBAC.

## Phase 2 verification

- Role binds; `kubectl auth can-i --as=system:serviceaccount:llm:prompt2tags
  update inferenceservices.inference.llmkube.dev -n llm` → yes.
- From the prompt2tags UI: send → tagger scales up → translation returns
  real output → idle timer fires → tagger scales down → worker returns.
- Toggle button: hold during a 40-image batch; release afterward.
- Worker central split (Phase 1) must be live and green before any of
  this is tested; scale-on-send is never tested against the old
  single-pod topology.

# Rollout plan

Two PRs, in order:

1. **PR A (Phase 1)**: swarmui central edit + new swarmui-backend app +
   priority classes + README + mod.just cleanup. Spike items inside this
   PR's branch, before merge: (a) llmkube operator vs isvc `replicas: 0`
   (drift check), (b) worker headless first boot. Merge only after a live
   test session on the cluster proves the full lifecycle.
2. **PR B (Phase 2)**: Forgejo prompt2tags bump (scale-on-send + timer +
   toggle) → regenerate ConfigMap → RBAC wiring in the same PR. Merge
   after live verification against the Phase-1 topology.

Both go through the PR review board (`default` board, one card per PR) as
usual; the user merges.
