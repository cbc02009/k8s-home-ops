# forgejo → dev namespace cutover runbook

Moves forgejo + the forgejo-runner from `default` into the new `dev`
namespace. The PR carrying `kubernetes/apps/dev/` is step 3; everything
else is live-cluster action around the merge.

## How the data moves

| Volume | Mechanism | Why |
|---|---|---|
| `forgejo` (10Gi, git repos/LFS-adjacent app data) | kopiur cross-namespace `Restore`, identity pinned `forgejo@default:/pvc/forgejo` (verified on the live Snapshot CRs) | kopiur-backed, hourly snapshots; the mover hydrates the new dev PVC from the kopia repository. No user-side storage surgery; the default-ns PVC stays intact until cleanup. Precedent: the ai→llm rename (5 cross-ns restores). |
| `forgejo-conf` (1Gi, app.ini / ssh config) | **LOST during cutover — fresh volume by design.** The old conf PV was deleted with reclaim policy `Delete` because step 4 was skipped; RBD image was not in trash. Recovery = drop the `volumeName` pin (this fix PR), chart provisions a fresh 1Gi conf PVC. All critical config is env/secret-based; SSH host keys lived on the data PVC (restored). | not kopiur-managed (chart-rendered PVC), so no snapshot existed. Phase B decision note: copying app.ini is optional — env overrides every needed section. Precedent for the original plan: llmkube PV rebinds. |
| `data-forgejo-runner-old-0` (1Gi) | none (deleted) | runner-old StatefulSet is RETIRED in this PR (manifests removed, Kustomization dropped): it is Init:Error/crashlooping and superseded by the `forgejo-runner` deployment (the live runner). Its PVC holds only a re-staged connection token — disposable by design. |
| Postgres (`forgejo` DB, CNPG `forgejo-postgres`) | none | state lives in `databases`, untouched by the namespace move. |

The runner itself is stateless: its connection token/UUID are re-staged from
the `forgejo` 1Password item by the ESO + chart on every start. The dev
release re-registers the same runner identity against `https://git.ctec.run`
with zero manual re-registration.

## Rollback

Before step 6 (cleanup), rollback is cheap: suspend the dev Kustomizations,
uncomment the default entries (they were only commented), and flux reconciles
the old stack back — the default data PVC was pruned with GC at merge, but its
kopia snapshots still exist; restore as in step 3 if needed. The conf PV is
gone (see above) — a fresh volume comes up on either side.

## Steps

1. **Pre-flight** (read-only): confirm latest forgejo Snapshot CR is recent
   (`kubectl -n default get snapshots.kopiur.home-operations.com` — the
   schedule is hourly). The restore uses the latest snapshot; expect up to
   one hour of last-minute pushes to be absent — run the cutover right after
   an hourly snapshot lands if the window matters.
2. **Quiesce** (user, live cluster):
   ```bash
   flux suspend kustomization forgejo -n default
   flux suspend kustomization forgejo-runner -n default
   flux suspend helmrelease forgejo -n default
   flux suspend helmrelease forgejo-runner -n default
   kubectl -n default scale deploy/forgejo --replicas=0
   kubectl -n default scale deploy/forgejo-runner --replicas=0
   ```
   (runner-old is already down — Init:Error.) Leave the default-ns PVCs in
   place. Take the pre-cutover snapshot listing (step 1) as the record of
   the source identity: `forgejo@default:/pvc/forgejo`.
3. **Merge the PR.** Flux applies the `dev` Kustomizations:
   the Restore CR drives the populator Job (kopia restore → 10Gi volume,
   minutes on ceph-block), the dev PVC binds once populated, then the
   HelmRelease rolls forgejo in dev; the runner deploys and re-registers.
4. **Recover forgejo-conf** (post-mortem, 2026-11-29): the original plan was
   a zero-copy PV rebind, but step 4 was not executed before the merge — the
   old PV kept reclaim policy `Delete`, its claim was pruned with the default
   Kustomization, and both the PV object and its RBD image were destroyed
   (`rbd trash ls ceph-blockpool` came up empty). The fix PR drops the
   `volumeName` pin from `persistence.conf`, so the chart provisions a fresh
   1Gi PVC. Nothing of value is lost: every required setting is an env var or
   a secret (see the HelmRelease), the SSH host keys were copied into the data
   PVC during Phase B (and restored by step 3), and the old app.ini's only
   non-env customization (SMTP relay) is already covered by
   `FORGEJO__mailer__*`. Verify SSH fingerprint is unchanged and a password /
   2FA login works after the fresh conf comes up. If any custom setting turns
   out to have been conf-only, rebuild it from the Phase B runbook
   (`NAS → Proxmox re-platform/Forgejo cutover runbook — Phase B`) and the
   commit history (`d80104a94`, `87671cd13`).
5. **Verify** before cleanup: `kubectl -n dev get pods` (forgejo Ready,
   runner 2/2), `https://git.ctec.run` serves (login, repos, 2FA decrypt),
   `ssh.git.ctec.run` git-over-ssh works, a CI job runs on the dev runner,
   and a dev-ns Snapshot CR for `forgejo` succeeds (new `forgejo@dev`
   series). Confirm the restored volume is non-trivial: repo count and
   du match the pre-cutover default-ns PVC.
   - If the dev `forgejo-ssh` Service stays Pending on IP allocation, the
     old default-ns Service still holds 10.6.0.24 (lbipam) — delete it:
     `kubectl -n default delete svc forgejo-ssh`.
   - The runner may crashloop with `fail to invoke Declare: 503 Service
     Unavailable` while forgejo is down — it re-registers on its own once
     the app is healthy; no manual re-registration needed.
6. **Cleanup commit** (agent): after the first dev snapshots exist —
   1. edit `kubernetes/apps/dev/forgejo/app/restore.yaml`: replace
      `source.identity` with `source.fromPolicy: {name: forgejo, offset: 0}`
      so the Restore tracks the NEW dev series (same object — never delete
      and recreate it, or it re-claims the bound PVC);
   2. compare `kustomize build kubernetes/apps/dev/forgejo/app` objects
      against the shared component's render; when identical, delete the
      in-app kopiur files (`restore.yaml` plus the inlined
      pvc/snapshotpolicy/snapshotschedule), drop them from the section
      kustomization, re-add
      `components: [../../../../components/kopiur]` to the forgejo ks.yaml,
      and drop `RESTORE_SOURCE_NAMESPACE` — a no-op diff by construction;
   3. delete the default-ns leftovers. Two shapes:
      - runner-old: its Flux Kustomization was NOT suspended, so the merge
        deleted it from the tree and its finalizer GC pruned the whole
        stack live (crashlooping STS, config, token secret, PVC — token
        file only, nothing to keep). Nothing manual here; just confirm
        `sts/forgejo-runner-old` and `pod/forgejo-runner-old-0` are gone.
      - forgejo + forgejo-runner: both Kustomizations WERE suspended, so
        the merge orphaned their objects without GC — delete manually:
        `deploy/forgejo`, `deploy/forgejo-runner`, `svc/forgejo-ssh`,
        `svc/forgejo-runner`, the default ESO/HelmRelease objects,
        `secret/forgejo-runner-secret`, the data PVC (rebound PV included)
        and the new conf PVC, the default SnapshotPolicy/SnapshotSchedule/
        Snapshot CRs, and the old LB IP reservation if Cilium kept one;
   4. delete `tools/forgejo-dev-cutover/` (this directory) and uncomment
      nothing — the default entries stay gone (retirement, not parking).
   Then unsuspend nothing in dev (never suspended).
