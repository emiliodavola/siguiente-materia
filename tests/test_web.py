"""Tests for the local-first web API and static UI server."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    AnalysisError,
    AnalysisResult,
    ScenarioComparison,
)
from siguiente_materia.plan import ElectiveGroup, StudyPlan, Subject
from siguiente_materia.web import (
    DEFAULT_STATIC_DIR,
    AnalyzeRequest,
    PlanMetadata,
    RequestError,
    SimulateRequest,
    UIServer,
    build_plan_payload,
    create_server,
    execute_analyze,
    execute_simulate,
    load_plan_metadata,
    parse_analyze_request,
    parse_simulate_request,
    resolve_static_path,
    serialize_analysis_result,
    serialize_scenario_comparison,
)

PLAN_DIR: Path = Path(__file__).resolve().parents[1] / "data" / "plans" / "2005"


def _plan(
    specs: tuple[tuple[str, str | None], ...],
    prereqs: dict[str, tuple[str, ...]] | None = None,
    groups: tuple[ElectiveGroup, ...] = (),
) -> StudyPlan:
    """Build a small in-memory study plan for web tests.

    Args:
        specs: Subject id and elective group (or ``None`` for mandatory).
        prereqs: Optional mapping of subject id to prerequisite ids.
        groups: Elective groups for the plan.

    Returns:
        In-memory study plan.
    """
    prerequisite_map: dict[str, tuple[str, ...]] = prereqs or {}
    subjects: tuple[Subject, ...] = tuple(
        Subject(
            id=subject_id,
            name=subject_id.replace("_", " ").title(),
            kind="elective" if group is not None else "mandatory",
            elective_group=group,
            duration_terms=1,
        )
        for subject_id, group in specs
    )
    plan_prerequisites: dict[str, tuple[str, ...]] = {
        subject_id: prerequisite_map.get(subject_id, ()) for subject_id, _group in specs
    }
    return StudyPlan(
        schema_version=1,
        plan_id="test",
        name="Test plan",
        institution="Test",
        duration_unit="term",
        elective_groups=groups,
        subjects=subjects,
        prerequisites=plan_prerequisites,
    )


def _chain_plan() -> StudyPlan:
    """Build the ``a -> b -> c`` chain plan used by the solver tests.

    Returns:
        In-memory study plan with a three-subject chain.
    """
    return _plan(
        (("a", None), ("b", None), ("c", None)),
        {"b": ("a",), "c": ("b",)},
    )


def _http_request(
    url: str,
    *,
    data: bytes | None = None,
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Perform an HTTP request and return its status, headers and body.

    Args:
        url: Absolute URL to request.
        data: Optional request body bytes.
        method: HTTP method name.
        headers: Optional request headers.

    Returns:
        Status code, lowercase header mapping and response body bytes.
    """
    request: Request = Request(url, data=data, method=method, headers=headers or {})
    try:
        with urlopen(request, timeout=10) as response:
            status: int = int(response.status)
            response_headers: dict[str, str] = {
                key.lower(): value for key, value in response.headers.items()
            }
            return status, response_headers, response.read()
    except HTTPError as exc:
        error_headers: dict[str, str] = {key.lower(): value for key, value in exc.headers.items()}
        return int(exc.code), error_headers, exc.read()


def test_build_plan_payload_serializes_plan_metadata() -> None:
    """The plan payload exposes display fields and no prerequisite rules."""
    plan: StudyPlan = _plan(
        (("a", None), ("bio", "optativas")),
        {"bio": ("a",)},
        groups=(ElectiveGroup(id="optativas", choose=1),),
    )
    metadata: PlanMetadata = PlanMetadata(
        updated_at="2026-12-18",
        sources=("https://untref.edu.ar/carrera/estadistica", "Legacy Plan 2005"),
    )
    payload: dict[str, object] = build_plan_payload(plan, metadata=metadata)
    assert set(payload) == {
        "plan_id",
        "name",
        "institution",
        "duration_unit",
        "updated_at",
        "sources",
        "elective_groups",
        "subjects",
        "prerequisites",
    }
    assert payload["plan_id"] == "test"
    assert payload["updated_at"] == "2026-12-18"
    assert payload["sources"] == [
        "https://untref.edu.ar/carrera/estadistica",
        "Legacy Plan 2005",
    ]
    assert payload["elective_groups"] == [{"id": "optativas", "choose": 1}]
    subjects: list[dict[str, object]] = cast(list[dict[str, object]], payload["subjects"])
    assert subjects == [
        {"id": "a", "name": "A", "kind": "mandatory", "elective_group": None},
        {"id": "bio", "name": "Bio", "kind": "elective", "elective_group": "optativas"},
    ]
    assert all("prerequisites" not in subject for subject in subjects)
    assert payload["prerequisites"] == [{"subject_id": "bio", "prerequisite_id": "a"}]


