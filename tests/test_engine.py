"""Tests for the personalized study-plan analysis engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    AnalysisError,
    AnalysisResult,
    ScenarioComparison,
    StudentStatus,
    analyze,
    simulate_change,
)
from siguiente_materia.plan import ElectiveGroup, StudyPlan, Subject, load_plan

PLAN_DIR: Path = Path(__file__).resolve().parents[1] / "data" / "plans" / "2005"


def _plan(
    specs: tuple[tuple[str, str | None], ...],
    prereqs: dict[str, tuple[str, ...]] | None = None,
    groups: tuple[ElectiveGroup, ...] = (),
) -> StudyPlan:
    """Build a small in-memory study plan for engine tests.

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


def test_chain_projection_and_critical_path() -> None:
    """A chain schedules one subject per term and reports its critical path."""
    plan: StudyPlan = _plan(
        (("a", None), ("b", None), ("c", None)),
        {"b": ("a",), "c": ("b",)},
    )
    result: AnalysisResult = analyze(plan, {}, max_courses_per_term=2)
    assert result.plan_id == "test"
    assert result.objective == OBJECTIVE_MINIMIZE_GRADUATION_TERM
    assert result.graduation_term == 3
    assert result.eligible_for_enrollment == ("a",)
    assert result.optimal_enrollment_sets == (("a",),)
    assert result.critical_path == ("a", "b", "c")
    assert result.ties_truncated is False


def test_approved_prerequisite_advances_the_chain() -> None:
    """Approved subjects are excluded from the remaining chain."""
    plan: StudyPlan = _plan(
        (("a", None), ("b", None), ("c", None)),
        {"b": ("a",), "c": ("b",)},
    )
    result: AnalysisResult = analyze(plan, {"a": "approved"}, max_courses_per_term=2)
    assert result.graduation_term == 2
    assert result.eligible_for_enrollment == ("b",)
    assert result.critical_path == ("b", "c")


def test_regular_prerequisite_allows_enrollment_but_not_same_term_approval() -> None:
    """A regular prerequisite lets dependents enroll, but approval waits a term."""
    plan: StudyPlan = _plan((("a", None), ("b", None)), {"b": ("a",)})
    result: AnalysisResult = analyze(
        plan,
        {"a": StudentStatus.REGULAR},
        max_courses_per_term=1,
    )
    assert result.graduation_term == 2
    assert result.eligible_for_enrollment == ("b",)
    assert result.optimal_enrollment_sets == ((), ("b",))
    assert result.critical_path == ("a", "b")


def test_load_caps_reduce_graduation_term_and_keep_ties() -> None:
    """More capacity never increases graduation term and ties are preserved."""
    plan: StudyPlan = _plan((("a", None), ("b", None), ("c", None)))
    cap_one: AnalysisResult = analyze(plan, {}, max_courses_per_term=1)
    cap_two: AnalysisResult = analyze(plan, {}, max_courses_per_term=2)
    cap_three: AnalysisResult = analyze(plan, {}, max_courses_per_term=3)
    assert cap_one.graduation_term == 3
    assert cap_two.graduation_term == 2
    assert cap_three.graduation_term == 1
    assert len(cap_two.optimal_enrollment_sets) == 6
    assert all(len(option) in (1, 2) for option in cap_two.optimal_enrollment_sets)
    assert cap_three.optimal_enrollment_sets == (("a", "b", "c"),)


def test_elective_group_choose_two_returns_all_optimal_pairs() -> None:
    """Choosing two of six free electives returns all optimal pairs."""
    specs: tuple[tuple[str, str | None], ...] = tuple(
        (f"e{index}", "optativas") for index in range(1, 7)
    )
    plan: StudyPlan = _plan(specs, groups=(ElectiveGroup(id="optativas", choose=2),))
    result: AnalysisResult = analyze(plan, {}, max_courses_per_term=2)
    assert result.graduation_term == 1
    assert len(result.optimal_enrollment_sets) == 15
    assert all(len(option) == 2 for option in result.optimal_enrollment_sets)
    assert result.ties_truncated is False


def test_elective_with_prerequisite_is_scheduled_after_mandatory() -> None:
    """An eligible elective pair avoids an elective whose prerequisite is pending."""
    plan: StudyPlan = _plan(
        (
            ("m", None),
            ("e1", "optativas"),
            ("e2", "optativas"),
            ("e3", "optativas"),
        ),
        {"e1": ("m",)},
        groups=(ElectiveGroup(id="optativas", choose=2),),
    )
    result: AnalysisResult = analyze(plan, {}, max_courses_per_term=3)
    assert result.graduation_term == 1
    assert ("e2", "e3", "m") in result.optimal_enrollment_sets


