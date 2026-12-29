"""LLM analysis of contact-form enquiries via the Anthropic API.

One call produces a structured extraction plus a draft reply, validated
against Pydantic models. All customer-visible output is reviewed by a human
before anything is sent.
"""

import logging
import time
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.services.enquiry_prompts import (
    CURRENT_PROMPT_VERSION,
    PROMPT_VERSIONS,
)

logger = logging.getLogger(__name__)


class EnquiryExtraction(BaseModel):
    customer_type: Literal["commercial", "residential", "other", "unknown"] = "unknown"
    project: Optional[str] = None
    location: Optional[str] = None
    product: Optional[str] = None
    quantity: Optional[int] = None
    requested_height_mm: Optional[float] = None
    colour: Optional[str] = None
    delivery_deadline: Optional[str] = None
    requested_action: Literal[
        "quotation", "order", "custom", "information", "other", "unknown"
    ] = "unknown"
    missing_information: list[str] = Field(default_factory=list)
    technical_review: list[str] = Field(default_factory=list)
    summary: Optional[str] = None


class EnquiryAnalysisResult(EnquiryExtraction):
    draft_subject: str = ""
    draft_body: str = ""


class EnquiryAnalysisRun(BaseModel):
    result: EnquiryAnalysisResult
    prompt_version: int
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


ANALYSIS_TOOL = {
    "name": "submit_enquiry_analysis",
    "description": "Submit the structured enquiry analysis and draft reply.",
    "input_schema": EnquiryAnalysisResult.model_json_schema(),
}

_RETRYABLE = (
    anthropic.RateLimitError,
    anthropic.APIConnectionError,
    anthropic.APITimeoutError,
    anthropic.InternalServerError,
    anthropic.OverloadedError,
    anthropic.ServiceUnavailableError,
)


def _client() -> anthropic.Anthropic:
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not configured")
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=30.0)


@retry(
    retry=retry_if_exception_type(_RETRYABLE),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    stop=stop_after_attempt(3),
    reraise=True,
)
def _create_message(client: anthropic.Anthropic, **kwargs):
    return client.messages.create(**kwargs)


def _extract_tool_input(response) -> dict:
    for block in response.content:
        if block.type == "tool_use" and block.name == ANALYSIS_TOOL["name"]:
            return block.input
    raise ValueError("Model response did not contain the analysis tool call")


def analyse_enquiry(
    *,
    name: str,
    email: str,
    subject: Optional[str],
    message: str,
    prompt_version: Optional[int] = None,
) -> EnquiryAnalysisRun:
    """Analyse an enquiry. Raises on LLM/validation failure after retries."""
    version = prompt_version or CURRENT_PROMPT_VERSION
    system_prompt, user_template = PROMPT_VERSIONS[version]
    messages = [
        {
            "role": "user",
            "content": user_template.format(
                name=name, email=email, subject=subject or "", message=message
            ),
        }
    ]
    client = _client()
    started = time.monotonic()

    kwargs = dict(
        model=settings.ENQUIRY_AI_MODEL,
        max_tokens=4096,
        system=system_prompt,
        tools=[ANALYSIS_TOOL],
        tool_choice={"type": "tool", "name": ANALYSIS_TOOL["name"]},
    )

    last_error: Exception | None = None
    for attempt in range(2):
        response = _create_message(client, messages=messages, **kwargs)
        try:
            result = EnquiryAnalysisResult.model_validate(_extract_tool_input(response))
            break
        except Exception as exc:  # pydantic ValidationError / missing tool call
            last_error = exc
            if attempt == 0:
                # One corrective retry: tell the model what failed validation.
                messages = messages + [
                    {
                        "role": "user",
                        "content": (
                            "Your previous response failed validation: "
                            f"{exc}. Please call the tool again with corrected values."
                        ),
                    }
                ]
            else:
                raise
    else:  # pragma: no cover - loop always breaks or raises
        raise last_error or RuntimeError("analysis failed")

    latency_ms = int((time.monotonic() - started) * 1000)
    usage = getattr(response, "usage", None)
    return EnquiryAnalysisRun(
        result=result,
        prompt_version=version,
        model=settings.ENQUIRY_AI_MODEL,
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        latency_ms=latency_ms,
    )


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * settings.ENQUIRY_AI_INPUT_COST_PER_MTOK
        + output_tokens * settings.ENQUIRY_AI_OUTPUT_COST_PER_MTOK
    ) / 1_000_000