def test_build_plan_payload_orders_prerequisites_deterministically() -> None:
    """Prerequisite edges serialize in deterministic subject/prerequisite order."""
    plan: StudyPlan = _plan(
        (("z", None), ("m", None), ("a", None)),
        {"z": ("a",), "m": ("z", "a")},
    )
    payload: dict[str, object] = build_plan_payload(plan)
    assert payload["prerequisites"] == [
        {"subject_id": "m", "prerequisite_id": "a"},
        {"subject_id": "m", "prerequisite_id": "z"},
        {"subject_id": "z", "prerequisite_id": "a"},
    ]


def test_serialize_analysis_result_uses_json_lists() -> None:
    """Analysis results serialize tuples as JSON-compatible lists."""
    result: AnalysisResult = AnalysisResult(
        plan_id="test",
        objective=OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        graduation_term=2,
        eligible_for_enrollment=("a", "b"),
        optimal_enrollment_sets=(("a",), ("a", "b")),
        critical_path=("a", "b"),
        ties_truncated=True,
    )
    payload: dict[str, object] = serialize_analysis_result(result)
    assert payload == {
        "plan_id": "test",
        "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        "graduation_term": 2,
        "eligible_for_enrollment": ["a", "b"],
        "optimal_enrollment_sets": [["a"], ["a", "b"]],
        "critical_path": ["a", "b"],
        "ties_truncated": True,
    }


def test_serialize_scenario_comparison_handles_feasible_and_infeasible() -> None:
    """Scenario payloads expose both terms, delta and feasibility."""
    base: AnalysisResult = AnalysisResult(
        plan_id="test",
        objective=OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        graduation_term=3,
        eligible_for_enrollment=("a",),
        optimal_enrollment_sets=(("a",),),
        critical_path=("a", "b", "c"),
    )
    scenario: AnalysisResult = AnalysisResult(
        plan_id="test",
        objective=OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        graduation_term=4,
        eligible_for_enrollment=("a",),
        optimal_enrollment_sets=(("a",),),
        critical_path=("a", "b", "c"),
    )
    feasible: ScenarioComparison = ScenarioComparison(
        base=base,
        scenario=scenario,
        delta_terms=1,
        feasible=True,
        explanation="Graduation is delayed by 1 term(s).",
    )
    feasible_payload: dict[str, object] = serialize_scenario_comparison(feasible)
    assert feasible_payload == {
        "base_graduation_term": 3,
        "scenario_graduation_term": 4,
        "delta_terms": 1,
        "feasible": True,
        "explanation": "Graduation is delayed by 1 term(s).",
    }
    infeasible: ScenarioComparison = ScenarioComparison(
        base=base,
        scenario=None,
        delta_terms=None,
        feasible=False,
        explanation="Subject c is not eligible for enrollment in term 1",
    )
    infeasible_payload: dict[str, object] = serialize_scenario_comparison(infeasible)
    assert infeasible_payload == {
        "base_graduation_term": 3,
        "scenario_graduation_term": None,
        "delta_terms": None,
        "feasible": False,
        "explanation": "Subject c is not eligible for enrollment in term 1",
    }


def test_parse_analyze_request_accepts_valid_body_and_defaults() -> None:
    """Analyze requests validate statuses, limit and objective types."""
    request: AnalyzeRequest = parse_analyze_request(
        {
            "statuses": {"a": "approved"},
            "max_courses_per_term": 3,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        }
    )
    assert request.statuses == {"a": "approved"}
    assert request.max_courses_per_term == 3
    assert request.objective == OBJECTIVE_MINIMIZE_GRADUATION_TERM
    defaults: AnalyzeRequest = parse_analyze_request({"max_courses_per_term": 2})
    assert defaults.statuses == {}
    assert defaults.objective == OBJECTIVE_MINIMIZE_GRADUATION_TERM


def test_parse_analyze_request_rejects_malformed_bodies() -> None:
    """Malformed analyze bodies raise ``RequestError`` before the solver runs."""
    invalid_bodies: list[object] = [
        [],
        "not an object",
        {"max_courses_per_term": 2, "statuses": []},
        {"max_courses_per_term": 2, "statuses": {"a": 1}},
        {"statuses": {}},
        {"max_courses_per_term": True},
        {"max_courses_per_term": 0},
        {"max_courses_per_term": "2"},
        {"max_courses_per_term": 2, "objective": 5},
        {"max_courses_per_term": 2, "objective": "  "},
    ]
    for body in invalid_bodies:
        with pytest.raises(RequestError):
            parse_analyze_request(body)


