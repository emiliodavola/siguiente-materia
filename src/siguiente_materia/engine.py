"""Personalized study-plan analysis and enrollment recommendation engine.

Model conventions
-----------------
- Terms are numbered from ``1``: term 1 is the next term to plan. A
  ``graduation_term`` of ``0`` means the completion requirements are already
  satisfied before term 1.
- At the start of each term the student enrolls in at most
  ``max_courses_per_term`` pending subjects whose prerequisites are at least
  ``regular``. Enrollment capacity limits cursadas; final exams do not consume
  a course slot.
- At the end of a term, enrolled ``pending`` subjects become ``regular``.
  Subjects that are ``regular`` at the end of the term may be approved when all
  their prerequisites were already ``approved`` at the start of the term.
  ``in_progress`` subjects finish cursada in term 1 and become ``regular`` at
  the end of term 1. They do not unlock dependents before being regular.
- The prerequisite rule is the Plan 2005 rule: ``regular`` or ``approved`` is
  required to enroll, and ``approved`` is required to approve/sit a final.
- Phase 1 availability: when ``availability`` is omitted, every subject is
  offered every term. When provided, it maps relative term numbers to the
  subjects offered in that term; a missing term offers nothing.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations, product

from ortools.sat.python import cp_model

from siguiente_materia.plan import StudyPlan, Subject

OBJECTIVE_MINIMIZE_GRADUATION_TERM: str = "minimize_graduation_term"
SUPPORTED_OBJECTIVES: frozenset[str] = frozenset({OBJECTIVE_MINIMIZE_GRADUATION_TERM})


class StudentStatus(StrEnum):
    """Academic status of one student in one subject."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    REGULAR = "regular"
    APPROVED = "approved"


class AnalysisError(ValueError):
    """Report an invalid analysis request or an infeasible plan."""


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Result of one personalized study-plan analysis."""

    plan_id: str
    objective: str
    graduation_term: int
    eligible_for_enrollment: tuple[str, ...]
    optimal_enrollment_sets: tuple[tuple[str, ...], ...]
    critical_path: tuple[str, ...]
    ties_truncated: bool = False


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    """Comparison between a base analysis and a what-if enrollment change."""

    base: AnalysisResult
    scenario: AnalysisResult | None
    delta_terms: int | None
    feasible: bool
    explanation: str


@dataclass(slots=True)
class _ModelBundle:
    """Hold one CP-SAT model and the variables needed for enumeration."""

    model: cp_model.CpModel
    graduation: cp_model.IntVar
    enrollment_vars: dict[str, dict[int, cp_model.IntVar]]


def _validate_supported_durations(plan: StudyPlan) -> None:
    """Validate that the plan only uses one-term subjects.

    Args:
        plan: Validated study plan.

    Raises:
        AnalysisError: When a subject has a duration other than one term.
    """
    for subject in plan.subjects:
        if subject.duration_terms != 1:
            raise AnalysisError(
                f"Only one-term subjects are supported: {subject.id} has "
                f"duration_terms={subject.duration_terms}"
            )


def _is_positive_int(value: object) -> bool:
    """Return whether a value is a positive non-boolean integer.

    Args:
        value: Candidate request value.

    Returns:
        ``True`` when the value is an integer greater than zero.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _normalize_statuses(
    plan: StudyPlan,
    statuses: Mapping[str, StudentStatus | str] | None,
) -> dict[str, StudentStatus]:
    """Validate and normalize the student's per-subject statuses.

    Args:
        plan: Validated study plan.
        statuses: Optional mapping of subject id to status; missing are pending.

    Returns:
        Normalized status per subject.

    Raises:
        AnalysisError: When a subject is unknown, a status is invalid, or states
            violate the prerequisite rule.
    """
    subject_ids: set[str] = {subject.id for subject in plan.subjects}
    normalized: dict[str, StudentStatus] = {
        subject.id: StudentStatus.PENDING for subject in plan.subjects
    }
    if statuses is not None:
        for raw_id, raw_status in statuses.items():
            if raw_id not in subject_ids:
                raise AnalysisError(f"Unknown subject id in statuses: {raw_id}")
            try:
                status: StudentStatus = StudentStatus(raw_status)
            except (TypeError, ValueError) as exc:
                raise AnalysisError(f"Invalid status for subject {raw_id}: {raw_status!r}") from exc
            normalized[raw_id] = status
    for subject in plan.subjects:
        status = normalized[subject.id]
        prerequisites: tuple[str, ...] = plan.prerequisites.get(subject.id, ())
        if status == StudentStatus.APPROVED:
            for prerequisite in prerequisites:
                if normalized[prerequisite] != StudentStatus.APPROVED:
                    raise AnalysisError(
                        f"Inconsistent state: {subject.id} is approved but prerequisite "
                        f"{prerequisite} is not approved"
                    )
        elif status in (StudentStatus.REGULAR, StudentStatus.IN_PROGRESS):
            for prerequisite in prerequisites:
                if normalized[prerequisite] not in (
                    StudentStatus.REGULAR,
                    StudentStatus.APPROVED,
                ):
                    raise AnalysisError(
                        f"Inconsistent state: {subject.id} is {status.value} but prerequisite "
                        f"{prerequisite} is not regular or approved"
                    )
    return normalized


