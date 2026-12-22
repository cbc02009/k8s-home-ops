# postgres-role component

Declares a PostgreSQL role + database on a CNPG cluster via the operator's
declarative role management (`DatabaseRole` + `Database` CRs). Replaces the
`01-init-db` (postgres-init) sidecar as the source of truth for an app's role
and database lifecycle.

Because `DatabaseRole`/`Database` reference their `Cluster` by name only
(same namespace), these objects must live in the `databases` namespace — they
cannot be part of an app-namespace build. This component is therefore
consumed by a small Flux `Kustomization` document that targets `databases`,
added to the app's own `ks.yaml`:

```yaml
---
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: <app>-pg-role
  namespace: <app-ns>
spec:
  dependsOn:
    - name: postgres-cluster
      namespace: databases
  interval: 30m
  path: ./kubernetes/apps/databases/cloudnative-pg/roles
  postBuild:
    substitute:
      APP: <app>        # also the PostgreSQL role name and db owner
      CLUSTER: postgres # postgres | postgres-ai | postgres-immich | forgejo-postgres
      DB: <db>          # PostgreSQL database name (may differ from APP, e.g. open_webui)
      DISABLE_PASSWORD: false
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
    namespace: flux-system
  targetNamespace: databases
```

The generic path dir builds this component once per app, so substitutes are
per-app. All three variables are required (no defaults — see the pg-client
component's history with nested-default substitution).

## Substitutes

| Variable | Meaning |
| --- | --- |
| `APP` | k8s-safe app name; PostgreSQL role name and database owner |
| `CLUSTER` | CNPG Cluster name in `databases` |
| `DB` | PostgreSQL database name (`spec.name`, immutable; may contain underscores — the k8s object is named after `APP`) |
| `DISABLE_PASSWORD` | `false` while the app still authenticates with a password; `true` NULLs the role password, making client-cert auth the only possible method |

## Migration sequencing (client-cert rollout)

1. Adopt: add the document with `DISABLE_PASSWORD: false`. Adopting an
   existing role syncs every attribute to the manifest and revokes
   memberships not listed in `inRoles` — safe only for plain postgres-init
   roles (no `INIT_POSTGRES_USER_FLAGS` in this repo, so all roles are
   default-attributed with no memberships). Passwords are left untouched.
2. Wire the cert: add the `pg-client` component to the app and move its DSN
   to client-cert auth. Keep the password env until the cert connect is
   verified.
3. Flip: set `DISABLE_PASSWORD: true` in this document. From then on the role
   has no password and scram auth is impossible for it.
4. Cleanup: drop the `01-init-db` initContainer, `INIT_POSTGRES_*` env, and
   the item's `pg_pass` field.

## Notes

- `*ReclaimPolicy: retain`: deleting the document leaves the PostgreSQL role
  and database in place (objects owned by the role are never dropped).
- Roles/databases NOT declared through this component (e.g. `postgres`,
  `streaming_replica`, `app`) are ignored by declarative management — CNPG
  does not touch roles it doesn't know about.
- Do not also declare the same role in the Cluster's inline `managed.roles`
  stanza: inline takes precedence and the DatabaseRole would report
  `applied: false`.
