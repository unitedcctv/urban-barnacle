import html
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlmodel import Session, col, func, select

from app.api.deps import SessionDep, get_current_active_superuser, get_current_user
from app.core.config import settings
from app.core.db import engine
from app.models import (
    ContactEnquiry,
    ContactEnquiryCreate,
    ContactEnquiryPublic,
    EnquiriesAdminPublic,
    EnquiryAdminPublic,
    EnquiryAnalysis,
    EnquiryAnalysisPublic,
    EnquiryAnalysisUpdate,
    EnquiryRespond,
    Message,
    User,
)
from app.services.enquiry_ai import analyse_enquiry, estimate_cost_usd
from app.utils import (
    generate_enquiry_acknowledgement_email,
    generate_enquiry_notification_email,
    send_email_with_logging,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/enquiries", tags=["enquiries"])

# Simple in-memory rate limiter: max submissions per IP per rolling window.
# Per-process state; adequate as a first line of defence alongside the honeypot.
ENQUIRY_RATE_LIMIT_MAX = 5
ENQUIRY_RATE_LIMIT_WINDOW_MINUTES = 60
_submission_log: dict[str, list[datetime]] = {}


def _enforce_rate_limit(ip: str) -> None:
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=ENQUIRY_RATE_LIMIT_WINDOW_MINUTES)
    attempts = [t for t in _submission_log.get(ip, []) if t > window_start]
    if len(attempts) >= ENQUIRY_RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=429,
            detail="Too many enquiries submitted. Please try again later.",
        )
    attempts.append(now)
    _submission_log[ip] = attempts


def reset_rate_limits() -> None:
    """Clear the rate limiter state (used by tests)."""
    _submission_log.clear()


def _send_acknowledgement_background(
    name: str,
    email: str,
) -> None:
    """
    Background task: acknowledge the visitor after the owner notification succeeds.
    Creates its own database session for logging.
    """
    with Session(engine) as session:
        acknowledgement = generate_enquiry_acknowledgement_email(
            email_to=email, name=name
        )
        send_email_with_logging(
            session=session,
            email_to=email,
            subject=acknowledgement.subject,
            html_content=acknowledgement.html_content,
            email_type="enquiry_acknowledgement",
        )


def _run_enquiry_analysis(enquiry_id: uuid.UUID) -> None:
    """Run the LLM analysis for an enquiry and store the result.

    Failures are recorded on the analysis row (status="failed") so the
    enquiry remains reviewable; they never affect the customer-facing flow.
    """
    with Session(engine) as session:
        enquiry = session.get(ContactEnquiry, enquiry_id)
        if enquiry is None:
            logger.warning(f"Enquiry {enquiry_id} not found for analysis")
            return
        analysis = session.exec(
            select(EnquiryAnalysis).where(EnquiryAnalysis.enquiry_id == enquiry_id)
        ).first()
        if analysis is None:
            analysis = EnquiryAnalysis(enquiry_id=enquiry_id)
            session.add(analysis)
        analysis.status = "pending"
        analysis.error = None
        analysis.updated_at = datetime.utcnow()
        session.commit()

        try:
            run = analyse_enquiry(
                name=enquiry.name,
                email=enquiry.email,
                subject=enquiry.subject,
                message=enquiry.message,
            )
        except Exception as exc:
            logger.warning(f"Enquiry analysis failed for {enquiry_id}: {exc}")
            analysis.status = "failed"
            analysis.error = str(exc)[:2000]
            analysis.updated_at = datetime.utcnow()
            session.add(analysis)
            session.commit()
            return

        extraction = run.result.model_dump(exclude={"draft_subject", "draft_body"})
        analysis.status = "completed"
        analysis.extraction = extraction
        analysis.draft_subject = run.result.draft_subject
        analysis.draft_body = run.result.draft_body
        analysis.prompt_version = run.prompt_version
        analysis.model = run.model
        analysis.input_tokens = run.input_tokens
        analysis.output_tokens = run.output_tokens
        analysis.cost_usd = estimate_cost_usd(run.input_tokens, run.output_tokens)
        analysis.latency_ms = run.latency_ms
        analysis.updated_at = datetime.utcnow()
        session.add(analysis)
        session.commit()
        logger.info(
            f"Enquiry {enquiry_id} analysed: model={run.model} "
            f"tokens={run.input_tokens}+{run.output_tokens} "
            f"cost=${analysis.cost_usd:.5f} latency={run.latency_ms}ms"
        )


