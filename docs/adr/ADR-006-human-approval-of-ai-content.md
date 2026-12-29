# ADR-006: Human approval of AI-generated content

## Status

Accepted

## Context

Extracted requirements and draft replies may be wrong (invented prices,
misread dimensions, wrong tone). Automatically emailing customers AI output
would put unreviewed commitments into the world under the UBDM name.

## Decision

Nothing the LLM produces is sent automatically:

- Analysis rows start as `pending` → `completed`/`failed`; a draft is only
  a draft.
- Review happens in the **Enquiries section of `/suadmin`**
  (`src/components/Admin/EnquiriesSection.tsx`): raw message, editable
  extraction fields, editable missing-info/technical-review lists, editable
  draft subject/body, Re-analyse, Save edits, and Send reply with a
  confirmation dialog.
- The only send path is the admin-only
  `POST /api/v1/enquiries/{id}/respond`, which sends the saved (i.e.
  human-approved) draft via `send_email_with_logging` and on success sets
  `status="sent"`, `sent_at`, `reviewed_by`, `reviewed_at`, and
  `ContactEnquiry.status="responded"`.
- Editing before sending (`PATCH .../analysis`) is first-class, so the human
  can correct extraction and wording rather than approve/reject blindly.

## Consequences

- Humans stay accountable for every outgoing message; the audit trail
  records who approved and when.
- Slightly slower replies than full automation — accepted deliberately.
- If the reviewer is absent the enquiry is unaffected; the normal
  notification email still arrives (see ADR-005 fallback behaviour).
