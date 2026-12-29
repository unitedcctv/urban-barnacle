# Documentation

Project documentation, grouped by purpose. `AGENTS.md` and `README.md` stay at the repo root; component READMEs live in `backend/` and `frontend/`.

## Setup & operations

| Document | Description |
|---|---|
| [setup/development.md](setup/development.md) | Local development with Docker Compose |
| [setup/deployment.md](setup/deployment.md) | Deploying to a remote server behind Traefik + CI/CD |
| [setup/github-variables.md](setup/github-variables.md) | GitHub repo variables for social-media links at build time |
| [setup/social-media.md](setup/social-media.md) | Social media integration setup for the community page |
| [setup/stripe-testing.md](setup/stripe-testing.md) | Testing Stripe payments in dev/staging |
| [setup/mailcatcher-security.md](setup/mailcatcher-security.md) | Mailcatcher hardening for staging (basic auth, spam protection) |
| [setup/cdn-environment-logic.md](setup/cdn-environment-logic.md) | Testing guide for BunnyCDN local-vs-CDN environment logic |
| [setup/enquiry-ai-setup.md](setup/enquiry-ai-setup.md) | Configuring Anthropic Claude for AI enquiry analysis (local + staging) |

## Architecture decision records

| Document | Decision |
|---|---|
| [adr/ADR-001-fastapi-and-react.md](adr/ADR-001-fastapi-and-react.md) | FastAPI backend + React/TypeScript SPA |
| [adr/ADR-002-postgresql-relational-data-model.md](adr/ADR-002-postgresql-relational-data-model.md) | PostgreSQL, SQLModel models, Alembic migrations |
| [adr/ADR-003-openapi-generated-typescript-client.md](adr/ADR-003-openapi-generated-typescript-client.md) | Frontend client generated from the OpenAPI schema |
| [adr/ADR-004-containerised-deployment.md](adr/ADR-004-containerised-deployment.md) | Docker Compose services, prestart migrations, Traefik, self-hosted staging |
| [adr/ADR-005-llm-integration-structured-outputs.md](adr/ADR-005-llm-integration-structured-outputs.md) | Anthropic tool-use structured outputs, prompt versioning, cost logging |
| [adr/ADR-006-human-approval-of-ai-content.md](adr/ADR-006-human-approval-of-ai-content.md) | AI drafts reviewed in SU Admin before any reply is sent |

## Features

| Document | Description |
|---|---|
| [features/log-viewer.md](features/log-viewer.md) | Real-time log viewer for superusers (no SSH needed) |
| [features/enquiry-ai.md](features/enquiry-ai.md) | AI-assisted enquiry handling: structured extraction, draft replies, human approval |

## Archive

Completed work and upstream-template leftovers kept for reference.

| Document | Description |
|---|---|
| [archive/image-system.md](archive/image-system.md) | Image-handling refactor: UUID images, DB tracking, unified storage |
| [archive/release-notes.md](archive/release-notes.md) | FastAPI template release notes (upstream boilerplate) |
| [archive/security.md](archive/security.md) | FastAPI template security policy (upstream boilerplate) |