def test_in_progress_subject_does_not_unlock_dependents_initially() -> None:
    """An in-progress subject does not satisfy prerequisites until regular."""
    plan: StudyPlan = _plan((("a", None), ("b", None)), {"b": ("a",)})
    result: AnalysisResult = analyze(
        plan,
        {"a": StudentStatus.IN_PROGRESS},
        max_courses_per_term=1,
    )
    assert result.graduation_term == 2
    assert result.eligible_for_enrollment == ()
    assert result.optimal_enrollment_sets == ((),)
    assert result.critical_path == ("a", "b")


def test_already_completed_plan_has_zero_graduation_term() -> None:
    """A completed plan reports no additional terms."""
    plan: StudyPlan = _plan((("a", None),))
    result: AnalysisResult = analyze(plan, {"a": "approved"}, max_courses_per_term=1)
    assert result.graduation_term == 0
    assert result.eligible_for_enrollment == ()
    assert result.optimal_enrollment_sets == ((),)
    assert result.critical_path == ()


def test_scenario_removing_first_term_subject_delays_chain() -> None:
    """Removing the first term subject reports a positive term delta."""
    plan: StudyPlan = _plan(
        (("a", None), ("b", None), ("c", None)),
        {"b": ("a",), "c": ("b",)},
    )
    comparison: ScenarioComparison = simulate_change(
        plan,
        {},
        max_courses_per_term=2,
        remove=("a",),
    )
    assert comparison.feasible is True
    assert comparison.base.graduation_term == 3
    assert comparison.scenario is not None
    assert comparison.scenario.graduation_term == 4
    assert comparison.delta_terms == 1
    assert "term" in comparison.explanation.lower()


def test_scenario_adding_ineligible_subject_is_infeasible() -> None:
    """Forcing an ineligible subject is reported as infeasible."""
    plan: StudyPlan = _plan(
        (("a", None), ("b", None), ("c", None)),
        {"b": ("a",), "c": ("b",)},
    )
    comparison: ScenarioComparison = simulate_change(
        plan,
        {},
        max_courses_per_term=2,
        add=("c",),
    )
    assert comparison.feasible is False
    assert comparison.scenario is None
    assert comparison.delta_terms is None
    assert comparison.explanation


def test_availability_mask_limits_next_term_enrollment() -> None:
    """The availability mask filters eligible enrollment and scheduling."""
    plan: StudyPlan = _plan((("a", None), ("b", None)))
    result: AnalysisResult = analyze(
        plan,
        {},
        max_courses_per_term=1,
        availability={1: frozenset({"b"}), 2: frozenset({"a"})},
    )
    assert result.eligible_for_enrollment == ("b",)
    assert result.graduation_term == 2
    assert result.optimal_enrollment_sets == (("b",),)


def test_real_plan_2005_analyzes_from_initial_state() -> None:
    """The committed Plan 2005 loads and produces a personalized analysis."""
    plan: StudyPlan = load_plan(PLAN_DIR)
    result: AnalysisResult = analyze(
        plan,
        {"curso_de_ingreso": "approved"},
        max_courses_per_term=4,
    )
    assert result.plan_id == "2005"
    assert result.graduation_term > 0
    assert "algebra_1" in result.eligible_for_enrollment
    assert "metodologia_de_la_investigacion" in result.eligible_for_enrollment
    assert result.critical_path


def test_invalid_requests_are_rejected() -> None:
    """Invalid inputs and inconsistent states raise AnalysisError."""
    plan: StudyPlan = _plan((("a", None), ("b", None)), {"b": ("a",)})
    with pytest.raises(AnalysisError):
        analyze(plan, {}, max_courses_per_term=0)
    with pytest.raises(AnalysisError):
        analyze(plan, {"unknown": "approved"}, max_courses_per_term=1)
    with pytest.raises(AnalysisError):
        analyze(plan, {"a": "otro_estado"}, max_courses_per_term=1)
    with pytest.raises(AnalysisError):
        analyze(plan, {}, max_courses_per_term=1, objective="unknown")
    with pytest.raises(AnalysisError):
        analyze(plan, {"b": "approved"}, max_courses_per_term=1)
