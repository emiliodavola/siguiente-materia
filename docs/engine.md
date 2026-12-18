# Personalized analysis engine (#5)

Implements `siguiente_materia.engine`: personalized eligibility, critical path,
graduation projection, optimal next-term enrollment sets and what-if scenarios
for a validated `StudyPlan`.

## Public API

```python
from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    StudentStatus,
    AnalysisError,
    AnalysisResult,
    ScenarioComparison,
    analyze,
    simulate_change,
)
```

**`analyze(plan, statuses=None, *, max_courses_per_term, objective=..., availability=None, forced_enrollment=(), excluded_enrollment=(), max_optimal_enrollment_sets=50) -> AnalysisResult`**

- `statuses`: mapping of subject id to `pending | in_progress | regular | approved` (missing subjects default to `pending`).
- `max_courses_per_term`: positive integer; limits new cursadas per term.
- `objective`: selectable; currently supported: `minimize_graduation_term`.
- `availability`: optional mapping of relative term number → offered subject ids. When omitted, every subject is offered every term (Phase 1 assumption). If provided, a missing term offers no subjects.
- `forced_enrollment` / `excluded_enrollment`: term-1 enrollment constraints used for what-if scenarios.
- `max_optimal_enrollment_sets`: cap on returned optimal term-1 sets (default 50).

**`AnalysisResult`**

| Field | Meaning |
|---|---|
| `plan_id` | Plan id from the canonical dataset. |
| `objective` | Selected objective id. |
| `graduation_term` | Minimal term index; `0` means requirements are already met before term 1. |
| `eligible_for_enrollment` | Pending, available subjects whose prerequisites are `regular` or `approved` in term 1. |
| `optimal_enrollment_sets` | Lexicographically sorted tuples of subjects to enroll in term 1 that can still achieve `graduation_term`. |
| `critical_path` | One longest prerequisite chain among remaining required subjects of the lexicographically first optimal elective choice. |
| `ties_truncated` | `True` when the number of optimal sets exceeded `max_optimal_enrollment_sets`. |

**`simulate_change(plan, statuses=None, *, max_courses_per_term, add=(), remove=(), ...) -> ScenarioComparison`**

Compares the base analysis with a scenario that forces subjects in `add` into
term 1 enrollment and excludes subjects in `remove` from term 1 enrollment.
`ScenarioComparison` exposes `base`, `scenario`, `delta_terms` (scenario minus
base, in terms), `feasible`, and a readable `explanation`. Invalid or
infeasible scenarios set `feasible=False`, `scenario=None`, `delta_terms=None`.

`AnalysisError` is raised for invalid requests, inconsistent student states,
unsupported objectives/durations, or an infeasible base analysis.

## Term model and assumptions

- Terms are relative and one-based: term 1 is the next term to plan; term 0 is
  “before term 1”. `max_courses_per_term` limits **new cursadas**; final exams
  and approvals do not consume a course slot.
- All subjects in Plan 2005 have `duration_terms == 1`; the engine rejects
  other durations until multi-term courses are designed.
- **Start of term:** `pending` subjects whose prerequisites are `regular` or
  `approved` can be enrolled (also subject to the availability mask and cap).
- **End of term:** enrolled `pending` subjects become `regular`; initial
  `in_progress` subjects finish cursada in term 1 and become `regular` at the
  end of term 1. A `regular` subject is approved when all its prerequisites
  were already `approved` at the **start** of that term. This means a student
  can enroll a dependent while a prerequisite is only `regular`, but cannot
  approve the dependent until the prerequisite was approved in an earlier term.
- `regular` and `approved` prerequisites allow enrollment; `approved` is
  required for approval/final. Prerequisites are AND.
- Student states must be coherent: an `approved` subject requires all its
  prerequisites `approved`; a `regular` or `in_progress` subject requires them
  `regular` or `approved`.
- **Electives:** each group requires `choose` approved electives. Already
  approved electives count; remaining choices are enumerated as combinations.
  Plan 2005 has six optatives and chooses two.
- **Critical path:** longest remaining prerequisite chain among mandatory
  subjects plus the lexicographically first optimal elective choice; approved
  subjects are excluded. It is a readable bottleneck, not a second optimizer.
- **Objective:** only `minimize_graduation_term` is implemented in this slice.
  Additional objectives can be registered by id without changing the dataset.
- **Solver:** exact CP-SAT model via `ortools` (runtime dependency). The model
  is built per elective combination; infeasible combinations are skipped;
  optimal term-1 enrollment sets are enumerated up to the configured cap.
  This is a server-side solver; the client-side vs API decision for the UI is
  tracked in #6.

## Example scenarios covered by tests

Tests in `tests/test_engine.py` cover: prerequisite chain projection and critical
path; approved state advancing the chain; `regular` allowing enrollment but not
same-term approval; load caps 1/2/3 and tie sets; six optatives choosing two;
optative prerequisites; `in_progress` not unlocking dependents initially;
already-completed state; scenario removal delaying graduation; infeasible
forced enrollment; availability mask; real Plan 2005 analysis; invalid request
and inconsistent-state rejection.
