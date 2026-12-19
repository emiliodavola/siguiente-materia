"""Hand-checked validation cases for Plan 2005 student scenarios.

Every expected value in this module is a literal derived from the documented
prerequisite rules and hand counting, then confirmed against the canonical
Plan 2005 dataset through ``siguiente_materia.engine``. Near-complete states
keep the suite fast while still exercising the real 48-subject plan.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from itertools import pairwise
from pathlib import Path

from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    AnalysisResult,
    ScenarioComparison,
    StudentStatus,
    analyze,
    simulate_change,
)
from siguiente_materia.plan import StudyPlan, load_plan

PLAN_DIR: Path = Path(__file__).resolve().parents[1] / "data" / "plans" / "2005"
TWO_APPROVED_ELECTIVES: frozenset[str] = frozenset({"bioestadistica", "psicometria"})
INTERMEDIATE_APPROVED: frozenset[str] = frozenset(
    {
        "curso_de_ingreso",
        "introduccion_a_la_problematica_del_mundo_contemporaneo",
        "problemas_de_historia_del_siglo_xx",
        "algebra_1",
        "analisis_matematico_1",
        "estadistica_descriptiva",
        "ingles_1",
        "informatica_1",
        "cultura_contemporanea",
        "cuestiones_de_sociologia_economia_y_politica",
        "sistemas_de_informacion_estadistica",
        "metodologia_de_la_investigacion",
        "algebra_2",
        "analisis_matematico_2",
        "informatica_2",
        "ingles_2",
        "teoria_de_las_probabilidades",
        "analisis_matematico_3",
        "estadistica_inferencial_1",
        "informatica_3_administrativa",
        "ingles_3",
        "introduccion_a_la_economia",
        "investigacion_operativa",
    }
)


def _load_plan() -> StudyPlan:
    """Load the canonical Plan 2005 dataset.

    Returns:
        Validated Plan 2005 study plan.
    """
    return load_plan(PLAN_DIR)


def _statuses(
    *,
    approved: Collection[str] = (),
    regular: Collection[str] = (),
    in_progress: Collection[str] = (),
) -> dict[str, StudentStatus]:
    """Build an explicit student-state mapping for a scenario.

    Args:
        approved: Subject ids approved before term 1.
        regular: Subject ids with cursada completed and final pending.
        in_progress: Subject ids currently taking cursada.

    Returns:
        Mapping of subject id to ``StudentStatus``; unlisted subjects stay
        pending.
    """
    statuses: dict[str, StudentStatus] = {}
    for subject_id in approved:
        statuses[subject_id] = StudentStatus.APPROVED
    for subject_id in regular:
        statuses[subject_id] = StudentStatus.REGULAR
    for subject_id in in_progress:
        statuses[subject_id] = StudentStatus.IN_PROGRESS
    return statuses


def _near_complete_approved(plan: StudyPlan, remaining: Collection[str]) -> set[str]:
    """Build an approved set with every mandatory subject except ``remaining``.

    Args:
        plan: Validated Plan 2005 study plan.
        remaining: Mandatory subject ids deliberately left unapproved.

    Returns:
        Approved subject ids: all mandatory subjects except ``remaining`` plus
        the two already approved optatives.

    Raises:
        AssertionError: When ``remaining`` names a subject that is not
            mandatory in the plan.
    """
    mandatory: set[str] = {subject.id for subject in plan.subjects if subject.kind == "mandatory"}
    remaining_set: set[str] = set(remaining)
    unknown: set[str] = remaining_set - mandatory
    if unknown:
        raise AssertionError(f"Not mandatory subjects in scenario: {sorted(unknown)}")
    return (mandatory - remaining_set) | set(TWO_APPROVED_ELECTIVES)


def _assert_valid_critical_path(
    plan: StudyPlan,
    statuses: Mapping[str, StudentStatus],
    path: tuple[str, ...],
) -> None:
    """Assert that a critical path is a remaining prerequisite chain.

    Args:
        plan: Validated Plan 2005 study plan.
        statuses: Student-state mapping of the scenario.
        path: Critical path returned by the engine.
    """
    assert path, "critical path should not be empty for an incomplete plan"
    for subject_id in path:
        assert statuses.get(subject_id, StudentStatus.PENDING) != StudentStatus.APPROVED
    for prerequisite_id, subject_id in pairwise(path):
        assert prerequisite_id in plan.prerequisites[subject_id]


def _assert_enrollment_sets_within(result: AnalysisResult, max_courses_per_term: int) -> None:
    """Assert that every optimal term-1 set is unique, sorted and within capacity.

    Args:
        result: Engine analysis result containing enrollment sets.
        max_courses_per_term: Requested course-load cap.
    """
    eligible: set[str] = set(result.eligible_for_enrollment)
    for option in result.optimal_enrollment_sets:
        assert len(option) <= max_courses_per_term
        assert tuple(sorted(option)) == option
        assert len(set(option)) == len(option)
        assert set(option) <= eligible


def test_inicial_only_curso_de_ingreso_approved_load_four() -> None:
    """Fresh student: only Curso de ingreso approved, load 4, graduates in 11 terms.

    Hand check: 41 remaining mandatory subjects plus 2 electives = 43
    approvals; capacity 4 gives ceil(43 / 4) = 11. The longest remaining chain
    (algebra_1 to bioestadistica) needs only 7 terms, and the engine confirms
    11 is feasible.
    """
    plan: StudyPlan = _load_plan()
    statuses: dict[str, StudentStatus] = _statuses(approved=("curso_de_ingreso",))
    result: AnalysisResult = analyze(
        plan,
        statuses,
        max_courses_per_term=4,
        max_optimal_enrollment_sets=1,
    )
    assert result.plan_id == "2005"
    assert result.objective == OBJECTIVE_MINIMIZE_GRADUATION_TERM
    assert result.graduation_term == 11
    assert result.eligible_for_enrollment == (
        "algebra_1",
        "analisis_matematico_1",
        "cuestiones_de_sociologia_economia_y_politica",
        "cultura_contemporanea",
        "estadistica_descriptiva",
        "informatica_1",
        "ingles_1",
        "introduccion_a_la_problematica_del_mundo_contemporaneo",
        "metodologia_de_la_investigacion",
        "problemas_de_historia_del_siglo_xx",
        "sistemas_de_informacion_estadistica",
    )
    assert "algebra_2" not in result.eligible_for_enrollment
    assert "bioestadistica" not in result.eligible_for_enrollment
    assert len(result.optimal_enrollment_sets) == 1
    assert result.ties_truncated is True
    assert result.critical_path == (
        "algebra_1",
        "teoria_de_las_probabilidades",
        "estadistica_inferencial_1",
        "estadistica_inferencial_2",
        "metodos_estadisticos_no_parametricos",
        "introduccion_a_la_biometria",
        "bioestadistica",
    )
    _assert_valid_critical_path(plan, statuses, result.critical_path)
    _assert_enrollment_sets_within(result, 4)


def test_intermedio_partial_approved_plan_load_four() -> None:
    """Intermediate student: 23 approved mandatory subjects, load 4, term 6.

    Hand check: 19 remaining mandatory subjects plus 2 electives = 21
    approvals; capacity 4 gives ceil(21 / 4) = 6. The longest remaining chain
    (estadistica_inferencial_2 to bioestadistica) needs 4 terms, so capacity
    drives the projection.
    """
    plan: StudyPlan = _load_plan()
    statuses: dict[str, StudentStatus] = _statuses(approved=INTERMEDIATE_APPROVED)
    result: AnalysisResult = analyze(
        plan,
        statuses,
        max_courses_per_term=4,
        max_optimal_enrollment_sets=1,
    )
    assert result.graduation_term == 6
    assert result.eligible_for_enrollment == (
        "analisis_demografico",
        "estadistica_inferencial_2",
        "informatica_3_imagen",
        "informatica_estadistica_1",
        "seminario_de_aplicaciones_estadisticas_1",
        "teoria_y_tecnicas_de_muestreo",
    )
    assert "analisis_y_metodos_estadisticos" not in result.eligible_for_enrollment
    assert len(result.optimal_enrollment_sets) == 1
    assert result.ties_truncated is True
    assert result.critical_path == (
        "estadistica_inferencial_2",
        "metodos_estadisticos_no_parametricos",
        "introduccion_a_la_biometria",
        "bioestadistica",
    )
    _assert_valid_critical_path(plan, statuses, result.critical_path)
    _assert_enrollment_sets_within(result, 4)


def test_avanzado_near_completion_with_pending_and_regular() -> None:
    """Advanced student: only one pending and one regular subject remain.

    All mandatory subjects are approved except pending
    ``analisis_exploratorio_de_datos`` and regular
    ``taller_pasantia_consultoria_aplicaciones_estadisticas_2``; two electives
    are approved. Both remaining subjects can be approved in term 1, so the
    projected graduation term is 1. The regular subject is not enrollable
    because its cursada is already complete.
    """
    plan: StudyPlan = _load_plan()
    approved: set[str] = _near_complete_approved(
        plan,
        {
            "analisis_exploratorio_de_datos",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        },
    )
    statuses: dict[str, StudentStatus] = _statuses(
        approved=approved,
        regular=("taller_pasantia_consultoria_aplicaciones_estadisticas_2",),
    )
    result: AnalysisResult = analyze(plan, statuses, max_courses_per_term=2)
    assert result.graduation_term == 1
    assert result.eligible_for_enrollment == (
        "analisis_exploratorio_de_datos",
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    assert "taller_pasantia_consultoria_aplicaciones_estadisticas_2" not in (
        result.eligible_for_enrollment
    )
    assert result.optimal_enrollment_sets == (("analisis_exploratorio_de_datos",),)
    assert result.ties_truncated is False
    assert result.critical_path == ("analisis_exploratorio_de_datos",)
    _assert_valid_critical_path(plan, statuses, result.critical_path)
    _assert_enrollment_sets_within(result, 2)


def test_regular_pendiente_enrolls_dependent_but_approval_waits_a_term() -> None:
    """Regular prerequisite: dependent is eligible, yet approval needs another term.

    ``taller_pasantia_consultoria_aplicaciones_estadisticas_1`` is regular and
    its dependent ``taller_pasantia_consultoria_aplicaciones_estadisticas_2``
    is pending. The dependent can enroll in term 1 because regular satisfies
    enrollment, but it can only be approved in term 2 after the prerequisite
    was approved in an earlier term. Enrollment in term 1 may be empty or
    contain the dependent, so both sets are optimal for graduation term 2.
    """
    plan: StudyPlan = _load_plan()
    approved: set[str] = _near_complete_approved(
        plan,
        {
            "taller_pasantia_consultoria_aplicaciones_estadisticas_1",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        },
    )
    statuses: dict[str, StudentStatus] = _statuses(
        approved=approved,
        regular=("taller_pasantia_consultoria_aplicaciones_estadisticas_1",),
    )
    result: AnalysisResult = analyze(plan, statuses, max_courses_per_term=2)
    assert result.graduation_term == 2
    assert result.eligible_for_enrollment == (
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    assert "taller_pasantia_consultoria_aplicaciones_estadisticas_2" in (
        result.eligible_for_enrollment
    )
    assert result.optimal_enrollment_sets == (
        (),
        ("taller_pasantia_consultoria_aplicaciones_estadisticas_2",),
    )
    assert result.ties_truncated is False
    assert result.critical_path == (
        "taller_pasantia_consultoria_aplicaciones_estadisticas_1",
        "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
    )
    _assert_valid_critical_path(plan, statuses, result.critical_path)
    _assert_enrollment_sets_within(result, 2)


def test_limite_bajo_cap_changes_graduation_term_monotonically() -> None:
    """Low load cap: three independent pending subjects take 3, 2 and 1 terms.

    All mandatory subjects are approved except pending
    ``analisis_exploratorio_de_datos``, ``ingles_3`` and
    ``taller_pasantia_consultoria_aplicaciones_estadisticas_2``; two electives
    are approved. Each subject has approved prerequisites, so each consumes one
    course slot and can be approved in the term it is taken. Capacity 1 needs
    3 terms, capacity 2 needs ceil(3 / 2) = 2 terms, and capacity 3 completes
    in term 1. The scenario removing ``analisis_exploratorio_de_datos`` under
    capacity 3 delays graduation from term 1 to term 2 (delta +1).
    """
    plan: StudyPlan = _load_plan()
    approved: set[str] = _near_complete_approved(
        plan,
        {
            "analisis_exploratorio_de_datos",
            "ingles_3",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        },
    )
    statuses: dict[str, StudentStatus] = _statuses(approved=approved)
    expected_eligible: tuple[str, ...] = (
        "analisis_exploratorio_de_datos",
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "ingles_3",
        "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    cap_one: AnalysisResult = analyze(plan, statuses, max_courses_per_term=1)
    cap_two: AnalysisResult = analyze(plan, statuses, max_courses_per_term=2)
    cap_three: AnalysisResult = analyze(plan, statuses, max_courses_per_term=3)
    assert cap_one.graduation_term == 3
    assert cap_two.graduation_term == 2
    assert cap_three.graduation_term == 1
    assert cap_one.graduation_term > cap_two.graduation_term > cap_three.graduation_term
    assert cap_one.eligible_for_enrollment == expected_eligible
    assert cap_two.eligible_for_enrollment == expected_eligible
    assert cap_three.eligible_for_enrollment == expected_eligible
    assert cap_one.optimal_enrollment_sets == (
        ("analisis_exploratorio_de_datos",),
        ("ingles_3",),
        ("taller_pasantia_consultoria_aplicaciones_estadisticas_2",),
    )
    assert cap_two.optimal_enrollment_sets == (
        ("analisis_exploratorio_de_datos",),
        ("analisis_exploratorio_de_datos", "ingles_3"),
        (
            "analisis_exploratorio_de_datos",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        ),
        ("ingles_3",),
        ("ingles_3", "taller_pasantia_consultoria_aplicaciones_estadisticas_2"),
        ("taller_pasantia_consultoria_aplicaciones_estadisticas_2",),
    )
    assert cap_three.optimal_enrollment_sets == (
        (
            "analisis_exploratorio_de_datos",
            "ingles_3",
            "taller_pasantia_consultoria_aplicaciones_estadisticas_2",
        ),
    )
    assert cap_one.ties_truncated is False
    assert cap_two.ties_truncated is False
    assert cap_three.ties_truncated is False
    assert cap_one.critical_path == ("analisis_exploratorio_de_datos",)
    _assert_enrollment_sets_within(cap_one, 1)
    _assert_enrollment_sets_within(cap_two, 2)
    _assert_enrollment_sets_within(cap_three, 3)
    comparison: ScenarioComparison = simulate_change(
        plan,
        statuses,
        max_courses_per_term=3,
        remove=("analisis_exploratorio_de_datos",),
        max_optimal_enrollment_sets=5,
    )
    assert comparison.feasible is True
    assert comparison.base.graduation_term == 1
    assert comparison.scenario is not None
    assert comparison.scenario.graduation_term == 2
    assert comparison.delta_terms == 1
    assert comparison.explanation == "Graduation is delayed by 1 term(s)."


def test_optativas_choose_two_of_six_and_approved_ones_count() -> None:
    """Optatives: choose two of six; approved optatives reduce remaining choices.

    With all mandatory subjects approved and no optatives approved, choosing
    two of six gives C(6, 2) = 15 optimal pairs and graduation term 1. With
    ``bioestadistica`` already approved, only one of the remaining five is
    needed, giving five singleton optimal sets. With two approved, the
    requirement is already satisfied (graduation term 0).
    """
    plan: StudyPlan = _load_plan()
    mandatory: set[str] = {subject.id for subject in plan.subjects if subject.kind == "mandatory"}
    all_six: tuple[str, ...] = (
        "bioestadistica",
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "psicometria",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    zero_statuses: dict[str, StudentStatus] = _statuses(approved=mandatory)
    zero_approved: AnalysisResult = analyze(plan, zero_statuses, max_courses_per_term=2)
    assert zero_approved.graduation_term == 1
    assert zero_approved.eligible_for_enrollment == all_six
    assert len(zero_approved.optimal_enrollment_sets) == 15
    assert all(len(option) == 2 for option in zero_approved.optimal_enrollment_sets)
    assert ("bioestadistica", "econometria") in zero_approved.optimal_enrollment_sets
    assert (
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    ) in zero_approved.optimal_enrollment_sets
    assert zero_approved.ties_truncated is False
    assert zero_approved.critical_path == ("bioestadistica",)
    _assert_valid_critical_path(plan, zero_statuses, zero_approved.critical_path)
    _assert_enrollment_sets_within(zero_approved, 2)

    one_statuses: dict[str, StudentStatus] = _statuses(
        approved=mandatory | {"bioestadistica"},
    )
    one_approved: AnalysisResult = analyze(plan, one_statuses, max_courses_per_term=2)
    assert one_approved.graduation_term == 1
    assert one_approved.eligible_for_enrollment == (
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "psicometria",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    assert one_approved.optimal_enrollment_sets == (
        ("econometria",),
        ("estadistica_actuarial_y_de_seguros",),
        ("psicometria",),
        ("tecnicas_de_investigacion_en_ciencias_sociales",),
        ("tecnicas_de_muestreo_aplicado",),
    )
    assert one_approved.ties_truncated is False
    assert one_approved.critical_path == ("econometria",)
    _assert_valid_critical_path(plan, one_statuses, one_approved.critical_path)
    _assert_enrollment_sets_within(one_approved, 2)

    two_statuses: dict[str, StudentStatus] = _statuses(
        approved=mandatory | set(TWO_APPROVED_ELECTIVES),
    )
    two_approved: AnalysisResult = analyze(plan, two_statuses, max_courses_per_term=2)
    assert two_approved.graduation_term == 0
    assert two_approved.eligible_for_enrollment == (
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    assert two_approved.optimal_enrollment_sets == ((),)
    assert two_approved.ties_truncated is False
    assert two_approved.critical_path == ()


def test_in_progress_does_not_unlock_dependent_in_term_one() -> None:
    """In-progress subject: dependent cannot enroll until the following term.

    ``teoria_de_la_decision_estadistica`` is in progress and
    ``analisis_exploratorio_de_datos`` is pending with all other prerequisites
    approved. The in-progress subject completes cursada in term 1 and becomes
    regular at the end of that term, so its dependent is not eligible in term
    1 and can only enroll and be approved in term 2. Projected graduation
    term is 2 and term-1 enrollment is empty.
    """
    plan: StudyPlan = _load_plan()
    approved: set[str] = _near_complete_approved(
        plan,
        {
            "teoria_de_la_decision_estadistica",
            "analisis_exploratorio_de_datos",
        },
    )
    statuses: dict[str, StudentStatus] = _statuses(
        approved=approved,
        in_progress=("teoria_de_la_decision_estadistica",),
    )
    result: AnalysisResult = analyze(plan, statuses, max_courses_per_term=2)
    assert result.graduation_term == 2
    assert result.eligible_for_enrollment == (
        "econometria",
        "estadistica_actuarial_y_de_seguros",
        "tecnicas_de_investigacion_en_ciencias_sociales",
        "tecnicas_de_muestreo_aplicado",
    )
    assert "analisis_exploratorio_de_datos" not in result.eligible_for_enrollment
    assert "teoria_de_la_decision_estadistica" not in result.eligible_for_enrollment
    assert result.optimal_enrollment_sets == ((),)
    assert result.ties_truncated is False
    assert result.critical_path == (
        "teoria_de_la_decision_estadistica",
        "analisis_exploratorio_de_datos",
    )
    _assert_valid_critical_path(plan, statuses, result.critical_path)
    _assert_enrollment_sets_within(result, 2)
