from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.api.routes import enquiries
from app.core.config import settings
from app.models import ContactEnquiry, EnquiryAnalysis, EmailLog
from app.services import enquiry_ai
from app.services.enquiry_ai import (
    EnquiryAnalysisResult,
    EnquiryAnalysisRun,
    analyse_enquiry,
    estimate_cost_usd,
)


def _tool_response(payload: dict, input_tokens: int = 120, output_tokens: int = 80):
    return SimpleNamespace(
        content=[
            SimpleNamespace(
                type="tool_use",
                name="submit_enquiry_analysis",
                input=payload,
            )
        ],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


_VALID_PAYLOAD = {
    "customer_type": "commercial",
    "project": "Cafe furnishing",
    "location": "Berlin, Kreuzberg",
    "product": "Stool",
    "quantity": 12,
    "requested_height_mm": 550,
    "colour": "Custom",
    "delivery_deadline": "End of February, year to confirm",
    "requested_action": "quotation",
    "missing_information": ["Colour specification", "Stool model", "Delivery year"],
    "technical_review": ["Non-standard height"],
    "summary": "Cafe needs 12 custom-height stools",
    "draft_subject": "Your stool enquiry",
    "draft_body": "Thanks for getting in touch...",
}


def _fake_run(**overrides) -> EnquiryAnalysisRun:
    return EnquiryAnalysisRun(
        result=EnquiryAnalysisResult(**{**_VALID_PAYLOAD, **overrides}),
        prompt_version=1,
        model="claude-sonnet-5-6",
        input_tokens=120,
        output_tokens=80,
        latency_ms=42,
    )


def test_analyse_enquiry_returns_validated_result() -> None:
    client = SimpleNamespace(
        messages=SimpleNamespace(
            create=lambda **kwargs: _tool_response(_VALID_PAYLOAD)
        )
    )
    with (
        patch.object(settings, "ANTHROPIC_API_KEY", "test-key"),
        patch.object(enquiry_ai, "_client", return_value=client),
    ):
        run = analyse_enquiry(
            name="Jane", email="jane@example.com", subject="Stools", message="Hi"
        )
    assert run.result.customer_type == "commercial"
    assert run.result.quantity == 12
    assert run.result.requested_height_mm == 550
    assert run.result.missing_information == [
        "Colour specification",
        "Stool model",
        "Delivery year",
    ]
    assert run.result.draft_body == "Thanks for getting in touch..."
    assert run.prompt_version == 1
    assert run.input_tokens == 120
    assert run.output_tokens == 80
    assert run.latency_ms >= 0


def test_analyse_enquiry_retries_once_on_invalid_output() -> None:
    responses = [
        _tool_response({**_VALID_PAYLOAD, "quantity": "twelve"}),  # invalid type
        _tool_response(_VALID_PAYLOAD),
    ]
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return responses[len(calls) - 1]

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    with (
        patch.object(settings, "ANTHROPIC_API_KEY", "test-key"),
        patch.object(enquiry_ai, "_client", return_value=client),
    ):
        run = analyse_enquiry(
            name="Jane", email="jane@example.com", subject=None, message="Hi"
        )
    assert len(calls) == 2
    assert "failed validation" in calls[1]["messages"][-1]["content"]
    assert run.result.quantity == 12


def test_analyse_enquiry_raises_after_repeated_invalid_output() -> None:
    client = SimpleNamespace(
        messages=SimpleNamespace(
            create=lambda **kwargs: _tool_response({"quantity": "twelve"})
        )
    )
    with (
        patch.object(settings, "ANTHROPIC_API_KEY", "test-key"),
        patch.object(enquiry_ai, "_client", return_value=client),
        pytest.raises(Exception),
    ):
        analyse_enquiry(
            name="Jane", email="jane@example.com", subject=None, message="Hi"
        )


def test_analyse_enquiry_requires_api_key() -> None:
    with patch.object(settings, "ANTHROPIC_API_KEY", None):
        with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
            analyse_enquiry(
                name="Jane", email="jane@example.com", subject=None, message="Hi"
            )


def test_estimate_cost_usd() -> None:
    with (
        patch.object(settings, "ENQUIRY_AI_INPUT_COST_PER_MTOK", 2.0),
        patch.object(settings, "ENQUIRY_AI_OUTPUT_COST_PER_MTOK", 10.0),
    ):
        # 1M in + 0.5M out = $2 + $5 = $7
        assert estimate_cost_usd(1_000_000, 500_000) == pytest.approx(7.0)


@pytest.fixture
def enquiry(db: Session) -> ContactEnquiry:
    row = ContactEnquiry(
        name="Cafe Owner",
        email="cafe@example.com",
        subject="Stools for our cafe",
        message="We need twelve stools...",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _add_analysis(db: Session, enquiry: ContactEnquiry, **overrides) -> EnquiryAnalysis:
    data = {
        "enquiry_id": enquiry.id,
        "status": "completed",
        "extraction": {"project": "Cafe furnishing", "quantity": 12},
        "draft_subject": "Your enquiry",
        "draft_body": "Draft body",
        "prompt_version": 1,
        "model": "claude-sonnet-5-6",
        "input_tokens": 100,
        "output_tokens": 50,
        "cost_usd": 0.001,
        "latency_ms": 900,
    }
    data.update(overrides)
    analysis = EnquiryAnalysis(**data)
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def test_analysis_created_on_submit_when_enabled(
    client: TestClient, db: Session, enquiry: ContactEnquiry
) -> None:
    # Simulate the background task path directly for determinism.
    with (
        patch.object(settings, "ANTHROPIC_API_KEY", "test-key"),
        patch.object(enquiries, "analyse_enquiry", return_value=_fake_run()),
    ):
        enquiries._analyse_enquiry_background(enquiry.id)

    analysis = db.exec(
        select(EnquiryAnalysis).where(EnquiryAnalysis.enquiry_id == enquiry.id)
    ).one()
    assert analysis.status == "completed"
    assert analysis.extraction["project"] == "Cafe furnishing"
    assert analysis.draft_subject == "Your stool enquiry"
    assert analysis.cost_usd == pytest.approx(0.00104)
    assert analysis.model == "claude-sonnet-5-6"


def test_analysis_failure_recorded_not_raised(
    client: TestClient, db: Session, enquiry: ContactEnquiry
) -> None:
    with (
        patch.object(settings, "ANTHROPIC_API_KEY", "test-key"),
        patch.object(
            enquiries, "analyse_enquiry", side_effect=RuntimeError("LLM down")
        ),
    ):
        enquiries._analyse_enquiry_background(enquiry.id)

    analysis = db.exec(
        select(EnquiryAnalysis).where(EnquiryAnalysis.enquiry_id == enquiry.id)
    ).one()
    assert analysis.status == "failed"
    assert "LLM down" in analysis.error


def test_analysis_skipped_when_disabled(
    client: TestClient, db: Session, enquiry: ContactEnquiry
) -> None:
    with patch.object(settings, "ANTHROPIC_API_KEY", None):
        enquiries._analyse_enquiry_background(enquiry.id)
    assert db.exec(select(EnquiryAnalysis)).first() is None


def test_read_enquiries_includes_analysis_status(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session, enquiry: ContactEnquiry
) -> None:
    _add_analysis(db, enquiry, extraction={"missing_information": ["a", "b"]})
    r = client.get(
        f"{settings.API_V1_STR}/enquiries/", headers=superuser_token_headers
    )
    assert r.status_code == 200
    row = r.json()["data"][0]
    assert row["analysis_status"] == "completed"
    assert row["missing_information_count"] == 2


def test_read_analysis_endpoint(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session, enquiry: ContactEnquiry
) -> None:
    _add_analysis(db, enquiry)
    r = client.get(
        f"{settings.API_V1_STR}/enquiries/{enquiry.id}/analysis",
        headers=superuser_token_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "completed"
    assert body["draft_body"] == "Draft body"
    assert body["extraction"]["quantity"] == 12


def test_update_analysis_endpoint(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session, enquiry: ContactEnquiry
) -> None:
    _add_analysis(db, enquiry)
    r = client.patch(
        f"{settings.API_V1_STR}/enquiries/{enquiry.id}/analysis",
        headers=superuser_token_headers,
        json={"draft_body": "Edited draft", "extraction": {"quantity": 10}},
    )
    assert r.status_code == 200
    assert r.json()["draft_body"] == "Edited draft"
    assert r.json()["extraction"]["quantity"] == 10
    assert r.json()["reviewed_by"] is not None


def test_respond_endpoint_sends_and_marks_sent(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session, enquiry: ContactEnquiry
) -> None:
    analysis = _add_analysis(db, enquiry)
    with (
        patch("app.utils.send_email", return_value=None),
        patch.object(settings, "SMTP_HOST", "smtp.example.com"),
        patch.object(settings, "EMAILS_FROM_EMAIL", "noreply@example.com"),
    ):
        r = client.post(
            f"{settings.API_V1_STR}/enquiries/{enquiry.id}/respond",
            headers=superuser_token_headers,
            json={"subject": "Re: Stools", "body": "Line one\nLine two"},
        )
    assert r.status_code == 200

    db.refresh(analysis)
    db.refresh(enquiry)
    assert analysis.status == "sent"
    assert analysis.sent_at is not None
    assert analysis.draft_subject == "Re: Stools"
    assert enquiry.status == "responded"

    log = db.exec(
        select(EmailLog).where(EmailLog.email_type == "enquiry_response")
    ).one()
    assert log.email_to == "cafe@example.com"


def test_analysis_endpoints_require_superuser(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session, enquiry: ContactEnquiry
) -> None:
    _add_analysis(db, enquiry)
    base = f"{settings.API_V1_STR}/enquiries/{enquiry.id}"
    headers = normal_user_token_headers
    assert client.get(f"{base}/analysis", headers=headers).status_code == 403
    assert (
        client.patch(f"{base}/analysis", headers=headers, json={}).status_code == 403
    )
    assert (
        client.post(
            f"{base}/analysis/reanalyse", headers=headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{base}/respond",
            headers=headers,
            json={"subject": "s", "body": "b"},
        ).status_code
        == 403
    )


def test_analysis_endpoint_404_for_unknown_enquiry(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    import uuid as uuid_mod

    r = client.get(
        f"{settings.API_V1_STR}/enquiries/{uuid_mod.uuid4()}/analysis",
        headers=superuser_token_headers,
    )
    assert r.status_code == 404
