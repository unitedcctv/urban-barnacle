# ADR-004: Containerised deployment strategy

## Status

Accepted

## Context

The app has several moving parts (Postgres, backend, frontend, mail,
reverse proxy) that must be reproducible locally and on staging.

## Decision

Everything runs under **Docker Compose** (`docker-compose.yml`):

- `db` — pgvector Postgres with healthcheck and a persistent volume;
- `prestart` — backend image running `bash scripts/prestart.sh`
  (Alembic migrations, first-superuser bootstrap) before the app starts;
- `backend`, `frontend` — app images;
- `adminer`, `mailcatcher` — local/staging helpers.

Staging deploys run via `.github/workflows/deploy-staging.yml`: pushes to
`main` trigger a **self-hosted runner** (`self-hosted`, `staging` labels) on
the target host, which injects secrets, builds images, and recreates the
stack. External routing/TLS is handled by **Traefik**.

## Consequences

- One command brings up the whole stack; the same images run locally and on
  staging.
- The self-hosted runner means the server needs no inbound SSH from CI, but
  the runner host must be maintained.
- Migrations are applied automatically on every deploy — bad migrations take
  the stack down (mitigated by the rehearse-on-scratch rule in AGENTS.md).
