# pg-client

Reusable kustomize component that gives a client app everything it needs to
connect to a CNPG Postgres cluster over TLS with certificate authentication.

Add it to the app's `ks.yaml`:

```yaml
components:
  - ../../../../components/pg-client
dependsOn:
  - name: postgres-certs
    namespace: databases
  # ... existing deps, e.g. external-secrets
postBuild:
  substitute:
    APP: *app
```

The component issues one client Certificate per app; the CN is the Postgres
role name and defaults to `APP`. Apps connecting under a role named
differently from their k8s resource name can't use this component as-is
today — extend it with a `PG_ROLE` substitute if that comes up.

What the component creates (in the app's own namespace):

- `${APP}-pg-client-cert` Secret containing:
  - `tls.crt` — client certificate whose CN is the Postgres role name
    (`PG_ROLE` substitute, defaulting to `APP`)
  - `tls.key` — matching private key
  - `ca.crt` — the `pg-ca` root CA; doubles as the `sslrootcert` for
    server verification, no extra sync needed

cert-manager renews the cert automatically (90 days, renew at 30 left); the
Secret content just changes under the mount, so apps doing periodic reads of
the files pick it up without restarts.

## Wiring the app (per-app work, in the app's own helmrelease)

1. Mount the Secret (app-template style):

```yaml
persistence:
  pg-client-cert:
    type: secret
    name: ${APP}-pg-client-cert
    globalMounts:
      - path: /certs/postgres
        readOnly: true
```

2. Point the client at the files. libpq-based clients accept the standard
params; for env-config apps:

```
PGHOST=postgres-rw.databases.svc.cluster.local
PGDATABASE=<db>
PGUSER=<role == cert CN>
PGSSLROOTCERT=/certs/postgres/ca.crt
PGSSLCERT=/certs/postgres/tls.crt
PGSSLKEY=/certs/postgres/tls.key
PGSSLMODE=verify-full
```

For apps that take a connection string/URL:

```
postgres://<role>@postgres-rw.databases.svc.cluster.local:5432/<db>?
  sslrootcert=/certs/postgres/ca.crt&
  sslcert=/certs/postgres/tls.crt&
  sslkey=/certs/postgres/tls.key&
  sslmode=verify-full
```

3. When the app is confirmed connecting with its cert (and only then), add
the `cert` pg_hba rule for its role on the matching CNPG Cluster (in
`apps/databases/cloudnative-pg/cluster/<cluster>.yaml`), **before** any
broader rule for it:

```yaml
postgresql:
  pg_hba:
    - hostssl all <role> all cert
```

That rule makes cert the only accepted auth for that role (password auth for
it stops being reachable); keep the default scram rule for everything else
until the migration is complete.

## Which cluster does this connect to?

The component is cluster-agnostic on purpose: the cert is valid against any
CNPG cluster whose server CA is `pg-ca` (currently all four). The app chooses
its host (`postgres-rw...`, `postgres-ai-rw...`, `postgres-immich-rw...`,
`forgejo-postgres-rw...`); for `verify-full` the hostname must be one of the
DNS names in the target cluster's server cert (all service FQDNs are).

## One-time per-cluster prerequisites (already done, see
`apps/databases/cloudnative-pg/certs/`)

- `pg-ca` ClusterIssuer in `cert-manager` ns (root CA + signing)
- `pg-ca` root cert synced into `databases` via ESO
- per-cluster server TLS + replication certs wired into each CNPG Cluster
  via `spec.certificates`