def _normalize_availability(
    plan: StudyPlan,
    availability: Mapping[int, Collection[str]] | None,
) -> dict[int, frozenset[str]] | None:
    """Validate the term availability mask.

    Args:
        plan: Validated study plan.
        availability: Optional mapping of relative term to offered subjects.

    Returns:
        Normalized availability mask, or ``None`` when every subject is offered.

    Raises:
        AnalysisError: When a term number or subject id is invalid.
    """
    if availability is None:
        return None
    subject_ids: set[str] = {subject.id for subject in plan.subjects}
    normalized: dict[int, frozenset[str]] = {}
    for term, raw_subjects in availability.items():
        if not _is_positive_int(term):
            raise AnalysisError(f"Invalid availability term: {term!r}")
        offered: set[str] = set()
        for raw_subject_id in raw_subjects:
            if not isinstance(raw_subject_id, str) or raw_subject_id not in subject_ids:
                raise AnalysisError(f"Unknown subject in availability mask: {raw_subject_id!r}")
            offered.add(raw_subject_id)
        normalized[term] = frozenset(offered)
    return normalized


def _normalize_subject_set(
    plan: StudyPlan,
    raw_ids: Collection[str],
    label: str,
) -> set[str]:
    """Validate a collection of subject identifiers from a request.

    Args:
        plan: Validated study plan.
        raw_ids: Subject identifiers from the request.
        label: Request field name used in error messages.

    Returns:
        Subject identifiers as a set.

    Raises:
        AnalysisError: When an identifier is unknown.
    """
    subject_ids: set[str] = {subject.id for subject in plan.subjects}
    normalized: set[str] = set()
    for raw_id in raw_ids:
        if raw_id not in subject_ids:
            raise AnalysisError(f"Unknown subject id in {label}: {raw_id}")
        normalized.add(raw_id)
    return normalized


def _eligible_for_enrollment(
    plan: StudyPlan,
    statuses: dict[str, StudentStatus],
    availability: dict[int, frozenset[str]] | None,
) -> tuple[str, ...]:
    """Return pending subjects eligible to enroll in term 1.

    Args:
        plan: Validated study plan.
        statuses: Normalized student statuses.
        availability: Normalized availability mask, or ``None`` for all subjects.

    Returns:
        Sorted subject identifiers eligible for enrollment in term 1.
    """
    offered_term_one: frozenset[str] | None = (
        None if availability is None else availability.get(1, frozenset())
    )
    eligible: list[str] = []
    for subject in plan.subjects:
        if statuses[subject.id] != StudentStatus.PENDING:
            continue
        if offered_term_one is not None and subject.id not in offered_term_one:
            continue
        prerequisites: tuple[str, ...] = plan.prerequisites.get(subject.id, ())
        if all(
            statuses[prerequisite] in (StudentStatus.REGULAR, StudentStatus.APPROVED)
            for prerequisite in prerequisites
        ):
            eligible.append(subject.id)
    return tuple(sorted(eligible))


