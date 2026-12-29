# ADR-003: OpenAPI-generated TypeScript client

## Status

Accepted

## Context

A hand-written API client drifts from the backend and duplicates every
request/response type already declared in Python.

## Decision

The frontend never hand-writes API calls. FastAPI's OpenAPI schema is
exported and fed to `@hey-api/openapi-ts` 0.99 by `scripts/generate-client.sh`,
which:

1. activates `backend/.venv`, imports `app.main`, writes `openapi.json`;
2. runs `npm run generate-client` in the frontend;
3. formats the output with Biome.

Generated code lives in `frontend/src/client/` (fetch client,
`responseStyle: "data"`).

## Consequences

- Frontend types (e.g. `EnquiryAnalysisPublic`) always match the backend;
  API changes surface as compile errors rather than runtime bugs.
- After any backend route/model change the client must be regenerated and
  committed — this is a documented step in AGENTS.md.
- Call sites use grouped args and `throwOnError: true`; `client.setConfig`
  in `src/main.tsx` sets the base URL and Bearer-token interceptor.
