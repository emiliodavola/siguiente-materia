"""Smoke-check a deployed siguiente-materia service over HTTP.

The script is stdlib-only so it can run before installing the project
dependencies. It verifies the static UI, the Plan 2005 payload, a fast
near-complete analyze request and a matching scenario simulation.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

EXPECTED_PLAN_ID: str = "2005"
EXPECTED_SUBJECT_COUNT: int = 48
EXPECTED_PREREQUISITE_COUNT: int = 74
MAX_COURSES_PER_TERM: int = 3
OBJECTIVE_MINIMIZE_GRADUATION_TERM: str = "minimize_graduation_term"
DEFAULT_TIMEOUT_SECONDS: float = 60.0
BODY_SNIPPET_LENGTH: int = 200


class SmokeError(RuntimeError):
    """Report a failed deployment smoke check."""


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """Hold an HTTP status code and response body."""

    status: int
    body: bytes


def parse_base_url(raw: str) -> str:
    """Normalize and validate the target deployment URL.

    Args:
        raw: Base URL supplied on the command line.

    Returns:
        Base URL without a trailing slash.

    Raises:
        SmokeError: When the URL is not an absolute HTTP or HTTPS URL.
    """
    cleaned: str = raw.strip().rstrip("/")
    if not cleaned.startswith(("http://", "https://")):
        raise SmokeError(f"Base URL must start with http:// or https://: {raw!r}")
    return cleaned


def _request(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    timeout: float,
) -> HttpResponse:
    """Send one HTTP request and return its status and body.

    Args:
        url: Absolute URL to request.
        method: HTTP method name.
        data: Optional request body bytes.
        timeout: Request timeout in seconds.

    Returns:
        HTTP status code and response body bytes.

    Raises:
        SmokeError: When the request fails at the network level.
    """
    headers: dict[str, str] = {"Accept": "application/json, text/html, */*"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request: Request = Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            status: int = int(response.status)
            body: bytes = response.read()
            return HttpResponse(status=status, body=body)
    except HTTPError as exc:
        error_body: bytes = exc.read()
        return HttpResponse(status=int(exc.code), body=error_body)
    except (URLError, OSError) as exc:
        raise SmokeError(f"{method} {url} failed: {exc}") from exc


def require_status(label: str, response: HttpResponse, expected: int = 200) -> None:
    """Require an HTTP status code and include a body snippet on failure.

    Args:
        label: Check label such as ``GET /api/plan``.
        response: Observed HTTP response.
        expected: Expected HTTP status code.

    Raises:
        SmokeError: When the status differs from ``expected``.
    """
    if response.status != expected:
        snippet: str = response.body[:BODY_SNIPPET_LENGTH].decode("utf-8", errors="replace")
        raise SmokeError(
            f"{label} returned HTTP {response.status} (expected {expected}): {snippet}"
        )


def decode_json(label: str, body: bytes) -> dict[str, object]:
    """Decode a JSON object response.

    Args:
        label: Check label used in errors.
        body: Response body bytes.

    Returns:
        Decoded JSON object.

    Raises:
        SmokeError: When the body is not a UTF-8 JSON object.
    """
    try:
        payload: object = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SmokeError(f"{label} did not return valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise SmokeError(f"{label} must return a JSON object")
    return cast(dict[str, object], payload)


def validate_plan_payload(payload: dict[str, object]) -> None:
    """Validate Plan 2005 identity, counts and visible metadata.

    Args:
        payload: Decoded ``GET /api/plan`` response.

    Raises:
        SmokeError: When plan identity, counts or display metadata are wrong.
    """
    plan_id: object = payload.get("plan_id")
    if plan_id != EXPECTED_PLAN_ID:
        raise SmokeError(f"/api/plan plan_id must be {EXPECTED_PLAN_ID!r}, got {plan_id!r}")
    subjects: object = payload.get("subjects")
    if not isinstance(subjects, list):
        raise SmokeError("/api/plan subjects must be a list")
    observed_subjects: int = len(cast(list[object], subjects))
    if observed_subjects != EXPECTED_SUBJECT_COUNT:
        raise SmokeError(
            f"/api/plan subjects must contain {EXPECTED_SUBJECT_COUNT} entries, "
            f"got {observed_subjects}"
        )
    prerequisites: object = payload.get("prerequisites")
    if not isinstance(prerequisites, list):
        raise SmokeError("/api/plan prerequisites must be a list")
    observed_prerequisites: int = len(cast(list[object], prerequisites))
    if observed_prerequisites != EXPECTED_PREREQUISITE_COUNT:
        raise SmokeError(
            "/api/plan prerequisites must contain "
            f"{EXPECTED_PREREQUISITE_COUNT} entries, got {observed_prerequisites}"
        )
    updated_at: object = payload.get("updated_at")
    if not isinstance(updated_at, str) or not updated_at.strip():
        raise SmokeError("/api/plan updated_at must be a non-empty date string")
    sources: object = payload.get("sources")
    if not isinstance(sources, list) or len(cast(list[object], sources)) == 0:
        raise SmokeError("/api/plan sources must be a non-empty list")


def extract_mandatory_leaf(payload: dict[str, object]) -> str:
    """Pick a mandatory subject with no dependents for a fast analysis state.

    Args:
        payload: Validated ``GET /api/plan`` payload.

    Returns:
        Subject id of a mandatory subject that is not a prerequisite of any
        other subject.

    Raises:
        SmokeError: When the payload has no usable mandatory leaf subject.
    """
    subjects: list[object] = cast(list[object], payload["subjects"])
    prerequisites: list[object] = cast(list[object], payload["prerequisites"])
    referenced: set[str] = set()
    for raw_edge in prerequisites:
        if not isinstance(raw_edge, dict):
            raise SmokeError("/api/plan prerequisite edges must be objects")
        edge: dict[str, object] = cast(dict[str, object], raw_edge)
        prerequisite_id: object = edge.get("prerequisite_id")
        if not isinstance(prerequisite_id, str):
            raise SmokeError("/api/plan prerequisite edges need string prerequisite_id")
        referenced.add(prerequisite_id)
    mandatory_ids: list[str] = []
    for raw_subject in subjects:
        if not isinstance(raw_subject, dict):
            raise SmokeError("/api/plan subjects entries must be objects")
        subject: dict[str, object] = cast(dict[str, object], raw_subject)
        subject_id: object = subject.get("id")
        kind: object = subject.get("kind")
        if not isinstance(subject_id, str) or not isinstance(kind, str):
            raise SmokeError("/api/plan subjects entries need string id and kind")
        if kind == "mandatory":
            mandatory_ids.append(subject_id)
    leaves: list[str] = sorted(
        subject_id for subject_id in mandatory_ids if subject_id not in referenced
    )
    if not leaves:
        raise SmokeError("/api/plan has no mandatory leaf subject for the smoke state")
    return leaves[-1]


def build_near_complete_statuses(
    payload: dict[str, object],
    pending_subject_id: str,
) -> dict[str, str]:
    """Approve every plan subject except one pending mandatory leaf.

    Args:
        payload: Validated ``GET /api/plan`` payload.
        pending_subject_id: Subject id left pending.

    Returns:
        Mapping of subject id to status accepted by the API.
    """
    subjects: list[object] = cast(list[object], payload["subjects"])
    statuses: dict[str, str] = {}
    for raw_subject in subjects:
        if not isinstance(raw_subject, dict):
            continue
        subject: dict[str, object] = cast(dict[str, object], raw_subject)
        subject_id: object = subject.get("id")
        if isinstance(subject_id, str):
            statuses[subject_id] = "pending" if subject_id == pending_subject_id else "approved"
    return statuses


def _json_bytes(payload: dict[str, object]) -> bytes:
    """Encode a request payload as UTF-8 JSON bytes.

    Args:
        payload: JSON-compatible request object.

    Returns:
        UTF-8 encoded JSON bytes.
    """
    return json.dumps(payload).encode("utf-8")


def _require_analyze_payload(payload: dict[str, object], pending_subject_id: str) -> None:
    """Validate the fast analysis response for the near-complete state.

    Args:
        payload: Decoded ``POST /api/analyze`` response.
        pending_subject_id: Subject id left pending.

    Raises:
        SmokeError: When the analysis response is not the expected fast result.
    """
    if payload.get("plan_id") != EXPECTED_PLAN_ID:
        raise SmokeError(
            f"POST /api/analyze plan_id must be {EXPECTED_PLAN_ID!r}, "
            f"got {payload.get('plan_id')!r}"
        )
    graduation_term: object = payload.get("graduation_term")
    if graduation_term != 1:
        raise SmokeError(
            f"POST /api/analyze graduation_term must be 1 for the smoke state, "
            f"got {graduation_term!r}"
        )
    eligible: object = payload.get("eligible_for_enrollment")
    if not isinstance(eligible, list) or pending_subject_id not in cast(list[object], eligible):
        raise SmokeError(
            f"POST /api/analyze eligible_for_enrollment must include {pending_subject_id!r}"
        )


def _require_simulate_payload(payload: dict[str, object]) -> None:
    """Validate the scenario response for excluding the pending leaf.

    Args:
        payload: Decoded ``POST /api/simulate`` response.

    Raises:
        SmokeError: When the scenario response is not the expected delay.
    """
    if payload.get("feasible") is not True:
        raise SmokeError(
            f"POST /api/simulate feasible must be true, got {payload.get('feasible')!r}"
        )
    if payload.get("base_graduation_term") != 1:
        raise SmokeError(
            "POST /api/simulate base_graduation_term must be 1, "
            f"got {payload.get('base_graduation_term')!r}"
        )
    if payload.get("scenario_graduation_term") != 2:
        raise SmokeError(
            "POST /api/simulate scenario_graduation_term must be 2, "
            f"got {payload.get('scenario_graduation_term')!r}"
        )
    if payload.get("delta_terms") != 1:
        raise SmokeError(
            f"POST /api/simulate delta_terms must be 1, got {payload.get('delta_terms')!r}"
        )


def run_smoke(base_url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> list[str]:
    """Run every deployment smoke check against a base URL.

    Args:
        base_url: Deployment base URL.
        timeout: Per-request timeout in seconds.

    Returns:
        Human-readable lines describing each passed check.

    Raises:
        SmokeError: When a check fails.
    """
    base: str = parse_base_url(base_url)
    checks: list[str] = []

    index: HttpResponse = _request(f"{base}/", timeout=timeout)
    require_status("GET /", index)
    if b"Siguiente materia" not in index.body or b"/app.js" not in index.body:
        raise SmokeError("GET / did not return the student UI HTML")
    checks.append(f"OK GET / ({len(index.body)} bytes)")

    app_js: HttpResponse = _request(f"{base}/app.js", timeout=timeout)
    require_status("GET /app.js", app_js)
    for marker in (b"/api/plan", b"/api/analyze", b"/api/simulate", b"siguiente-materia:ui:v1"):
        if marker not in app_js.body:
            raise SmokeError(f"GET /app.js missing expected marker {marker.decode('ascii')}")
    checks.append(f"OK GET /app.js ({len(app_js.body)} bytes)")

    plan_response: HttpResponse = _request(f"{base}/api/plan", timeout=timeout)
    require_status("GET /api/plan", plan_response)
    plan_payload: dict[str, object] = decode_json("GET /api/plan", plan_response.body)
    validate_plan_payload(plan_payload)
    checks.append(
        f"OK GET /api/plan (plan_id={EXPECTED_PLAN_ID}, subjects={EXPECTED_SUBJECT_COUNT}, "
        f"prerequisites={EXPECTED_PREREQUISITE_COUNT}, updated_at={plan_payload['updated_at']})"
    )

    pending_subject_id: str = extract_mandatory_leaf(plan_payload)
    statuses: dict[str, str] = build_near_complete_statuses(plan_payload, pending_subject_id)
    analyze_request: dict[str, object] = {
        "statuses": statuses,
        "max_courses_per_term": MAX_COURSES_PER_TERM,
        "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    }
    analyze_response: HttpResponse = _request(
        f"{base}/api/analyze",
        method="POST",
        data=_json_bytes(analyze_request),
        timeout=timeout,
    )
    require_status("POST /api/analyze", analyze_response)
    analyze_payload: dict[str, object] = decode_json("POST /api/analyze", analyze_response.body)
    _require_analyze_payload(analyze_payload, pending_subject_id)
    checks.append(f"OK POST /api/analyze (graduation_term=1, pending={pending_subject_id})")

    simulate_request: dict[str, object] = {
        "statuses": statuses,
        "max_courses_per_term": MAX_COURSES_PER_TERM,
        "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        "add": [],
        "remove": [pending_subject_id],
    }
    simulate_response: HttpResponse = _request(
        f"{base}/api/simulate",
        method="POST",
        data=_json_bytes(simulate_request),
        timeout=timeout,
    )
    require_status("POST /api/simulate", simulate_response)
    simulate_payload: dict[str, object] = decode_json("POST /api/simulate", simulate_response.body)
    _require_simulate_payload(simulate_payload)
    checks.append(
        f"OK POST /api/simulate (base=1, scenario=2, delta=1, pending={pending_subject_id})"
    )
    return checks


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Parsed arguments.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Smoke-test a deployed siguiente-materia service."
    )
    parser.add_argument(
        "base_url",
        help="Deployment base URL, for example https://example.onrender.com",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Per-request timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS:g}).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the smoke checks and report results.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        ``0`` when every check passes, ``1`` otherwise.
    """
    args: argparse.Namespace = parse_args(argv)
    base_url: str = str(args.base_url)
    timeout: float = float(args.timeout)
    try:
        checks: list[str] = run_smoke(base_url, timeout=timeout)
    except (SmokeError, KeyboardInterrupt) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    for check in checks:
        print(check)
    print(f"Deployment smoke check passed: {base_url.rstrip('/')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