def test_parse_simulate_request_validates_add_and_remove_lists() -> None:
    """Simulate requests validate optional add/remove subject id arrays."""
    request: SimulateRequest = parse_simulate_request(
        {
            "statuses": {},
            "max_courses_per_term": 2,
            "add": ["a"],
            "remove": ["b"],
        }
    )
    assert request.add == ("a",)
    assert request.remove == ("b",)
    defaults: SimulateRequest = parse_simulate_request({"max_courses_per_term": 2})
    assert defaults.add == ()
    assert defaults.remove == ()
    invalid_bodies: list[object] = [
        {"max_courses_per_term": 2, "add": "a"},
        {"max_courses_per_term": 2, "remove": ["b", 1]},
        {"max_courses_per_term": 2, "add": None},
    ]
    for body in invalid_bodies:
        with pytest.raises(RequestError):
            parse_simulate_request(body)


def test_execute_analyze_returns_result_payload_for_small_plan() -> None:
    """The analyze handler applies the plan statuses and serializes results."""
    plan: StudyPlan = _chain_plan()
    payload: dict[str, object] = execute_analyze(
        plan,
        {
            "statuses": {"a": "approved"},
            "max_courses_per_term": 2,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        },
    )
    assert payload == {
        "plan_id": "test",
        "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        "graduation_term": 2,
        "eligible_for_enrollment": ["b"],
        "optimal_enrollment_sets": [["b"]],
        "critical_path": ["b", "c"],
        "ties_truncated": False,
    }


def test_execute_analyze_propagates_engine_errors() -> None:
    """Engine validation errors propagate for the HTTP layer to map to 400."""
    plan: StudyPlan = _chain_plan()
    with pytest.raises(AnalysisError):
        execute_analyze(
            plan,
            {
                "statuses": {"unknown": "approved"},
                "max_courses_per_term": 2,
                "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
            },
        )


def test_execute_simulate_reports_delta_and_infeasible_scenario() -> None:
    """The simulate handler compares a valid change and reports infeasible adds."""
    plan: StudyPlan = _chain_plan()
    feasible_payload: dict[str, object] = execute_simulate(
        plan,
        {
            "statuses": {},
            "max_courses_per_term": 2,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
            "add": [],
            "remove": ["a"],
        },
    )
    assert feasible_payload["base_graduation_term"] == 3
    assert feasible_payload["scenario_graduation_term"] == 4
    assert feasible_payload["delta_terms"] == 1
    assert feasible_payload["feasible"] is True
    assert isinstance(feasible_payload["explanation"], str)
    infeasible_payload: dict[str, object] = execute_simulate(
        plan,
        {
            "statuses": {},
            "max_courses_per_term": 2,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
            "add": ["c"],
            "remove": [],
        },
    )
    assert infeasible_payload["base_graduation_term"] == 3
    assert infeasible_payload["scenario_graduation_term"] is None
    assert infeasible_payload["delta_terms"] is None
    assert infeasible_payload["feasible"] is False
    assert isinstance(infeasible_payload["explanation"], str)


