# pg-client component

Reusable wiring for an app that connects to a CNPG Postgres cluster with
**client-certificate authentication** (instead of a password). The app adds
the component to its Flux `Kustomization` and mounts what the component
issues.

## What the component creates (in the consumer's namespace)

| Object | Kind | Purpose |
|---|---|---|
| `<PG_APP>-pg-client` | Certificate | Client leaf cert, CN = the PostgreSQL role. Secret `<PG_APP>-pg-client-tls` (tls.crt/tls.key), renewed by cert-manager. |
| `<PG_APP>-pg-server-ca` | Certificate | Local copy of the Postgres **server CA** root as a mountable Secret. Renewed from the root automatically. |
| `<PG_APP>-pg-client-config` | ConfigMap | libpq `PG*` env keys (use via `envFrom`) plus a `pg_service.conf` service file. |

## Consumption contract

Paths the app mounts (match the ConfigMap defaults):

- `/etc/postgres/ssl/tls.crt`, `/etc/postgres/ssl/tls.key` — from Secret `<PG_APP>-pg-client-tls`
- `/etc/postgres/ssl/root.crt` — from Secret `<PG_APP>-pg-server-ca`, key `ca.crt`, **subPath** `root.crt`
- `/etc/postgres/pg_service.conf` — from the ConfigMap, key `pg_service.conf`

The role must already exist in the cluster (created by the app's
postgres-init/bootstrap step as today); certificates authenticate, they do
not create roles.

## Required wiring in the consumer app

1. `ks.yaml`:

   ```yaml
   components:
     - ../../../../components/certificates/pg-client
   postBuild:
     substitute:
       APP: *app
       PG_APP: *app
       PG_CLIENT_HOST: <cluster>-rw.databases.svc.cluster.local
   ```

   Optional: `PG_CLIENT_ROLE` (defaults to `PG_APP`) and `PG_CLIENT_PORT`
   (defaults to `5432`).

2. `helmrelease.yaml` — `envFrom` the ConfigMap and mount the three paths
   with `persistence.<id>.advancedMounts` (app-template renders
   initContainers' mounts through the same template).

3. First-connect check lives with the app's follow-up migration PR: the
   cluster side stays password-compatible until every consumer is on certs
   (see `apps/databases/cloudnative-pg/cluster/pg-certificates.yaml`).

## Prerequisites (shipped separately)

- ClusterIssuers `pg-ca` and `pg-client-ca` in the cert-manager namespace
  (`apps/cert-manager/cert-manager/app/pg-*.yaml`).
- The target CNPG Cluster with `spec.certificates` pointing at its
  cert-manager-issued server/replication secrets
  (`apps/databases/cloudnative-pg/cluster/pg-certificates.yaml`).