def _requirements_met(plan: StudyPlan, statuses: dict[str, StudentStatus]) -> bool:
    """Return whether graduation requirements are already satisfied.

    Args:
        plan: Validated study plan.
        statuses: Normalized student statuses.

    Returns:
        ``True`` when all mandatory and required electives are approved.
    """
    for subject in plan.subjects:
        if subject.kind == "mandatory" and statuses[subject.id] != StudentStatus.APPROVED:
            return False
    for group in plan.elective_groups:
        approved: int = sum(
            1
            for subject in plan.subjects
            if subject.kind == "elective"
            and subject.elective_group == group.id
            and statuses[subject.id] == StudentStatus.APPROVED
        )
        if approved < group.choose:
            return False
    return True


def _elective_combinations(
    plan: StudyPlan,
    statuses: dict[str, StudentStatus],
    forced_electives: set[str],
) -> list[tuple[str, ...]]:
    """Return elective subject combinations that satisfy all groups.

    Args:
        plan: Validated study plan.
        statuses: Normalized student statuses.
        forced_electives: Elective subjects that must be included.

    Returns:
        Sorted combinations of elective subject ids.

    Raises:
        AnalysisError: When no combination can satisfy the choices and forces.
    """
    subject_by_id: dict[str, Subject] = {subject.id: subject for subject in plan.subjects}
    per_group_options: list[list[tuple[str, ...]]] = []
    for group in plan.elective_groups:
        group_ids: list[str] = sorted(
            subject.id
            for subject in plan.subjects
            if subject.kind == "elective" and subject.elective_group == group.id
        )
        approved_count: int = sum(
            1 for subject_id in group_ids if statuses[subject_id] == StudentStatus.APPROVED
        )
        needed: int = max(0, group.choose - approved_count)
        candidates: list[str] = [
            subject_id for subject_id in group_ids if statuses[subject_id] != StudentStatus.APPROVED
        ]
        forced_in_group: set[str] = {
            subject_id for subject_id in forced_electives if subject_id in group_ids
        }
        if len(forced_in_group) > needed:
            raise AnalysisError(
                f"Forced electives exceed available slots in group {group.id}: "
                f"{sorted(forced_in_group)}"
            )
        options: list[tuple[str, ...]] = []
        if needed == 0:
            options.append(())
        else:
            for combo in combinations(candidates, needed):
                if forced_in_group.issubset(set(combo)):
                    options.append(tuple(sorted(combo)))
            if not options:
                raise AnalysisError(f"No elective combination satisfies group {group.id}")
        per_group_options.append(options)
    if not per_group_options:
        return [()]
    combined: list[tuple[str, ...]] = []
    for group_combo in product(*per_group_options):
        merged: list[str] = sorted(subject_id for part in group_combo for subject_id in part)
        combined.append(tuple(merged))
    # ``subject_by_id`` keeps the function typed against the plan contract.
    if not all(subject_id in subject_by_id for combo in combined for subject_id in combo):
        raise AnalysisError("Elective group references an unknown subject")
    return combined


def _prerequisite_closure(plan: StudyPlan, subject_ids: set[str]) -> set[str]:
    """Return the subject ids plus all transitive prerequisites.

    Args:
        plan: Validated study plan.
        subject_ids: Starting subject ids.

    Returns:
        Closed set of required subject ids.
    """
    closure: set[str] = set(subject_ids)
    stack: list[str] = sorted(subject_ids)
    while stack:
        current: str = stack.pop()
        for prerequisite in plan.prerequisites.get(current, ()):
            if prerequisite not in closure:
                closure.add(prerequisite)
                stack.append(prerequisite)
    return closure