def _analyse_enquiry_background(enquiry_id: uuid.UUID) -> None:
    """Background wrapper: no-op when AI analysis is not configured."""
    if not settings.enquiry_ai_enabled:
        return
    try:
        _run_enquiry_analysis(enquiry_id)
    except Exception:
        logger.exception(f"Unexpected error analysing enquiry {enquiry_id}")


def _get_analysis_or_404(session: Session, enquiry_id: uuid.UUID) -> EnquiryAnalysis:
    analysis = session.exec(
        select(EnquiryAnalysis).where(EnquiryAnalysis.enquiry_id == enquiry_id)
    ).first()
    if analysis is None:
        raise HTTPException(status_code=404, detail="No analysis for this enquiry")
    return analysis


@router.post("/", response_model=Message, status_code=201)
def submit_enquiry(
    *,
    session: SessionDep,
    request: Request,
    background_tasks: BackgroundTasks,
    enquiry_in: ContactEnquiryCreate,
) -> Any:
    """
    Submit a contact form enquiry (public, no authentication required).

    Spam protection:
    - Honeypot: submissions with the hidden 'website' field filled in are
      silently accepted but discarded, so bots get no signal.
    - Rate limiting: at most ENQUIRY_RATE_LIMIT_MAX submissions per IP per
      ENQUIRY_RATE_LIMIT_WINDOW_MINUTES minutes.
    """
    if enquiry_in.website:
        client_host = request.client.host if request.client else "unknown"
        logger.info(f"Contact form honeypot triggered by {client_host}")
        return Message(message="Thank you for your enquiry. We'll get back to you soon.")

    client_ip = request.client.host if request.client else "unknown"
    _enforce_rate_limit(client_ip)

    enquiry = ContactEnquiry.model_validate(enquiry_in)
    session.add(enquiry)
    session.commit()
    session.refresh(enquiry)
    logger.info(f"Contact enquiry {enquiry.id} received from {enquiry.email}")

    recipient = settings.CONTACT_FORM_EMAIL or settings.EMAILS_FROM_EMAIL
    delivery_error = "Sorry, we couldn't send your message. Please email karl@ubdm.io directly."
    if not settings.emails_enabled or not recipient:
        logger.warning(
            f"Email is disabled; enquiry {enquiry.id} stored but no notification sent"
        )
        raise HTTPException(status_code=503, detail=delivery_error)

    notification = generate_enquiry_notification_email(
        name=enquiry.name,
        email=enquiry.email,
        subject=enquiry.subject,
        message=enquiry.message,
    )
    sent = send_email_with_logging(
        session=session,
        email_to=recipient,
        subject=notification.subject,
        html_content=notification.html_content,
        email_type="contact_enquiry",
        reply_to=enquiry.email,
    )
    if not sent:
        raise HTTPException(status_code=503, detail=delivery_error)

    background_tasks.add_task(
        _send_acknowledgement_background,
        name=enquiry.name,
        email=enquiry.email,
    )
    background_tasks.add_task(_analyse_enquiry_background, enquiry.id)

    return Message(message="Thank you for your enquiry. We'll get back to you soon.")


