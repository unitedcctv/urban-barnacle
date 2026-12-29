#!/usr/bin/env python3
"""Evaluate enquiry analysis against golden cases (requires ANTHROPIC_API_KEY).

Usage: uv run python scripts/eval_enquiries.py [--verbose]

Runs each case in app/tests/evals/enquiry_cases.json through
analyse_enquiry and scores the expected fields. `null` expectations mean the
field must be empty/unset. Prints per-case field accuracy, draft presence,
cost and latency, plus a total score. Exit code 1 if any case errors.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402
from app.services.enquiry_ai import analyse_enquiry  # noqa: E402

CASES_PATH = (
    Path(__file__).resolve().parent.parent
    / "app/tests/evals/enquiry_cases.json"
)


def _norm(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip().lower()
    if isinstance(value, list):
        return sorted(str(v).strip().lower() for v in value)
    return value


def _matches(actual, expected) -> bool:
    if expected is None:
        return actual in (None, "", [], {})
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return actual is not None and abs(float(actual) - float(expected)) < 1e-6
        except (TypeError, ValueError):
            return False
    return _norm(actual) == _norm(expected)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if not settings.ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY is not set; cannot run live evaluation.")
        return 2

    cases = json.loads(CASES_PATH.read_text())
    total_checks = 0
    passed_checks = 0
    failures = 0
    total_cost = 0.0
    total_latency = 0

    for case in cases:
        inp = case["input"]
        try:
            run = analyse_enquiry(
                name=inp["name"],
                email=inp["email"],
                subject=inp.get("subject") or None,
                message=inp["message"],
            )
        except Exception as exc:
            failures += 1
            print(f"FAIL {case['name']}: {exc}")
            continue

        extraction = run.result.model_dump(exclude={"draft_subject", "draft_body"})
        case_checks = 0
        case_passed = 0
        misses = []
        for field, expected in case.get("expect", {}).items():
            case_checks += 1
            total_checks += 1
            if _matches(extraction.get(field), expected):
                case_passed += 1
                passed_checks += 1
            else:
                misses.append(
                    f"{field}: expected {expected!r}, got {extraction.get(field)!r}"
                )
        cost = (
            run.input_tokens * settings.ENQUIRY_AI_INPUT_COST_PER_MTOK
            + run.output_tokens * settings.ENQUIRY_AI_OUTPUT_COST_PER_MTOK
        ) / 1_000_000
        total_cost += cost
        total_latency += run.latency_ms
        has_draft = bool(run.result.draft_subject and run.result.draft_body)

        status = "PASS" if not misses and has_draft else "FAIL"
        if misses or not has_draft:
            failures += 1
        print(
            f"{status} {case['name']}: {case_passed}/{case_checks} fields, "
            f"draft={'yes' if has_draft else 'NO'}, "
            f"cost=${cost:.5f}, {run.latency_ms}ms"
        )
        for miss in misses:
            print(f"    - {miss}")
        if args.verbose:
            print(f"    extraction: {json.dumps(extraction, indent=2, default=str)}")

    print(
        f"\n{passed_checks}/{total_checks} field checks passed, "
        f"{failures} case failures, "
        f"total cost ${total_cost:.4f}, avg latency {total_latency // max(len(cases), 1)}ms"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
