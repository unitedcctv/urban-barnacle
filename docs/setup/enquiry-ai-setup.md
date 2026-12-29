# Enquiry AI — Claude setup

How to configure Anthropic Claude for the AI-assisted customer enquiry workflow.
For what the feature does end-to-end, see [../features/enquiry-ai.md](../features/enquiry-ai.md);
the design decisions are in [../adr/ADR-005-llm-integration-structured-outputs.md](../adr/ADR-005-llm-integration-structured-outputs.md)
and [../adr/ADR-006-human-approval-of-ai-content.md](../adr/ADR-006-human-approval-of-ai-content.md).

## How enablement works

The backend uses the Anthropic Python SDK (`anthropic`, declared in
`backend/pyproject.toml`). The feature is controlled entirely by one setting in
`backend/app/core/config.py`:

- `ANTHROPIC_API_KEY` — set it and the feature is on; unset or empty and it is off.

When no key is configured, `settings.enquiry_ai_enabled` is `False` and the
analysis background task never runs — contact-form enquiries still arrive and
notification/acknowledgement emails still send; only the AI analysis is skipped.
There is no other switch.

## 1. Get an API key

1. Create an account at <https://console.anthropic.com> and add billing credit.
2. Create an API key (**API Keys** section). Keys are shown once — copy it immediately.
3. A typical enquiry analysis costs roughly $0.005 with the default model, so a
   small credit balance goes a long way.

## 2. Local development

Put the key in the **top-level** `.env` at the repo root (the backend's settings
load `env_file="../.env"` relative to `backend/`). An empty placeholder line
already exists:

```dotenv
ANTHROPIC_API_KEY=sk-ant-...
```

`.env` is gitignored (`*.env`) — never commit the key, never paste it into
docs, tickets or logs.

Optional overrides (defaults shown; only set these to change them):

```dotenv
ENQUIRY_AI_MODEL=claude-sonnet-5-6
ENQUIRY_AI_INPUT_COST_PER_MTOK=2.0
ENQUIRY_AI_OUTPUT_COST_PER_MTOK=10.0
```

The cost variables are the per-million-token USD rates used for the `cost_usd`
column stored on each analysis — update them if you change models or Anthropic
changes pricing. They affect reporting only, not behaviour.

### Running locally

- **Backend outside Docker** (`uv run fastapi dev` etc.): the key is picked up
  from `.env` directly — nothing else needed.
- **Backend in Docker Compose**: `docker-compose.yml` passes `ANTHROPIC_API_KEY`
  and the three tuning vars into the `backend` service with the same defaults
  as the app, so `docker compose up -d --build backend` picks up whatever is in
  the root `.env` or your shell. Rebuild/recreate the container after changing
  the compose file or `.env` — env vars are fixed at container start.

### Smoke test

1. Start the stack and sign in as a superuser.
2. Submit the public contact form with a realistic enquiry, e.g.:

   > We're opening a café in Kreuzberg and would like twelve of your stools in
   > colours matching our interior. Ideally slightly taller, around 550 mm,
   > delivered before the end of February. Could you provide a quotation?

3. Open `/suadmin` → **Enquiries** section. Within a few seconds the enquiry
   should show an analysis with extracted fields (customer type, quantity 12,
   height 550 mm, deadline "End of February (year to confirm)", missing
   information, technical review) plus a draft reply, model, token usage, cost
   and latency.
4. Remember: **the draft is never sent automatically.** It only goes out when a
   human reviews/edits it and clicks Send — that is by design.

### Verifying quality with the live eval

```bash
cd backend && uv run python scripts/eval_enquiries.py [--verbose]
```

Requires `ANTHROPIC_API_KEY` in `.env`. Runs the golden cases in
`backend/app/tests/evals/enquiry_cases.json` (café bulk order, vague custom
requests, non-English enquiries, spam, unit conversion, ...) against the live
API and reports field accuracy, draft presence, cost, latency and failures.
Use it after changing prompts, the model, or before enabling the feature in a
new environment.

