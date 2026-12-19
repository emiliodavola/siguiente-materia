"""Local-first web API and static UI server for siguiente-materia.

The server is stateless: it serves the static browser UI and exposes a small
JSON API backed by :mod:`siguiente_materia.engine`. Student state stays in the
browser's ``localStorage``; request bodies are processed in memory and are
never logged or persisted.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import unquote

from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    AnalysisError,
    AnalysisResult,
    ScenarioComparison,
    analyze,
    simulate_change,
)
from siguiente_materia.plan import StudyPlan

DEFAULT_STATIC_DIR: Path = Path(__file__).resolve().parents[2] / "web"
PLAN_METADATA_FILE: str = "plan.json"
MAX_REQUEST_BODY_BYTES: int = 1_000_000
CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class RequestError(ValueError):
    """Report an invalid JSON request body or request shape."""


@dataclass(frozen=True, slots=True)
class PlanMetadata:
    """Hold display metadata read from ``plan.json`` for the UI."""

    updated_at: str | None = None
    sources: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalyzeRequest:
    """Hold a validated ``POST /api/analyze`` request body."""

    statuses: dict[str, str]
    max_courses_per_term: int
    objective: str


@dataclass(frozen=True, slots=True)
class SimulateRequest:
    """Hold a validated ``POST /api/simulate`` request body."""

    statuses: dict[str, str]
    max_courses_per_term: int
    objective: str
    add: tuple[str, ...]
    remove: tuple[str, ...]


def load_plan_metadata(plan_dir: Path) -> PlanMetadata:
    """Read optional display metadata from a canonical plan directory.

    Args:
        plan_dir: Directory containing ``plan.json``.

    Returns:
        Display metadata for the UI.

    Raises:
        ValueError: When ``plan.json`` cannot be read or its optional metadata
            fields have an invalid type.
    """
    plan_path: Path = plan_dir / PLAN_METADATA_FILE
    try:
        raw_metadata: object = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read plan metadata from {plan_path}: {exc}") from exc
    if not isinstance(raw_metadata, dict):
        raise ValueError(f"{plan_path} must contain a JSON object")
    metadata: dict[str, object] = cast(dict[str, object], raw_metadata)
    raw_updated_at: object = metadata.get("updated_at")
    updated_at: str | None = None
    if raw_updated_at is not None:
        if not isinstance(raw_updated_at, str) or not raw_updated_at.strip():
            raise ValueError(f"{plan_path}: updated_at must be a non-empty string")
        updated_at = raw_updated_at
    raw_sources: object = metadata.get("sources", [])
    if not isinstance(raw_sources, list):
        raise ValueError(f"{plan_path}: sources must be a list of strings")
    sources: list[str] = []
    for item in cast(list[object], raw_sources):
        if not isinstance(item, str):
            raise ValueError(f"{plan_path}: sources must be a list of strings")
        sources.append(item)
    return PlanMetadata(updated_at=updated_at, sources=tuple(sources))


def build_plan_payload(
    plan: StudyPlan,
    *,
    metadata: PlanMetadata | None = None,
) -> dict[str, object]:
    """Build the ``GET /api/plan`` response payload.

    Args:
        plan: Validated study plan.
        metadata: Optional display metadata for the UI.

    Returns:
        JSON-compatible plan details with prerequisite edges for display and
        without prerequisite rule logic.
    """
    resolved_metadata: PlanMetadata = metadata if metadata is not None else PlanMetadata()
    prerequisites: list[dict[str, str]] = [
        {"subject_id": subject_id, "prerequisite_id": prerequisite_id}
        for subject_id in sorted(plan.prerequisites)
        for prerequisite_id in sorted(plan.prerequisites[subject_id])
    ]
    return {
        "plan_id": plan.plan_id,
        "name": plan.name,
        "institution": plan.institution,
        "duration_unit": plan.duration_unit,
        "updated_at": resolved_metadata.updated_at,
        "sources": list(resolved_metadata.sources),
        "elective_groups": [
            {"id": group.id, "choose": group.choose} for group in plan.elective_groups
        ],
        "subjects": [
            {
                "id": subject.id,
                "name": subject.name,
                "kind": subject.kind,
                "elective_group": subject.elective_group,
            }
            for subject in plan.subjects
        ],
        "prerequisites": prerequisites,
    }


def serialize_analysis_result(result: AnalysisResult) -> dict[str, object]:
    """Convert an analysis result to its JSON-compatible payload.

    Args:
        result: Engine analysis result.

    Returns:
        JSON-compatible analysis response.
    """
    return {
        "plan_id": result.plan_id,
        "objective": result.objective,
        "graduation_term": result.graduation_term,
        "eligible_for_enrollment": list(result.eligible_for_enrollment),
        "optimal_enrollment_sets": [list(option) for option in result.optimal_enrollment_sets],
        "critical_path": list(result.critical_path),
        "ties_truncated": result.ties_truncated,
    }


def serialize_scenario_comparison(comparison: ScenarioComparison) -> dict[str, object]:
    """Convert a scenario comparison to its JSON-compatible payload.

    Args:
        comparison: Engine scenario comparison.

    Returns:
        JSON-compatible scenario response.
    """
    scenario_term: int | None = (
        comparison.scenario.graduation_term if comparison.scenario is not None else None
    )
    return {
        "base_graduation_term": comparison.base.graduation_term,
        "scenario_graduation_term": scenario_term,
        "delta_terms": comparison.delta_terms,
        "feasible": comparison.feasible,
        "explanation": comparison.explanation,
    }


def _require_json_object(payload: object) -> dict[str, object]:
    """Validate that a decoded JSON body is an object with string keys.

    Args:
        payload: Decoded JSON value.

    Returns:
        The body as a string-keyed mapping.

    Raises:
        RequestError: When the body is not a JSON object.
    """
    if not isinstance(payload, dict):
        raise RequestError("Request body must be a JSON object")
    raw: dict[object, object] = cast(dict[object, object], payload)
    result: dict[str, object] = {}
    for key, value in raw.items():
        if not isinstance(key, str):
            raise RequestError("Request body keys must be strings")
        result[key] = value
    return result


def _parse_statuses(payload: dict[str, object]) -> dict[str, str]:
    """Validate the optional student statuses field.

    Args:
        payload: Request body object.

    Returns:
        Mapping of subject id to status string.

    Raises:
        RequestError: When statuses is not an object of string values.
    """
    if "statuses" not in payload:
        return {}
    raw_statuses: object = payload["statuses"]
    if not isinstance(raw_statuses, dict):
        raise RequestError("statuses must be an object mapping subject ids to statuses")
    items: dict[object, object] = cast(dict[object, object], raw_statuses)
    statuses: dict[str, str] = {}
    for raw_id, raw_status in items.items():
        if not isinstance(raw_id, str):
            raise RequestError("statuses keys must be subject id strings")
        if not isinstance(raw_status, str):
            raise RequestError(f"status for {raw_id} must be a string")
        statuses[raw_id] = raw_status
    return statuses


def _parse_max_courses_per_term(payload: dict[str, object]) -> int:
    """Validate the required ``max_courses_per_term`` field.

    Args:
        payload: Request body object.

    Returns:
        Positive integer course limit.

    Raises:
        RequestError: When the field is missing, not an integer or not positive.
    """
    if "max_courses_per_term" not in payload:
        raise RequestError("max_courses_per_term is required")
    value: object = payload["max_courses_per_term"]
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise RequestError("max_courses_per_term must be a positive integer")
    return value


def _parse_objective(payload: dict[str, object]) -> str:
    """Validate the optional ``objective`` field.

    Args:
        payload: Request body object.

    Returns:
        Objective identifier, or the default objective when omitted.

    Raises:
        RequestError: When the field is present but not a non-empty string.
    """
    if "objective" not in payload:
        return OBJECTIVE_MINIMIZE_GRADUATION_TERM
    value: object = payload["objective"]
    if not isinstance(value, str) or not value.strip():
        raise RequestError("objective must be a non-empty string")
    return value


def _parse_subject_ids(payload: dict[str, object], field: str) -> tuple[str, ...]:
    """Validate an optional array of subject identifiers.

    Args:
        payload: Request body object.
        field: Request field name used in error messages.

    Returns:
        Subject identifiers in request order.

    Raises:
        RequestError: When the field is not an array of strings.
    """
    if field not in payload:
        return ()
    value: object = payload[field]
    if not isinstance(value, list):
        raise RequestError(f"{field} must be an array of subject ids")
    parsed: list[str] = []
    for item in cast(list[object], value):
        if not isinstance(item, str):
            raise RequestError(f"{field} must contain subject id strings")
        parsed.append(item)
    return tuple(parsed)


def parse_analyze_request(payload: object) -> AnalyzeRequest:
    """Validate and normalize a ``POST /api/analyze`` request body.

    Args:
        payload: Decoded JSON body.

    Returns:
        Validated analyze request.

    Raises:
        RequestError: When the body shape or a field type is invalid.
    """
    data: dict[str, object] = _require_json_object(payload)
    return AnalyzeRequest(
        statuses=_parse_statuses(data),
        max_courses_per_term=_parse_max_courses_per_term(data),
        objective=_parse_objective(data),
    )


def parse_simulate_request(payload: object) -> SimulateRequest:
    """Validate and normalize a ``POST /api/simulate`` request body.

    Args:
        payload: Decoded JSON body.

    Returns:
        Validated scenario request.

    Raises:
        RequestError: When the body shape or a field type is invalid.
    """
    data: dict[str, object] = _require_json_object(payload)
    return SimulateRequest(
        statuses=_parse_statuses(data),
        max_courses_per_term=_parse_max_courses_per_term(data),
        objective=_parse_objective(data),
        add=_parse_subject_ids(data, "add"),
        remove=_parse_subject_ids(data, "remove"),
    )


def execute_analyze(plan: StudyPlan, payload: object) -> dict[str, object]:
    """Validate a request body and run the analysis engine.

    Args:
        plan: Validated study plan.
        payload: Decoded JSON body.

    Returns:
        JSON-compatible analysis response.

    Raises:
        RequestError: When the request body is malformed.
        AnalysisError: When the engine rejects the analysis request.
    """
    request: AnalyzeRequest = parse_analyze_request(payload)
    result: AnalysisResult = analyze(
        plan,
        request.statuses,
        max_courses_per_term=request.max_courses_per_term,
        objective=request.objective,
    )
    return serialize_analysis_result(result)


def execute_simulate(plan: StudyPlan, payload: object) -> dict[str, object]:
    """Validate a request body and run a what-if scenario comparison.

    Args:
        plan: Validated study plan.
        payload: Decoded JSON body.

    Returns:
        JSON-compatible scenario response.

    Raises:
        RequestError: When the request body is malformed.
        AnalysisError: When the base analysis request is rejected by the engine.
    """
    request: SimulateRequest = parse_simulate_request(payload)
    comparison: ScenarioComparison = simulate_change(
        plan,
        request.statuses,
        max_courses_per_term=request.max_courses_per_term,
        add=request.add,
        remove=request.remove,
        objective=request.objective,
        max_optimal_enrollment_sets=1,
    )
    return serialize_scenario_comparison(comparison)


def resolve_static_path(static_dir: Path, request_path: str) -> Path | None:
    """Resolve a request path to a file inside the static UI directory.

    Args:
        static_dir: Root directory of the static UI assets.
        request_path: Request target path, optionally including query/fragment.

    Returns:
        Resolved file path inside ``static_dir``, or ``None`` when missing,
        outside the directory, or not a regular file.
    """
    root: Path = static_dir.resolve()
    cleaned: str = request_path.split("#", 1)[0].split("?", 1)[0]
    if not cleaned.startswith("/"):
        return None
    decoded: str = unquote(cleaned)
    if "\x00" in decoded:
        return None
    relative: str = decoded.lstrip("/")
    if relative == "":
        relative = "index.html"
    candidate: Path = (root / relative).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def _content_type(path: Path) -> str:
    """Return the MIME type for a static file.

    Args:
        path: Static file path.

    Returns:
        Content type string, defaulting to ``application/octet-stream``.
    """
    return CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _decode_json_body(raw: bytes) -> object:
    """Decode a UTF-8 JSON request body.

    Args:
        raw: Raw request body bytes.

    Returns:
        Decoded JSON value.

    Raises:
        RequestError: When the body is not UTF-8 or not valid JSON.
    """
    try:
        text: str = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RequestError("Request body must be UTF-8 encoded JSON") from exc
    try:
        decoded: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RequestError("Request body must be valid JSON") from exc
    return decoded


class _UIRequestHandler(BaseHTTPRequestHandler):
    """Serve the static UI files and the stateless JSON API."""

    server_version: str = "SiguienteMateriaUI/1.0"

    def do_GET(self) -> None:
        """Serve the plan API or a static UI file."""
        server: UIServer = cast(UIServer, self.server)
        path: str = self._raw_path()
        if path == "/api/plan":
            payload: dict[str, object] = build_plan_payload(server.plan, metadata=server.metadata)
            self._send_json(HTTPStatus.OK, payload)
            return
        if path in {"/api/analyze", "/api/simulate"}:
            self._method_not_allowed("POST")
            return
        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        file_path: Path | None = resolve_static_path(server.static_dir, path)
        if file_path is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        try:
            body: bytes = file_path.read_bytes()
        except OSError:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        self._send_bytes(HTTPStatus.OK, body, _content_type(file_path))

    def do_POST(self) -> None:
        """Run an API handler or reject unsupported POST targets."""
        server: UIServer = cast(UIServer, self.server)
        path: str = self._raw_path()
        if path == "/api/analyze":
            self._handle_api(server, execute_analyze)
            return
        if path == "/api/simulate":
            self._handle_api(server, execute_simulate)
            return
        if path == "/api/plan":
            self._method_not_allowed("GET")
            return
        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if resolve_static_path(server.static_dir, path) is not None:
            self._method_not_allowed("GET")
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_PUT(self) -> None:
        """Reject PUT requests with 404 or 405."""
        self._reject_unsupported_method()

    def do_DELETE(self) -> None:
        """Reject DELETE requests with 404 or 405."""
        self._reject_unsupported_method()

    def do_PATCH(self) -> None:
        """Reject PATCH requests with 404 or 405."""
        self._reject_unsupported_method()

    def do_HEAD(self) -> None:
        """Reject HEAD requests with 404 or 405."""
        self._reject_unsupported_method()

    def do_OPTIONS(self) -> None:
        """Reject OPTIONS requests with 404 or 405."""
        self._reject_unsupported_method()

    def _raw_path(self) -> str:
        """Return the request path without query string or fragment.

        Returns:
            Request path, normally beginning with ``/``.
        """
        return self.path.split("#", 1)[0].split("?", 1)[0]

    def _reject_unsupported_method(self) -> None:
        """Send 404 for unknown paths or 405 with ``Allow`` for known paths."""
        server: UIServer = cast(UIServer, self.server)
        path: str = self._raw_path()
        allowed: str | None = None
        if path == "/api/plan":
            allowed = "GET"
        elif path in {"/api/analyze", "/api/simulate"}:
            allowed = "POST"
        elif not path.startswith("/api/") and (
            resolve_static_path(server.static_dir, path) is not None
        ):
            allowed = "GET"
        if allowed is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        self._method_not_allowed(allowed)

    def _handle_api(
        self,
        server: UIServer,
        handler: Callable[[StudyPlan, object], dict[str, object]],
    ) -> None:
        """Run one API handler and map request or engine errors to HTTP 400.

        Args:
            server: Server carrying the validated study plan.
            handler: Payload executor for the endpoint.
        """
        try:
            raw_body: bytes = self._read_body()
            body: object = _decode_json_body(raw_body)
            payload: dict[str, object] = handler(server.plan, body)
        except (RequestError, AnalysisError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, payload)

    def _read_body(self) -> bytes:
        """Read the request body without logging or persisting it.

        Returns:
            Raw request body bytes.

        Raises:
            RequestError: When Content-Length is invalid or the body is too large.
        """
        raw_length: str | None = self.headers.get("Content-Length")
        if raw_length is None:
            return b""
        try:
            length: int = int(raw_length)
        except ValueError as exc:
            raise RequestError("Invalid Content-Length header") from exc
        if length < 0:
            raise RequestError("Invalid Content-Length header")
        if length > MAX_REQUEST_BODY_BYTES:
            raise RequestError("Request body is too large")
        data: bytes = self.rfile.read(length)
        return data

    def _method_not_allowed(self, allowed: str) -> None:
        """Send a 405 JSON response advertising the allowed method.

        Args:
            allowed: Allowed HTTP method for the requested path.
        """
        self._send_bytes(
            HTTPStatus.METHOD_NOT_ALLOWED,
            json.dumps({"error": "Method not allowed"}).encode("utf-8"),
            "application/json; charset=utf-8",
            allow=allowed,
        )

    def _send_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
        """Send a JSON response.

        Args:
            status: HTTP status code.
            payload: JSON-serializable response object.
        """
        body: bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _send_bytes(
        self,
        status: HTTPStatus,
        body: bytes,
        content_type: str,
        *,
        allow: str | None = None,
    ) -> None:
        """Write an HTTP response with headers and body.

        Args:
            status: HTTP status code.
            body: Response body bytes.
            content_type: MIME type for the body.
            allow: Optional ``Allow`` header for 405 responses.
        """
        self.send_response(int(status))
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if content_type.startswith("application/json"):
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "no-cache")
        if allow is not None:
            self.send_header("Allow", allow)
        self.end_headers()
        self.wfile.write(body)


class UIServer(ThreadingHTTPServer):
    """HTTP server carrying the validated study plan and static UI directory."""

    plan: StudyPlan
    metadata: PlanMetadata
    static_dir: Path
    daemon_threads: bool = True
    allow_reuse_address: bool = True

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        plan: StudyPlan,
        metadata: PlanMetadata,
        static_dir: Path,
    ) -> None:
        """Initialize the server with its plan, metadata and UI directory.

        Args:
            server_address: Host and port to bind.
            plan: Validated study plan served by the API.
            metadata: Display metadata exposed by ``GET /api/plan``.
            static_dir: Directory containing the static UI files.
        """
        self.plan = plan
        self.metadata = metadata
        self.static_dir = static_dir.resolve()
        super().__init__(server_address, _UIRequestHandler)


def create_server(
    plan: StudyPlan,
    *,
    metadata: PlanMetadata | None = None,
    static_dir: Path = DEFAULT_STATIC_DIR,
    host: str = "127.0.0.1",
    port: int = 0,
) -> UIServer:
    """Create a server for the static UI and stateless JSON API.

    Args:
        plan: Validated study plan.
        metadata: Optional display metadata for the UI; defaults to empty metadata.
        static_dir: Directory containing the static UI files.
        host: Interface to bind.
        port: Port to bind; ``0`` selects a free port.

    Returns:
        Configured UI server ready to serve requests.

    Raises:
        ValueError: When the static UI directory does not exist.
    """
    resolved_static: Path = static_dir.resolve()
    if not resolved_static.is_dir():
        raise ValueError(f"Static UI directory not found: {resolved_static}")
    resolved_metadata: PlanMetadata = metadata if metadata is not None else PlanMetadata()
    return UIServer(
        (host, port),
        plan=plan,
        metadata=resolved_metadata,
        static_dir=resolved_static,
    )