def _build_model(
    plan: StudyPlan,
    statuses: dict[str, StudentStatus],
    required_ids: set[str],
    max_courses_per_term: int,
    availability: dict[int, frozenset[str]] | None,
    forced: set[str],
    excluded: set[str],
    horizon: int,
) -> _ModelBundle:
    """Build a CP-SAT model for one required-subject and elective choice.

    Args:
        plan: Validated study plan.
        statuses: Normalized student statuses.
        required_ids: Subjects that must be approved by the graduation term.
        max_courses_per_term: Maximum new enrollments per term.
        availability: Optional normalized term availability mask.
        forced: Subject ids forced into term 1 enrollment.
        excluded: Subject ids excluded from term 1 enrollment.
        horizon: Maximum number of terms considered.

    Returns:
        CP-SAT model bundle ready to solve.
    """
    model: cp_model.CpModel = cp_model.CpModel()
    approve_vars: dict[str, cp_model.IntVar] = {}
    cursada_vars: dict[str, cp_model.IntVar] = {}
    enrollment_vars: dict[str, dict[int, cp_model.IntVar]] = {}
    regular_ready: dict[str, cp_model.IntVar | int] = {}
    pending_ids: list[str] = sorted(
        subject_id for subject_id in required_ids if statuses[subject_id] == StudentStatus.PENDING
    )
    for subject_id in sorted(required_ids):
        status: StudentStatus = statuses[subject_id]
        if status == StudentStatus.APPROVED:
            regular_ready[subject_id] = 0
            continue
        approve_var: cp_model.IntVar = model.new_int_var(1, horizon, f"approve_{subject_id}")
        approve_vars[subject_id] = approve_var
        if status == StudentStatus.PENDING:
            term_vars: dict[int, cp_model.IntVar] = {}
            for term in range(1, horizon + 1):
                enroll_var: cp_model.IntVar = model.new_int_var(0, 1, f"enroll_{subject_id}_{term}")
                term_vars[term] = enroll_var
                available: bool = availability is None or subject_id in availability.get(
                    term, frozenset()
                )
                if not available:
                    model.add(enroll_var == 0)
                if subject_id in excluded and term == 1:
                    model.add(enroll_var == 0)
                if subject_id in forced and term == 1:
                    model.add(enroll_var == 1)
            model.add(sum(term_vars.values()) == 1)
            cursada_var: cp_model.IntVar = model.new_int_var(1, horizon, f"cursada_{subject_id}")
            model.add(cursada_var == sum(term * term_vars[term] for term in range(1, horizon + 1)))
            cursada_vars[subject_id] = cursada_var
            enrollment_vars[subject_id] = term_vars
            regular_ready[subject_id] = cursada_var
            model.add(approve_var >= cursada_var)
        elif status == StudentStatus.IN_PROGRESS:
            regular_ready[subject_id] = 1
        elif status == StudentStatus.REGULAR:
            regular_ready[subject_id] = 0
        else:
            raise AnalysisError(f"Unsupported status for {subject_id}: {status.value}")
    for term in range(1, horizon + 1):
        term_variables: list[cp_model.IntVar] = [
            enrollment_vars[subject_id][term] for subject_id in pending_ids
        ]
        if term_variables:
            model.add(sum(term_variables) <= max_courses_per_term)
    for subject_id in pending_ids:
        subject_cursada: cp_model.IntVar = cursada_vars[subject_id]
        for prerequisite in plan.prerequisites.get(subject_id, ()):
            if statuses[prerequisite] in (
                StudentStatus.REGULAR,
                StudentStatus.APPROVED,
            ):
                continue
            ready: cp_model.IntVar | int = regular_ready[prerequisite]
            model.add(subject_cursada >= ready + 1)
    for subject_id in sorted(approve_vars):
        subject_approve: cp_model.IntVar = approve_vars[subject_id]
        for prerequisite in plan.prerequisites.get(subject_id, ()):
            if statuses[prerequisite] == StudentStatus.APPROVED:
                continue
            if prerequisite not in approve_vars:
                raise AnalysisError(
                    f"Missing prerequisite variable {prerequisite} for {subject_id}"
                )
            model.add(subject_approve >= approve_vars[prerequisite] + 1)
    graduation: cp_model.IntVar = model.new_int_var(1, horizon, "graduation_term")
    for subject_id in sorted(approve_vars):
        model.add(approve_vars[subject_id] <= graduation)
    return _ModelBundle(
        model=model,
        graduation=graduation,
        enrollment_vars=enrollment_vars,
    )


