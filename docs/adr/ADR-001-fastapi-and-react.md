# ADR-001: Selection of FastAPI and React

## Status

Accepted

## Context

Urban Barnacle needs a public storefront (items, contact enquiries) plus a
superuser admin area (items, filaments, users, enquiry review), backed by a
relational database and external services (Stripe, SMTP, BunnyCDN, Anthropic).

## Decision

- Backend: **FastAPI** with Pydantic/SQLModel. All endpoints live under
  `/api/v1` via routers registered in `backend/app/api/main.py`
  (items, images, enquiries, filaments, payments, logs, etc.).
- Frontend: **React 18 + TypeScript**, built with Vite, routed with TanStack
  Router (file-based routes under `frontend/src/routes/`), data fetching with
  TanStack React Query, UI with Chakra UI, forms with React Hook Form.

## Consequences

- Python type hints drive both validation and the OpenAPI schema, which feeds
  the generated TypeScript client (see ADR-003) — one source of truth.
- The SPA/backend split means a separate generated client layer and a
  regenerate step after API changes (`scripts/generate-client.sh`).
- Chakra + React Query keep the admin UI cheap to build, at the cost of a
  larger JS bundle than a server-rendered site.
