# ADR-002: PostgreSQL and relational data modelling

## Status

Accepted

## Context

The domain (items, filaments, users, orders/enquiries, analysis results) is
inherently relational, and deployments must survive restarts and evolve the
schema over time.

## Decision

- **PostgreSQL** via `psycopg`, containerised as the `db` service
  (`pgvector/pgvector:pg12` image) with a persistent `app-db-data` volume.
- **SQLModel** models in `backend/app/models.py` are the single definition of
  tables and API schemas (`Item`, `Filament`, `ContactEnquiry`,
  `EnquiryAnalysis`, ...).
- **Alembic** manages migrations (`backend/app/alembic/versions/`); every
  deploy runs `alembic upgrade head` via `backend/scripts/prestart.sh`.
- JSON columns are used where data is genuinely list/map-shaped
  (`item.subheadings`, `item.products`, `enquiry_analysis.extraction`,
  `filament.supplier_variants`); proper foreign keys elsewhere
  (`enquiry_analysis.enquiry_id → contactenquiry.id`).

## Consequences

- Data persists across deploys via the named volume; migrations are
  authoritative and must never raise on unexpected rows — `prestart.sh` drops
  and rebuilds the schema if `upgrade head` fails (see AGENTS.md).
- Revision IDs must stay ≤32 chars (`alembic_version.version_num` limit).
- Some migrations are irreversible (e.g. `merge_filament_colours`) and are
  documented in AGENTS.md.