@router.get(
    "/",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=EnquiriesAdminPublic,
)
def read_enquiries(session: SessionDep, skip: int = 0, limit: int = 100) -> Any:
    """
    Retrieve contact form enquiries (superusers only), newest first, with
    analysis status and missing-information counts for the review UI.
    """
    count = session.exec(select(func.count()).select_from(ContactEnquiry)).one()
    enquiries = session.exec(
        select(ContactEnquiry)
        .order_by(ContactEnquiry.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    analyses = session.exec(
        select(EnquiryAnalysis).where(
            col(EnquiryAnalysis.enquiry_id).in_([e.id for e in enquiries])
        )
    ).all() if enquiries else []
    analysis_by_enquiry = {a.enquiry_id: a for a in analyses}
    data = []
    for enquiry in enquiries:
        analysis = analysis_by_enquiry.get(enquiry.id)
        missing = 0
        if analysis and analysis.extraction:
            missing = len(analysis.extraction.get("missing_information") or [])
        data.append(
            EnquiryAdminPublic(
                id=enquiry.id,
                name=enquiry.name,
                email=enquiry.email,
                subject=enquiry.subject,
                message=enquiry.message,
                status=enquiry.status,
                created_at=enquiry.created_at,
                analysis_status=analysis.status if analysis else None,
                missing_information_count=missing,
            )
        )
    return EnquiriesAdminPublic(data=data, count=count)


@router.get(
    "/{enquiry_id}/analysis",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=EnquiryAnalysisPublic,
)
def read_enquiry_analysis(enquiry_id: uuid.UUID, session: SessionDep) -> Any:
    """Get the AI analysis (extraction + draft) for an enquiry."""
    if session.get(ContactEnquiry, enquiry_id) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return _get_analysis_or_404(session, enquiry_id)


@router.post(
    "/{enquiry_id}/analysis/reanalyse",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=EnquiryAnalysisPublic,
)
def reanalyse_enquiry(enquiry_id: uuid.UUID, session: SessionDep) -> Any:
    """Re-run the LLM analysis for an enquiry."""
    if session.get(ContactEnquiry, enquiry_id) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    _run_enquiry_analysis(enquiry_id)
    return _get_analysis_or_404(session, enquiry_id)


@router.patch(
    "/{enquiry_id}/analysis",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=EnquiryAnalysisPublic,
)
def update_enquiry_analysis(
    enquiry_id: uuid.UUID,
    analysis_in: EnquiryAnalysisUpdate,
    session: SessionDep,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Edit extraction fields and/or the draft before approval."""
    if session.get(ContactEnquiry, enquiry_id) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    analysis = _get_analysis_or_404(session, enquiry_id)
    data = analysis_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(analysis, field, value)
    analysis.reviewed_by = current_user.id
    analysis.reviewed_at = datetime.utcnow()
    analysis.updated_at = datetime.utcnow()
    session.add(analysis)
    session.commit()
    session.refresh(analysis)
    return analysis


@router.post(
    "/{enquiry_id}/respond",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=Message,
)
def respond_to_enquiry(
    enquiry_id: uuid.UUID,
    respond_in: EnquiryRespond,
    session: SessionDep,
    current_user: User = Depends(get_current_user),
) -> Any:
    """
    Send the (possibly edited) draft reply to the customer. This is the human
    approval step: nothing is sent automatically.
    """
    enquiry = session.get(ContactEnquiry, enquiry_id)
    if enquiry is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    analysis = _get_analysis_or_404(session, enquiry_id)

    if not settings.emails_enabled:
        raise HTTPException(status_code=503, detail="Email is not configured")

    body_html = "<br>".join(html.escape(line) for line in respond_in.body.splitlines())
    sent = send_email_with_logging(
        session=session,
        email_to=enquiry.email,
        subject=respond_in.subject,
        html_content=f"<p>{body_html}</p>",
        email_type="enquiry_response",
        user_id=current_user.id,
        reply_to=settings.EMAILS_FROM_EMAIL or None,
    )
    if not sent:
        raise HTTPException(
            status_code=503,
            detail="Sorry, we couldn't send the reply. Please try again later.",
        )

    now = datetime.utcnow()
    analysis.draft_subject = respond_in.subject
    analysis.draft_body = respond_in.body
    analysis.status = "sent"
    analysis.reviewed_by = current_user.id
    analysis.reviewed_at = now
    analysis.sent_at = now
    analysis.updated_at = now
    session.add(analysis)
    enquiry.status = "responded"
    session.add(enquiry)
    session.commit()
    logger.info(f"Enquiry {enquiry_id} response sent by user {current_user.id}")
    return Message(message="Reply sent.")
