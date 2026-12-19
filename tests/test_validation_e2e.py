"""End-to-end HTTP validation for the real Plan 2005 UI and stateless API.

The test serves the committed static UI and runs the real engine through
``create_server`` (the same server started by ``scripts/serve_ui.py``). Browser
DOM, localStorage and manual interaction remain part of the manual review kit.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from siguiente_materia.engine import OBJECTIVE_MINIMIZE_GRADUATION_TERM
from siguiente_materia.plan import StudyPlan, load_plan
from siguiente_materia.web import (
    DEFAULT_STATIC_DIR,
    PlanMetadata,
    UIServer,
    create_server,
    load_plan_metadata,
)

PLAN_DIR: Path = Path(__file__).resolve().parents[1] / "data" / "plans" / "2005"
TWO_APPROVED_ELECTIVES: frozenset[str] = frozenset({"bioestadistica", "psicometria"})
PENDING_LOW_LIMIT: tuple[str, ...] = (
    "analisis_exploratorio_de_datos",
    "ingles_3",
    "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
)


def _low_limit_statuses(plan: StudyPlan) -> dict[str, str]:
    """Build the near-complete low-limit student state as API strings.

    Args:
        plan: Validated Plan 2005 study plan.

    Returns:
        Mapping of subject id to ``"approved"`` or ``"pending"`` strings.
    """
    mandatory: set[str] = {subject.id for subject in plan.subjects if subject.kind == "mandatory"}
    pending: set[str] = set(PENDING_LOW_LIMIT)
    approved: set[str] = (mandatory - pending) | set(TWO_APPROVED_ELECTIVES)
    statuses: dict[str, str] = {subject_id: "approved" for subject_id in approved}
    for subject_id in pending:
        statuses[subject_id] = "pending"
    return statuses


def _http_request(
    url: str,
    *,
    data: bytes | None = None,
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Perform an HTTP request and return status, headers and body.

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


def test_real_plan_2005_ui_and_api_end_to_end() -> None:
    """Serve the UI, plan payload, fast analysis and scenario over HTTP.

    The student state is near-complete (three pending mandatory subjects and
    two approved optatives), so the real Plan 2005 solver stays fast. The test
    does not drive a browser; it confirms the real static UI/API stack returns
    the expected status codes and key fields.
    """
    plan: StudyPlan = load_plan(PLAN_DIR)
    metadata: PlanMetadata = load_plan_metadata(PLAN_DIR)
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
        index_response: tuple[int, dict[str, str], bytes] = _http_request(base_url + "/")
        assert index_response[0] == 200
        assert "text/html" in index_response[1].get("content-type", "")
        assert b"Siguiente materia" in index_response[2]
        assert b"/app.js" in index_response[2]
        assert b"/graph.css" in index_response[2]
        app_response: tuple[int, dict[str, str], bytes] = _http_request(base_url + "/app.js")
        assert app_response[0] == 200
        plan_response: tuple[int, dict[str, str], bytes] = _http_request(base_url + "/api/plan")
        assert plan_response[0] == 200
        assert "application/json" in plan_response[1].get("content-type", "")
        plan_payload: dict[str, object] = cast(
            dict[str, object],
            json.loads(plan_response[2].decode("utf-8")),
        )
        assert plan_payload["plan_id"] == "2005"
        assert plan_payload["updated_at"] == "2026-12-18"
        subjects: list[object] = cast(list[object], plan_payload["subjects"])
        prerequisites: list[object] = cast(list[object], plan_payload["prerequisites"])
        assert len(subjects) == 48
        assert len(prerequisites) == 74
        assert {
            "subject_id": "bioestadistica",
            "prerequisite_id": "introduccion_a_la_biometria",
        } in prerequisites
        statuses: dict[str, str] = _low_limit_statuses(plan)
        analyze_payload: dict[str, object] = {
            "statuses": statuses,
            "max_courses_per_term": 2,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
        }
        analyze_body: bytes = json.dumps(analyze_payload).encode("utf-8")
        analyze_response: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/analyze",
            method="POST",
            data=analyze_body,
            headers={"Content-Type": "application/json"},
        )
        assert analyze_response[0] == 200
        analyze_result: dict[str, object] = cast(
            dict[str, object],
            json.loads(analyze_response[2].decode("utf-8")),
        )
        assert analyze_result["plan_id"] == "2005"
        assert analyze_result["objective"] == OBJECTIVE_MINIMIZE_GRADUATION_TERM
        assert analyze_result["graduation_term"] == 2
        assert analyze_result["eligible_for_enrollment"] == [
            "analisis_exploratorio_de_datos",
            "econometria",
            "estadistica_actuarial_y_de_seguros",
            "ingles_3",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
            "tecnicas_de_investigacion_en_ciencias_sociales",
            "tecnicas_de_muestreo_aplicado",
        ]
        enrollment_sets: list[list[str]] = cast(
            list[list[str]],
            analyze_result["optimal_enrollment_sets"],
        )
        assert len(enrollment_sets) == 6
        assert all(1 <= len(option) <= 2 for option in enrollment_sets)
        assert ["analisis_exploratorio_de_datos"] in enrollment_sets
        assert analyze_result["critical_path"] == ["analisis_exploratorio_de_datos"]
        assert analyze_result["ties_truncated"] is False
        simulate_payload: dict[str, object] = {
            "statuses": statuses,
            "max_courses_per_term": 3,
            "objective": OBJECTIVE_MINIMIZE_GRADUATION_TERM,
            "add": [],
            "remove": ["analisis_exploratorio_de_datos"],
        }
        simulate_body: bytes = json.dumps(simulate_payload).encode("utf-8")
        simulate_response: tuple[int, dict[str, str], bytes] = _http_request(
            base_url + "/api/simulate",
            method="POST",
            data=simulate_body,
            headers={"Content-Type": "application/json"},
        )
        assert simulate_response[0] == 200
        simulate_result: dict[str, object] = cast(
            dict[str, object],
            json.loads(simulate_response[2].decode("utf-8")),
        )
        assert simulate_result["base_graduation_term"] == 1
        assert simulate_result["scenario_graduation_term"] == 2
        assert simulate_result["delta_terms"] == 1
        assert simulate_result["feasible"] is True
        assert simulate_result["explanation"] == "Graduation is delayed by 1 term(s)."
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