def test_load_plan_metadata_reads_optional_fields(tmp_path: Path) -> None:
    """Plan metadata loads updated_at and sources, tolerating missing values.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    metadata: PlanMetadata = load_plan_metadata(PLAN_DIR)
    assert metadata.updated_at == "2026-12-18"
    assert metadata.sources
    minimal_dir: Path = tmp_path / "plan"
    minimal_dir.mkdir()
    (minimal_dir / "plan.json").write_text(
        json.dumps({"schema_version": 1, "plan_id": "minimal"}),
        encoding="utf-8",
    )
    minimal: PlanMetadata = load_plan_metadata(minimal_dir)
    assert minimal.updated_at is None
    assert minimal.sources == ()
    (minimal_dir / "plan.json").write_text(
        json.dumps({"updated_at": 5, "sources": "bad"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_plan_metadata(minimal_dir)


def test_resolve_static_path_blocks_traversal(tmp_path: Path) -> None:
    """Static path resolution stays inside the static directory.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    static_dir: Path = tmp_path / "web"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    (static_dir / "styles.css").write_text("body {}", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    index_path: Path | None = resolve_static_path(static_dir, "/")
    assert index_path == (static_dir / "index.html").resolve()
    css_path: Path | None = resolve_static_path(static_dir, "/styles.css?v=1")
    assert css_path == (static_dir / "styles.css").resolve()
    assert resolve_static_path(static_dir, "/../secret.txt") is None
    assert resolve_static_path(static_dir, "/..%2fsecret.txt") is None
    assert resolve_static_path(static_dir, "/missing.js") is None
    assert resolve_static_path(static_dir, "/%2e%2e/secret.txt") is None


def test_http_server_smoke_routes_and_errors() -> None:
    """The ephemeral server serves the UI, the API and 400/404/405 responses."""
    plan: StudyPlan = _chain_plan()
    metadata: PlanMetadata = PlanMetadata(updated_at="2026-12-18", sources=("test",))
    server: UIServer = create_server(
        plan,
        metadata=metadata,
        static_dir=DEFAULT_STATIC_DIR,
        host="127.0.0.1",
        port=0,
    )
    base_url: str = f"http://127.0.0.1:{server.server_address[1]}"
    thread: threading.Thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        index_status: int = _http_request(base_url + "/")[0]
        index_body: bytes = _http_request(base_url + "/")[2]
        assert index_status == 200
        assert b"Siguiente materia" in index_body
        assert b"/app.js" in index_body
        assert b"graph.css" in index_body
        assert b"Vista lista" not in index_body
        assert b"graph.html" not in index_body
        removed_graph_status: int = _http_request(base_url + "/graph.html")[0]
        assert removed_graph_status == 404
        removed_graph_js_status: int = _http_request(base_url + "/graph.js")[0]
        assert removed_graph_js_status == 404
        graph_css_status: int = _http_request(base_url + "/graph.css")[0]
        assert graph_css_status == 200
        app_js_status: int = _http_request(base_url + "/app.js")[0]
        app_js_body: bytes = _http_request(base_url + "/app.js")[2]
        assert app_js_status == 200
        assert b"siguiente-materia:ui:v1" in app_js_body
        assert b"/api/analyze" in app_js_body
        assert b"/api/simulate" in app_js_body
        plan_status: int = _http_request(base_url + "/api/plan")[0]
        plan_body: dict[str, object] = cast(
            dict[str, object], json.loads(_http_request(base_url + "/api/plan")[2].decode("utf-8"))
        )
        assert plan_status == 200
        assert plan_body["plan_id"] == "test"
        assert plan_body["updated_at"] == "2026-12-18"
        assert plan_body["prerequisites"] == [
            {"subject_id": "b", "prerequisite_id": "a"},
            {"subject_id": "c", "prerequisite_id": "b"},
        ]
        missing_status: int = _http_request(base_url + "/api/unknown")[0]
        missing_body: dict[str, object] = cast(
            dict[str, object],
            json.loads(_http_request(base_url + "/api/unknown")[2].decode("utf-8")),
        )
        assert missing_status == 404
        assert "error" in missing_body
        not_allowed_plan: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/plan", method="POST", data=b"{}"
        )
        assert not_allowed_plan[0] == 405
        assert "GET" in not_allowed_plan[1].get("allow", "")
        not_allowed_analyze: int = _http_request(base_url + "/api/analyze")[0]
        assert not_allowed_analyze == 405
        malformed: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/analyze",
            method="POST",
            data=b"{",
            headers={"Content-Type": "application/json"},
        )
        assert malformed[0] == 400
        malformed_body: dict[str, object] = cast(
            dict[str, object], json.loads(malformed[2].decode("utf-8"))
        )
        assert "error" in malformed_body
        analyze_body: bytes = json.dumps(
            {
                "statuses": {"a": "approved"},
                "max_courses_per_term": 2,
                "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
            }
        ).encode("utf-8")
        analyze: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/analyze",
            method="POST",
            data=analyze_body,
            headers={"Content-Type": "application/json"},
        )
        assert analyze[0] == 200
        analyze_payload: dict[str, object] = cast(
            dict[str, object], json.loads(analyze[2].decode("utf-8"))
        )
        assert analyze_payload["graduation_term"] == 2
        invalid_body: bytes = json.dumps({"statuses": {"unknown": "approved"}}).encode("utf-8")
        invalid: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/analyze",
            method="POST",
            data=invalid_body,
            headers={"Content-Type": "application/json"},
        )
        assert invalid[0] == 400
        invalid_payload: dict[str, object] = cast(
            dict[str, object], json.loads(invalid[2].decode("utf-8"))
        )
        assert "error" in invalid_payload
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
