# AI-Assisted Enquiry Handling

## Overview

Unstructured contact-form enquiries are analysed by Claude into structured
project requirements plus a draft reply. Everything the model produces is a
draft — a superuser reviews, edits and approves it in `/suadmin` before any
email is sent. See ADR-005 (LLM integration) and ADR-006 (human approval)
for the rationale.

## Pipeline

```
Customer → POST /api/v1/enquiries/  (public contact form)
         → ContactEnquiry row saved
         → notification email + customer acknowledgement (unchanged flow)
         → background task: _run_enquiry_analysis   [only if ANTHROPIC_API_KEY set]
              → Anthropic tool-use call → Pydantic validation
              → EnquiryAnalysis row: completed | failed
Superuser → /suadmin Enquiries section
         → review/edit extraction + draft  (PATCH .../analysis)
         → optional Re-analyse             (POST .../analysis/reanalyse)
         → Send reply                      (POST .../respond, confirm dialog)
              → status=sent, reviewed_by/at, ContactEnquiry.status=responded
```

AI failure never affects the customer-facing flow — the enquiry and its
notification email are already committed before the analysis task runs.

## Backend

| File | Role |
|---|---|
| `app/services/enquiry_ai.py` | Anthropic call, forced tool-use schema, retries, cost calc |
| `app/services/enquiry_prompts.py` | Versioned prompts (`PROMPT_VERSIONS`, `CURRENT_PROMPT_VERSION`) |
| `app/api/routes/enquiries.py` | Public submit + background task + admin endpoints |
| `app/models.py` | `EnquiryAnalysis` table, `EnquiryExtraction`/`EnquiryAnalysisResult` schemas |

### Extracted fields

`customer_type` (commercial/residential/other/unknown), `project`,
`location`, `product`, `quantity`, `requested_height_mm`, `colour`,
`delivery_deadline`, `requested_action` (quotation/order/custom/information/
other/unknown), `missing_information[]`, `technical_review[]`, `summary` —
plus `draft_subject` and `draft_body`.

### Reliability

- **Forced tool use**: the model must call `submit_enquiry_analysis` whose
  input schema is the Pydantic model — no free-text JSON parsing.
- **Validation retry**: one corrective attempt with the Pydantic error fed
  back to the model.
- **Transport retries**: tenacity, exponential backoff, 3 attempts on
  rate-limit/5xx/overloaded/timeout; 30s client timeout.
- **Disabled by default**: no API key → no analysis rows, no LLM calls.

### Provenance & cost

Each row stores `prompt_version`, `model`, `input_tokens`, `output_tokens`,
`cost_usd` (`estimate_cost_usd` from the configured per-MTok prices),
`latency_ms`, `status`, `error`, `reviewed_by`, `reviewed_at`, `sent_at`.

### Privacy

Customer message bodies are never logged — only enquiry ID, model, latency,
tokens, cost and errors.

### Admin endpoints

| Endpoint | Description |
|---|---|
| `GET /api/v1/enquiries/{id}/analysis` | Fetch analysis (404 if none) |
| `PATCH /api/v1/enquiries/{id}/analysis` | Save edited extraction/draft |
| `POST /api/v1/enquiries/{id}/analysis/reanalyse` | Re-run the LLM |
| `POST /api/v1/enquiries/{id}/respond` | Send the saved draft via `send_email_with_logging` |

All require superuser auth. `respond` only accepts a completed analysis.

## Frontend

`src/components/Admin/EnquiriesSection.tsx`, rendered inside `/suadmin`:

- Enquiry table: date, name, email, subject, status badge, missing-info count.
- Review modal: raw message, editable extraction fields, editable
  missing-information / technical-review lists, draft subject/body,
  model/token/cost stats, Re-analyse, Save edits, Send reply
  (confirmation dialog; disabled unless analysis completed).

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Enables the feature (`settings.enquiry_ai_enabled`) |
| `ENQUIRY_AI_MODEL` | `claude-sonnet-5-6` | Model ID |
| `ENQUIRY_AI_INPUT_COST_PER_MTOK` | — | Input $/MTok for cost calc |
| `ENQUIRY_AI_OUTPUT_COST_PER_MTOK` | — | Output $/MTok for cost calc |

## Prompt versioning

Any prompt change: add a new entry to `PROMPT_VERSIONS` and bump
`CURRENT_PROMPT_VERSION`. The version stored on each row lets you compare
extraction quality before/after a change — run the eval on both versions.

## Evaluation

```bash
cd backend && uv run python scripts/eval_enquiries.py [--verbose]
```

Requires `ANTHROPIC_API_KEY`. Scores field-level accuracy and draft sanity
against golden cases in `app/tests/evals/enquiry_cases.json` (café bulk
order, vague enquiry, non-English, spam-like, repair request, etc.) and
reports cost/latency. Use it for manual checks and prompt-version
regression testing.

## Testing

`backend/app/tests/api/routes/test_enquiry_ai.py` mocks Anthropic and covers
validation retry, failure → `status="failed"`, disabled-key no-op, endpoint
auth, PATCH persistence, respond flow and cost estimation.

```bash
cd backend && uv run pytest app/tests/api/routes/test_enquiry_ai.py
```
