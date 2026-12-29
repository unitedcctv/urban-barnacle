# ADR-005: LLM integration and structured outputs

## Status

Accepted

## Context

Contact-form enquiries are free text; converting them into structured
requirements (product, quantity, dimensions, deadline, missing info) plus a
draft reply needs an LLM — but outputs must be reliable, validated, priced,
and must never leak customer data into logs.

## Decision

- **Anthropic Python SDK** (`anthropic>=2.25.0`), model configurable via
  `ENQUIRY_AI_MODEL` (default `claude-sonnet-5-6`); feature enabled only when
  `ANTHROPIC_API_KEY` is set (`settings.enquiry_ai_enabled`).
- Structured output via **forced tool use** in
  `app/services/enquiry_ai.py` — the model must call a tool whose input
  schema is `EnquiryAnalysisResult` (Pydantic), so responses are always
  schema-shaped rather than free-text JSON.
- **Prompt versioning** in `app/services/enquiry_prompts.py`
  (`PROMPT_VERSIONS`, `CURRENT_PROMPT_VERSION`); the version is stored on
  each analysis row for regression comparison.
- One corrective retry on schema-validation failure (validation errors are
  appended to the prompt); tenacity retries on 429/5xx/overload; 30s timeout.
- Results persist to `enquiry_analysis`: extraction JSON, draft subject/body,
  prompt_version, model, input/output tokens, `cost_usd` (via a per-model
  price table), `latency_ms`, status, error.
- Privacy: customer message bodies are never logged — only enquiry ID,
  model, latency, tokens, cost, and errors.
- Evaluation: `backend/scripts/eval_enquiries.py` scores extraction against
  golden cases in `app/tests/evals/enquiry_cases.json`.

## Consequences

- Output is machine-checkable by construction; Pydantic catches shape errors.
- Every analysis row carries full provenance (prompt version, model, cost,
  latency) for audits and prompt regression testing.
- Analysis runs in a FastAPI background task after the enquiry is saved, so
  LLM failure never blocks the customer flow — failures land as
  `status="failed"` rows and can be re-analysed.
- Cost is ~$0.005/enquiry at Sonnet prices; tunable via env vars.