def _solve_minimum_term(bundle: _ModelBundle) -> int | None:
    """Solve a model and return its minimal graduation term.

    Args:
        bundle: Model bundle to optimize.

    Returns:
        Minimal graduation term, or ``None`` when the model is infeasible.

    Raises:
        AnalysisError: When the solver cannot prove optimality.
    """
    bundle.model.minimize(bundle.graduation)
    solver: cp_model.CpSolver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 60.0
    status: cp_model.CpSolverStatus = solver.solve(bundle.model)
    if status == cp_model.OPTIMAL:
        return int(solver.value(bundle.graduation))
    if status == cp_model.INFEASIBLE:
        return None
    raise AnalysisError(f"Solver could not prove an optimal schedule: {solver.status_name(status)}")


def _enumerate_term_one_patterns(
    bundle: _ModelBundle,
    target_term: int,
    max_patterns: int,
) -> tuple[list[tuple[str, ...]], bool]:
    """Enumerate distinct optimal term-1 enrollment sets.

    Args:
        bundle: Model bundle already constrained to the optimal term.
        target_term: Optimal graduation term.
        max_patterns: Maximum number of patterns to collect.

    Returns:
        Patterns and whether enumeration stopped at the cap.
    """
    bundle.model.add(bundle.graduation <= target_term)
    term_one_vars: dict[str, cp_model.IntVar] = {
        subject_id: variables[1]
        for subject_id, variables in bundle.enrollment_vars.items()
        if 1 in variables
    }
    patterns: list[tuple[str, ...]] = []
    truncated: bool = False
    while True:
        if len(patterns) >= max_patterns:
            truncated = True
            break
        solver: cp_model.CpSolver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        solver.parameters.max_time_in_seconds = 60.0
        status: cp_model.CpSolverStatus = solver.solve(bundle.model)
        if status == cp_model.INFEASIBLE:
            break
        if status != cp_model.OPTIMAL:
            raise AnalysisError(
                f"Solver failed while enumerating enrollment sets: {solver.status_name(status)}"
            )
        pattern: tuple[str, ...] = tuple(
            sorted(
                subject_id
                for subject_id, enroll_var in term_one_vars.items()
                if solver.value(enroll_var) == 1
            )
        )
        patterns.append(pattern)
        if not term_one_vars:
            break
        pattern_set: set[str] = set(pattern)
        block_terms: list[cp_model.LinearExpr] = []
        for subject_id in sorted(term_one_vars):
            subject_enroll: cp_model.IntVar = term_one_vars[subject_id]
            if subject_id in pattern_set:
                block_terms.append(subject_enroll)
            else:
                block_terms.append(1 - subject_enroll)
        bundle.model.add(sum(block_terms) <= len(block_terms) - 1)
    return patterns, truncated


