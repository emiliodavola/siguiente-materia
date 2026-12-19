"""Tests for the deployment smoke-check script."""

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

from siguiente_materia.plan import StudyPlan, Subject, load_plan
from siguiente_materia.web import PlanMetadata, UIServer, create_server, load_plan_metadata

ROOT: Path = Path(__file__).resolve().parents[1]
SCRIPT: Path = ROOT / "scripts" / "smoke_deployment.py"
PLAN_DIR: Path = ROOT / "data" / "plans" / "2005"


def _plan(plan_id: str) -> StudyPlan:
    """Build a one-subject plan for negative smoke tests.

    Args:
        plan_id: Plan identifier returned by the API.

    Returns:
        In-memory plan that does not match the deployed Plan 2005 contract.
    """
    subject: Subject = Subject(
        id="curso_de_ingreso",
        name="Curso de ingreso",
        kind="mandatory",
        elective_group=None,
        duration_terms=1,
    )
    return StudyPlan(
        schema_version=1,
        plan_id=plan_id,
        name="Test plan",
        institution="Test",
        duration_unit="term",
        elective_groups=(),
        subjects=(subject,),
        prerequisites={"curso_de_ingreso": ()},
    )


def _run_smoke(base_url: str) -> subprocess.CompletedProcess[str]:
    """Run the smoke script against a base URL.

    Args:
        base_url: Server base URL.

    Returns:
        Completed subprocess result with captured output.
    """
    return subprocess.run(
        [sys.executable, str(SCRIPT), base_url],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _run_against(plan: StudyPlan, metadata: PlanMetadata) -> subprocess.CompletedProcess[str]:
    """Run the smoke script against an ephemeral server serving a plan.

    Args:
        plan: Plan served by the API.
        metadata: Plan display metadata.

    Returns:
        Completed subprocess result with captured output.
    """
    server: UIServer = create_server(plan, metadata=metadata, host="127.0.0.1", port=0)
    thread: threading.Thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url: str = f"http://127.0.0.1:{server.server_address[1]}"
        return _run_smoke(base_url)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_smoke_script_passes_against_plan_2005() -> None:
    """The smoke script validates the UI, plan API, analyze and simulate."""
    plan: StudyPlan = load_plan(PLAN_DIR)
    metadata: PlanMetadata = load_plan_metadata(PLAN_DIR)
    result: subprocess.CompletedProcess[str] = _run_against(plan, metadata)
    assert result.returncode == 0, result.stderr
    assert "OK GET /" in result.stdout
    assert "OK GET /app.js" in result.stdout
    assert "OK GET /api/plan" in result.stdout
    assert "OK POST /api/analyze" in result.stdout
    assert "OK POST /api/simulate" in result.stdout


def test_smoke_script_rejects_wrong_plan_id() -> None:
    """The smoke script fails when /api/plan is not Plan 2005."""
    metadata: PlanMetadata = PlanMetadata(updated_at="2026-12-18", sources=("test",))
    result: subprocess.CompletedProcess[str] = _run_against(_plan("other"), metadata)
    assert result.returncode == 1
    assert "FAIL" in result.stderr
    assert "plan_id" in result.stderr


def test_smoke_script_rejects_wrong_subject_count() -> None:
    """The smoke script fails when /api/plan does not match 48 subjects."""
    metadata: PlanMetadata = PlanMetadata(updated_at="2026-12-18", sources=("test",))
    result: subprocess.CompletedProcess[str] = _run_against(_plan("2005"), metadata)
    assert result.returncode == 1
    assert "FAIL" in result.stderr
    assert "subjects" in result.stderr