Mocked tests (no API key, no network):

```bash
cd backend && uv run pytest app/tests/api/routes/test_enquiry_ai.py
```

## 3. Staging deployment

The staging workflow (`.github/workflows/deploy-staging.yml`) exposes
`ANTHROPIC_API_KEY` from the GitHub **environment secrets** of the `staging`
environment, and `docker-compose.yml` forwards it into the backend container.
To enable it:

1. GitHub repo → **Settings → Environments → staging → Environment secrets** →
   add `ANTHROPIC_API_KEY` with your key. (The workflow runs with
   `environment: staging`, so the secret must live on that environment, not only
   at repository level.)
2. Optionally add **environment variables** `ENQUIRY_AI_MODEL`,
   `ENQUIRY_AI_INPUT_COST_PER_MTOK`, `ENQUIRY_AI_OUTPUT_COST_PER_MTOK` if you
   want non-default values — unset they fall back to the app defaults.
3. Push to `main` (or re-run the workflow). The deploy rebuilds and recreates
   the backend container with the key in its environment.
4. If you do **not** want AI analysis on staging, simply don't create the
   secret — the empty key disables the feature cleanly.

Verify afterwards by submitting a contact enquiry on the staging site and
checking `/suadmin` there.

### Production

`.github/workflows/deploy-production.yml` is wired the same way (deploys on
`v*` tags/releases, `environment: production`). To enable analysis in
production, add `ANTHROPIC_API_KEY` as a secret on the **production**
environment — GitHub environment secrets are scoped per environment, so the
staging secret does not carry over. The same applies to the optional
`ENQUIRY_AI_*` variables. You can use the same Anthropic key for both
environments or separate keys if you want isolated billing/usage.

## Security and privacy rules

- The key is a server-side secret: never put it in `VITE_*` variables, the
  frontend build, client-side code, or anywhere it ships to browsers.
- Never commit it — `.env` is gitignored; GitHub secrets are the only place it
  should exist outside your machine and the Anthropic console.
- Never print or log it. The application logs only enquiry ID, model, latency,
  token counts, cost and error messages — never customer message bodies — and
  you should keep it that way.
- If a key is ever exposed, revoke it in the Anthropic console and rotate:
  update `.env` locally and the GitHub secret, then redeploy.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Enquiries arrive but no analysis row appears in `/suadmin` | Key missing/empty — feature disabled by design. Check `ANTHROPIC_API_KEY` in `.env` (local) or the container env (staging: `docker compose exec backend printenv ANTHROPIC_API_KEY` — do not paste the output anywhere). |
| Analysis row exists with `status=failed`, error mentions authentication/401 | Invalid or revoked key. Rotate in the Anthropic console and update `.env`/GitHub secret. |
| `status=failed`, error mentions model not found | `ENQUIRY_AI_MODEL` names a model your account can't use (or a typo). Reset to the default `claude-sonnet-5-6` or a model listed in the Anthropic console. |
| `status=failed`, error mentions rate limit/overloaded/timeout | Transient API trouble — the client already retries 429/5xx/timeouts 3 times with backoff. Use **Re-analyse** in the review UI; persistent 429s mean you need a higher Anthropic rate tier. |
| Works locally, not on staging | The secret isn't reaching the container: confirm it's an **environment** secret for `staging` (not just repo-level), that the deploy ran after adding it, and that the backend container was recreated (`docker compose up -d` recreates only when config changes — force with `docker compose up -d --force-recreate backend`). |
| `cost_usd` looks wrong | Update `ENQUIRY_AI_INPUT_COST_PER_MTOK` / `ENQUIRY_AI_OUTPUT_COST_PER_MTOK` to match your model's current pricing. Cost is per million tokens, USD. |
| Eval script fails immediately | It requires `ANTHROPIC_API_KEY` in `.env`; check you're running it from `backend/` with `uv run`. |