def _critical_path(
    plan: StudyPlan,
    statuses: dict[str, StudentStatus],
    required_ids: set[str],
) -> tuple[str, ...]:
    """Return the longest prerequisite chain among remaining required subjects.

    Args:
        plan: Validated study plan.
        statuses: Normalized student statuses.
        required_ids: Subjects that must be approved for graduation.

    Returns:
        Subject ids of one longest prerequisite chain, or empty when complete.
    """
    remaining: set[str] = {
        subject_id for subject_id in required_ids if statuses[subject_id] != StudentStatus.APPROVED
    }
    if not remaining:
        return ()
    indegree: dict[str, int] = {subject_id: 0 for subject_id in remaining}
    children: dict[str, list[str]] = {subject_id: [] for subject_id in remaining}
    for subject_id in sorted(remaining):
        for prerequisite in plan.prerequisites.get(subject_id, ()):
            if prerequisite in remaining:
                children[prerequisite].append(subject_id)
                indegree[subject_id] += 1
    queue: list[str] = sorted(subject_id for subject_id in remaining if indegree[subject_id] == 0)
    order: list[str] = []
    while queue:
        current: str = queue.pop(0)
        order.append(current)
        for child in children[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    best: dict[str, tuple[str, ...]] = {subject_id: (subject_id,) for subject_id in remaining}
    for subject_id in order:
        candidates: list[tuple[str, ...]] = []
        for prerequisite in plan.prerequisites.get(subject_id, ()):
            if prerequisite in remaining:
                candidates.append(best[prerequisite] + (subject_id,))
        if candidates:
            candidates.sort(key=lambda path: (-len(path), path))
            best[subject_id] = candidates[0]
    all_paths: list[tuple[str, ...]] = sorted(best.values(), key=lambda path: (-len(path), path))
    return all_paths[0]


def analyze(
    plan: StudyPlan,
    statuses: Mapping[str, StudentStatus | str] | None = None,
    *,
    max_courses_per_term: int,
    objective: str = OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    availability: Mapping[int, Collection[str]] | None = None,
    forced_enrollment: Collection[str] = (),
    excluded_enrollment: Collection[str] = (),
    max_optimal_enrollment_sets: int = 50,
) -> AnalysisResult:
    """Analyze a student's situation and recommend next-term enrollments.

    Args:
        plan: Validated canonical study plan.
        statuses: Optional mapping of subject id to student status.
        max_courses_per_term: Maximum new enrollments per term.
        objective: Selectable objective id.
        availability: Optional term-to-subjects availability mask.
        forced_enrollment: Subjects forced into term 1 enrollment.
        excluded_enrollment: Subjects excluded from term 1 enrollment.
        max_optimal_enrollment_sets: Cap on returned optimal enrollment sets.

    Returns:
        Personalized analysis result.

    Raises:
        AnalysisError: When the request is invalid or no schedule is feasible.
    """
    if objective not in SUPPORTED_OBJECTIVES:
        raise AnalysisError(
            f"Unsupported objective: {objective}. Supported: {sorted(SUPPORTED_OBJECTIVES)}"
        )
    _validate_supported_durations(plan)
    if not _is_positive_int(max_courses_per_term):
        raise AnalysisError("max_courses_per_term must be a positive integer")
    if not _is_positive_int(max_optimal_enrollment_sets):
        raise AnalysisError("max_optimal_enrollment_sets must be a positive integer")
    normalized_statuses: dict[str, StudentStatus] = _normalize_statuses(plan, statuses)
    normalized_availability: dict[int, frozenset[str]] | None = _normalize_availability(
        plan, availability
    )
    forced: set[str] = _normalize_subject_set(plan, forced_enrollment, "forced_enrollment")
    excluded: set[str] = _normalize_subject_set(plan, excluded_enrollment, "excluded_enrollment")
    overlap: set[str] = forced & excluded
    if overlap:
        raise AnalysisError(f"Subjects cannot be forced and excluded together: {sorted(overlap)}")
    if len(forced) > max_courses_per_term:
        raise AnalysisError("forced_enrollment exceeds max_courses_per_term")
    for subject_id in sorted(forced):
        if normalized_statuses[subject_id] != StudentStatus.PENDING:
            raise AnalysisError(
                f"Only pending subjects can be force-enrolled: {subject_id} "
                f"is {normalized_statuses[subject_id].value}"
            )
    eligible: tuple[str, ...] = _eligible_for_enrollment(
        plan, normalized_statuses, normalized_availability
    )
    eligible_set: set[str] = set(eligible)
    for subject_id in sorted(forced):
        if subject_id not in eligible_set:
            raise AnalysisError(f"Subject {subject_id} is not eligible for enrollment in term 1")
    if _requirements_met(plan, normalized_statuses):
        return AnalysisResult(
            plan_id=plan.plan_id,
            objective=objective,
            graduation_term=0,
            eligible_for_enrollment=eligible,
            optimal_enrollment_sets=((),),
            critical_path=(),
            ties_truncated=False,
        )
    subject_by_id: dict[str, Subject] = {subject.id: subject for subject in plan.subjects}
    forced_electives: set[str] = {
        subject_id for subject_id in forced if subject_by_id[subject_id].kind == "elective"
    }
    combinations_list: list[tuple[str, ...]] = _elective_combinations(
        plan, normalized_statuses, forced_electives
    )
    mandatory_ids: set[str] = {
        subject.id for subject in plan.subjects if subject.kind == "mandatory"
    }
    best_term: int | None = None
    optimal_combos: list[tuple[tuple[str, ...], _ModelBundle]] = []
    availability_horizon: int = max(normalized_availability) if normalized_availability else 0
    for combo in combinations_list:
        required_ids: set[str] = _prerequisite_closure(plan, mandatory_ids | set(combo))
        unscheduled: int = sum(
            1
            for subject_id in required_ids
            if normalized_statuses[subject_id] != StudentStatus.APPROVED
        )
        horizon: int = max(1, unscheduled + 2, availability_horizon)
        bundle: _ModelBundle = _build_model(
            plan,
            normalized_statuses,
            required_ids,
            max_courses_per_term,
            normalized_availability,
            forced,
            excluded,
            horizon,
        )
        term: int | None = _solve_minimum_term(bundle)
        if term is None:
            continue
        if best_term is None or term < best_term:
            best_term = term
            optimal_combos = [(combo, bundle)]
        elif term == best_term:
            optimal_combos.append((combo, bundle))
    if best_term is None or not optimal_combos:
        raise AnalysisError("No feasible enrollment schedule satisfies the request")
    pattern_set: set[tuple[str, ...]] = set()
    ties_truncated: bool = False
    for _combo, bundle in optimal_combos:
        if len(pattern_set) >= max_optimal_enrollment_sets:
            ties_truncated = True
            break
        remaining_slots: int = max_optimal_enrollment_sets - len(pattern_set)
        found_patterns: list[tuple[str, ...]]
        combo_truncated: bool
        found_patterns, combo_truncated = _enumerate_term_one_patterns(
            bundle, best_term, remaining_slots
        )
        pattern_set.update(found_patterns)
        if combo_truncated:
            ties_truncated = True
            break
    if not pattern_set and best_term is not None:
        pattern_set.add(())
    best_combo: tuple[str, ...] = min(combo for combo, _bundle in optimal_combos)
    required_for_path: set[str] = _prerequisite_closure(plan, mandatory_ids | set(best_combo))
    critical_path: tuple[str, ...] = _critical_path(plan, normalized_statuses, required_for_path)
    return AnalysisResult(
        plan_id=plan.plan_id,
        objective=objective,
        graduation_term=best_term,
        eligible_for_enrollment=eligible,
        optimal_enrollment_sets=tuple(sorted(pattern_set)),
        critical_path=critical_path,
        ties_truncated=ties_truncated,
    )


def simulate_change(
    plan: StudyPlan,
    statuses: Mapping[str, StudentStatus | str] | None = None,
    *,
    max_courses_per_term: int,
    add: Collection[str] = (),
    remove: Collection[str] = (),
    objective: str = OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    availability: Mapping[int, Collection[str]] | None = None,
    max_optimal_enrollment_sets: int = 50,
) -> ScenarioComparison:
    """Compare a what-if next-term enrollment change with the base analysis.

    Args:
        plan: Validated canonical study plan.
        statuses: Optional mapping of subject id to student status.
        max_courses_per_term: Maximum new enrollments per term.
        add: Subjects to force into term 1 enrollment.
        remove: Subjects to exclude from term 1 enrollment.
        objective: Selectable objective id.
        availability: Optional term-to-subjects availability mask.
        max_optimal_enrollment_sets: Cap on base optimal enrollment sets.

    Returns:
        Comparison with the graduation term difference in terms.
    """
    base: AnalysisResult = analyze(
        plan,
        statuses,
        max_courses_per_term=max_courses_per_term,
        objective=objective,
        availability=availability,
        max_optimal_enrollment_sets=max_optimal_enrollment_sets,
    )
    try:
        scenario: AnalysisResult = analyze(
            plan,
            statuses,
            max_courses_per_term=max_courses_per_term,
            objective=objective,
            availability=availability,
            forced_enrollment=add,
            excluded_enrollment=remove,
            max_optimal_enrollment_sets=1,
        )
    except AnalysisError as exc:
        return ScenarioComparison(
            base=base,
            scenario=None,
            delta_terms=None,
            feasible=False,
            explanation=str(exc),
        )
    delta: int = scenario.graduation_term - base.graduation_term
    if delta > 0:
        explanation: str = f"Graduation is delayed by {delta} term(s)."
    elif delta < 0:
        explanation = f"Graduation is advanced by {-delta} term(s)."
    else:
        explanation = "Graduation term does not change."
    return ScenarioComparison(
        base=base,
        scenario=scenario,
        delta_terms=delta,
        feasible=True,
        explanation=explanation,
    )
