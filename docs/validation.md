# Validation with real cases and pilot (#8)

This document covers the repository-side validation work for issue #8: a
hand-checked battery of Plan 2005 student cases, automated engine and HTTP
end-to-end tests, known limitations, and the manual kits for faculty review and
the student pilot.

**Status:** the automated validation suite is implemented and passes locally.
**Faculty/coordination review and the student pilot are PENDING human
activities.** No reviewer, student session, feedback, sign-off or sharing
approval is recorded or fabricated here. Do not spread the application link
until the approval gate at the end of this document is satisfied.

## Quick path

1. Run the automated evidence in [Automated evidence](#automated-evidence).
2. Review the [hand-checked case table](#hand-checked-case-battery) against the
   documented rules and assumptions.
3. Complete the [manual review checklist](#manual-and-facultycoordination-review-checklist)
   with a faculty/coordination reviewer.
4. Run the [student pilot kit](#student-pilot-kit) with a small group, then
   translate feedback into issues or concrete adjustments.
5. Record explicit approval before sharing the link. Until then this work is
   local-only and issue #8 stays open (`Refs #8` in the PR).

## Hand-checked case battery

The named cases live in `tests/test_validation_cases.py`. Each test carries
literal expected values derived from the prerequisite rules and hand counting,
then confirms them against the canonical Plan 2005
(`data/plans/2005/`, 42 mandatory subjects, 6 optatives, 74 prerequisite edges).
Omitted statuses default to `pending`. In the near-complete fixtures below, the
two already approved optatives are `bioestadistica` and `psicometria`.

| Scenario | Input state and limit | Expected outcome | Hand rationale | Covering test |
|---|---|---|---|---|
| **Initial** | Only `curso_de_ingreso` approved; load 4 | Graduation term 11; eligible are the 11 direct dependents of `curso_de_ingreso`; `algebra_2` and `bioestadistica` excluded; critical path is the 7-subject chain `algebra_1` → `teoria_de_las_probabilidades` → `estadistica_inferencial_1` → `estadistica_inferencial_2` → `metodos_estadisticos_no_parametricos` → `introduccion_a_la_biometria` → `bioestadistica` | 41 pending mandatory subjects plus 2 electives need 43 approvals; capacity 4 gives `ceil(43 / 4) = 11`. The longest remaining chain needs 7 terms, so capacity drives the result. | `test_inicial_only_curso_de_ingreso_approved_load_four` |
| **Intermediate** | 23 approved mandatory subjects (first two years, see fixture); no electives approved; load 4 | Graduation term 6; eligible are the 6 frontier subjects (`analisis_demografico`, `estadistica_inferencial_2`, `informatica_3_imagen`, `informatica_estadistica_1`, `seminario_de_aplicaciones_estadisticas_1`, `teoria_y_tecnicas_de_muestreo`); `analisis_y_metodos_estadisticos` excluded; critical path is `estadistica_inferencial_2` → `metodos_estadisticos_no_parametricos` → `introduccion_a_la_biometria` → `bioestadistica`; ties truncated at the test cap | 19 remaining mandatory subjects plus 2 electives need 21 approvals; capacity 4 gives `ceil(21 / 4) = 6`. The longest remaining chain needs 4 terms, so capacity again drives the result. | `test_intermedio_partial_approved_plan_load_four` |
| **Advanced** | All mandatory approved except pending `analisis_exploratorio_de_datos` and regular `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives approved; load 2 | Graduation term 1; eligible includes `analisis_exploratorio_de_datos` and excludes the regular subject; optimal term-1 set is `("analisis_exploratorio_de_datos",)`; critical path is `("analisis_exploratorio_de_datos",)` | The regular subject has cursada complete and all prerequisites approved, so its final can be approved in term 1 without consuming a course slot. The pending subject has approved prerequisites and can be enrolled and approved in term 1, so it must be in the term-1 set to finish in one term. | `test_avanzado_near_completion_with_pending_and_regular` |
| **Regular pending** | All mandatory approved except regular `taller_pasantia_consultoria_aplicaciones_estadisticas_1` and pending `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives approved; load 2 | Graduation term 2; `taller_pasantia_consultoria_aplicaciones_estadisticas_2` is eligible in term 1; optimal term-1 sets are `()` and `("taller_pasantia_consultoria_aplicaciones_estadisticas_2",)`; critical path is the 2-subject chain `taller_pasantia_consultoria_aplicaciones_estadisticas_1` → `taller_pasantia_consultoria_aplicaciones_estadisticas_2` | `regular` satisfies enrollment, so the dependent can be taken in term 1. Approval requires the prerequisite to be `approved` in an earlier term: `taller...1` approves at the end of term 1, so `taller...2` cannot approve until term 2. Taking the dependent in term 1 or waiting until term 2 both graduate in term 2. | `test_regular_pendiente_enrolls_dependent_but_approval_waits_a_term` |
| **Low limit** | All mandatory approved except pending `analisis_exploratorio_de_datos`, `ingles_3` and `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives approved; loads 1, 2 and 3; scenario removes `analisis_exploratorio_de_datos` with load 3 | Graduation terms 3, 2 and 1 respectively; eligible list is unchanged across caps; optimal sets are 3 singleton sets at load 1, 6 sets of size 1 or 2 at load 2, and the single triple at load 3; scenario gives base 1 → scenario 2, delta +1 | The three remaining subjects are independent and each has approved prerequisites, so each needs one course slot and can be approved in the same term. Load 1 needs 3 terms; load 2 needs `ceil(3 / 2) = 2` terms; load 3 needs 1 term. With load 3 the triple is mandatory in term 1, so excluding one subject delays it to term 2. | `test_limite_bajo_cap_changes_graduation_term_monotonically` |
| **Optatives** | All mandatory approved; 0, 1 (`bioestadistica`) or 2 (`bioestadistica`, `psicometria`) optatives approved; load 2 | 0 approved: graduation term 1, 15 optimal pairs, critical path `("bioestadistica",)`; 1 approved: term 1, 5 optimal singletons of the remaining optatives, critical path `("econometria",)`; 2 approved: term 0, empty optimal set and empty critical path | Choosing 2 of 6 gives `C(6, 2) = 15` pairs. Each approved optative counts toward the required 2, so one approved leaves 1 of the remaining 5 to choose (5 singleton optimal sets), and two approved satisfy the requirement before term 1. All optative prerequisites are mandatory subjects already approved. | `test_optativas_choose_two_of_six_and_approved_ones_count` |
| **In progress** | All mandatory approved except `teoria_de_la_decision_estadistica` in progress and `analisis_exploratorio_de_datos` pending; two optatives approved; load 2 | Graduation term 2; the pending dependent is not eligible in term 1; optimal term-1 set is empty `()`; critical path is the 2-subject chain `teoria_de_la_decision_estadistica` → `analisis_exploratorio_de_datos` | The in-progress subject completes cursada in term 1 and becomes regular at the end of term 1; `in_progress` does not satisfy the enrollment prerequisite, so the dependent can only enroll in term 2 and approves in term 2. | `test_in_progress_does_not_unlock_dependent_in_term_one` |

**Current eligibility behavior observed in the fixtures:** in near-complete
states, the four unapproved optatives remain in `eligible_for_enrollment` when
their prerequisites are satisfied, even after two optatives are already
approved. They are enrollable but not required; optimal enrollment sets only
schedule required subjects. This is deterministic and covered by the tests; the
pilot should check whether the UI wording makes that distinction clear.

### State fixtures

- **`inicial`**: `curso_de_ingreso` approved; every other subject pending.
- **`intermedio`**: approved mandatory subjects: `curso_de_ingreso`,
  `introduccion_a_la_problematica_del_mundo_contemporaneo`,
  `problemas_de_historia_del_siglo_xx`, `algebra_1`, `analisis_matematico_1`,
  `estadistica_descriptiva`, `ingles_1`, `informatica_1`,
  `cultura_contemporanea`,
  `cuestiones_de_sociologia_economia_y_politica`,
  `sistemas_de_informacion_estadistica`, `metodologia_de_la_investigacion`,
  `algebra_2`, `analisis_matematico_2`, `informatica_2`, `ingles_2`,
  `teoria_de_las_probabilidades`, `analisis_matematico_3`,
  `estadistica_inferencial_1`, `informatica_3_administrativa`, `ingles_3`,
  `introduccion_a_la_economia`, `investigacion_operativa`; no optatives
  approved.
- **`avanzado`**: all mandatory approved except pending
  `analisis_exploratorio_de_datos` and regular
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives
  approved.
- **`regular_pendiente`**: all mandatory approved except regular
  `taller_pasantia_consultoria_aplicaciones_estadisticas_1` and pending
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives
  approved.
- **`limite_bajo`**: all mandatory approved except pending
  `analisis_exploratorio_de_datos`, `ingles_3` and
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2`; two optatives
  approved.
- **`optativas`**: all mandatory approved; 0, 1 or 2 optatives approved as
  described in the table.
- **`in_progress`**: all mandatory approved except in-progress
  `teoria_de_la_decision_estadistica` and pending
  `analisis_exploratorio_de_datos`; two optatives approved.

## Automated evidence

Run these from the repository root with the locked environment:

| Command | What it covers |
|---|---|
| `uv run pytest -q tests/test_validation_cases.py tests/test_validation_e2e.py --durations=15` | New validation battery: 7 hand-checked Plan 2005 engine tests and the real UI/API HTTP end-to-end flow. |
| `uv run pytest -q` | Full existing suite plus the new validation tests. |
| `uv run pytest -q tests/test_validation_cases.py --durations=15` | Focused runtime check for the hand-checked battery. |
| `uv run python scripts/validate_plan.py` | Canonical Plan 2005 validation: unique IDs, known prerequisites, acyclic graph, reachable subjects, valid elective group. |
| `uv run ruff check .` | Lint rules for the repository. |
| `uv run ruff format --check .` | Formatting check. |
| `uv run python scripts/check_conventions.py` | AGENTS.md rules 9–10: docstrings and explicit type annotations. |
| `uv run mypy scripts src tests` | Static type checking. |
| `node --check web/app.js` | Browser script syntax check only; it does not exercise browser behavior. |

**End-to-end HTTP test (`tests/test_validation_e2e.py`):** starts the real
server with `create_server` and the real Plan 2005, serves `web/`, and checks
`GET /` (200, static HTML assets), `GET /app.js` (200), `GET /api/plan` (200,
`plan_id` 2005, 48 subjects, 74 prerequisite edges, `updated_at`), a fast
near-complete `POST /api/analyze` (200, term, eligible list, optimal sets,
critical path), and `POST /api/simulate` (200, base term 1, scenario term 2,
delta +1, feasible). It uses no browser automation and no external network.

**Latest local observation (2026-12-19):** the targeted new validation tests
passed (`8 passed in 12.66s`; slowest new test 10.33s for the initial case,
1.21s for the intermediate case, 0.55s for the HTTP e2e test), and the full
suite passed (`45 passed in 29.66s`). Re-run the commands and record fresh
evidence before sharing; timings vary slightly by machine.

## Known limitations

- **No offering sync (Phase 1).** Every subject is assumed to be offered every
  term. The availability mask exists in the engine but is not connected to the
  university's real offering, so projections may differ when subjects are not
  offered in a term.
- **One-term subjects only.** Every Plan 2005 subject has
  `duration_terms = 1`; the engine rejects other durations. Annual or
  multi-term subjects are not modeled, and re-taking a subject is not modeled.
- **Explicit planning assumptions and maintained data.** The prerequisite rule
  (`regular`/`approved` to enroll, `approved` to approve or sit a final), AND
  prerequisites, relative terms, finals not consuming course slots, no credit
  rules, and the six optatives with `choose: 2` and their prerequisite sets are
  assumptions/maintained data pending faculty validation. Equivalences are not
  modeled beyond treating them as `approved`; special OR rules are not
  represented. The plan has no credit rules in this version.
- **Exact server-side solver and runtime.** The engine uses exact CP-SAT with a
  60-second limit per solve. The real initial plan can take roughly 10–20
  seconds on the cases measured here; near-complete states are fast. Optimal
  term-1 sets are capped by `max_optimal_enrollment_sets` and `ties_truncated`
  signals when more ties exist. A solver that cannot prove optimality raises
  `AnalysisError`.
- **Eligibility list scope.** As noted in the case table, every pending
  available subject with satisfied prerequisites is listed as eligible, even
  when the two-optative requirement is already met; such extra optatives are
  not scheduled as required subjects in optimal sets.
- **Manual browser behavior is not automated.** Automated tests cover the HTTP
  API and static UI serving, not DOM editing, `localStorage` persistence, graph
  layout, zoom/search/keyboard navigation or accessibility in a real browser.
  `node --check` checks syntax only. Those remain in the manual checklist and
  pilot tasks.
- **Mixed-language scenario explanation.** The engine's scenario `explanation`
  string is currently English; UI labels around it are neutral Spanish. This is
  a known clarity item for the pilot.
- **Metadata/hosting.** `updated_at` is optional metadata (currently
  `2026-12-18`); when absent the UI states no update date. Hosting/publishing
  and any remote URL are decided in #7; the validation server binds to
  `127.0.0.1` by default and keeps no student state.
- **Human validation is still pending.** There is no faculty/coordination
  sign-off and no pilot feedback in this branch. Do not treat automated green
  tests as approval to spread the link.

## Manual and faculty/coordination review checklist

**Status: PENDING — not completed.** No reviewer is recorded.

- Reviewer name / role: `______________________________`
- Institution or coordination role: `______________________________`
- Review date: `______________________________`
- Decision: `pending`

Reviewer checklist:

- [ ] **Rules:** confirm the `regular`/`approved` prerequisite rule, AND
      prerequisites, optative prerequisites and `choose: 2` against the real
      curriculum; flag missing special rules, equivalences or annual subjects.
- [ ] **Assumptions:** confirm the visible Phase 1 assumptions (all subjects
      offered every term, one term per subject, relative terms, finals do not
      consume course slots, no credit or retake model).
- [ ] **Case expectations:** check the hand-checked table states and expected
      graduation terms, eligibility membership/exclusion, critical paths,
      optimal sets and scenario delta. Pay particular attention to the
      capacity arithmetic, the `regular` approval lag, the `in_progress`
      enrollment lag and optative counting.
- [ ] **Student-facing wording and disclaimer:** check that labels
      (`Habilitada`, `Crítica`, statuses), assumptions, data version/date,
      sources and the unofficial/no-endorsement disclaimer are clear and do
      not imply an official record or guarantee.
- [ ] **Missing real cases:** identify any additional student scenario that
      should become a test or issue (equivalences, transfers, annual subjects,
      special prerequisite rules, etc.).

Sign-off (fill only after the review actually happens):

- [ ] Approved for broad sharing (after pilot feedback triage)
- [ ] Changes requested — follow-up issue: `#__________`
- [ ] Not reviewed

Reviewer signature: `______________________________` Date: `______________`

Record any discrepancy as a GitHub issue referencing #8. Do not edit plan data
or engine rules silently; changes need tests and the `_ES` documentation
counterpart.

## Student pilot kit

**Status: PENDING — no students recruited, no sessions run, no feedback
collected.**

### Scope, privacy and setup

- Suggested group: **5–10 students** with varied situations (initial,
  intermediate, advanced and regular-pending if possible). The coordinator
  selects participants; this repository records no names, emails, student IDs,
  academic records or demographic data.
- Run locally:
  1. `uv sync --frozen`
  2. `uv run python scripts/serve_ui.py`
  3. Open `http://127.0.0.1:8000/` (use `--port` or `--plan-dir` if needed).
  4. Stop the server with `Ctrl+C`.
- Privacy constraints: student state stays in browser `localStorage` under
  `siguiente-materia:ui:v1`; there are no accounts or analytics. The local
  server is stateless, receives only anonymized subject ids/statuses, load
  limit, objective and optional scenario ids, keeps no state, writes nothing
  and binds to `127.0.0.1` by default. Feedback must contain **no personal
  data** (no names, contact details, student IDs, academic records or
  personally identifying screenshots). If remote hosting is considered, resolve
  #7 privacy/approval first.
- **Sharing gate:** do not spread the link before automated checks are green,
  manual/faculty review is documented, feedback is translated into issues or
  adjustments, and explicit sharing approval is recorded. Until then the app is
  for local testing only.

### Tasks to observe (manual browser session)

1. **First impression and trust:** open `/`; verify the plan name, institution,
   data version/date (`2026-12-18`), sources, unofficial disclaimer and visible
   assumptions are readable. Ask what the participant understands before
   clicking.
2. **Initial case:** use **Cargar ejemplo** or set only `Curso de ingreso` to
   `Aprobada`, limit 4 and objective `minimize_graduation_term`; run **Analizar
   mi situación**. Compare with expected term 11, the 11 eligible subjects and
   the critical path; check whether alternatives/truncation are clear.
3. **Intermediate case:** set the `intermedio` fixture statuses (or a
   representative subset) with limit 4; analyze. Check term 6, the frontier
   eligible subjects, the critical path and whether the graph's eligible and
   critical marks are understandable.
4. **Regular and in-progress cases:** set `taller...1` to `Regular` and
   `taller...2` to `Pendiente` (limit 2), analyze, and ask the participant to
   explain the projected term and eligibility. Optionally repeat with
   `teoria_de_la_decision_estadistica` as `Cursando` and
   `analisis_exploratorio_de_datos` pending. Note whether the `Regular` versus
   `Aprobada` distinction is clear.
5. **Advanced case and persistence:** set the `avanzado` fixture (pending
   `analisis_exploratorio_de_datos`, regular `taller...2`, limit 2); analyze and
   check term 1 and graph badges. Reload the page to confirm persistence; use
   **Limpiar / reiniciar** to confirm reset.
6. **Scenario comparator:** use the `limite_bajo` fixture with limit 3, analyze
   base (term 1), exclude `analisis_exploratorio_de_datos`, run **Simular
   escenario** and check base 1, scenario 2, delta +1, feasibility and
   explanation. Clear the scenario afterward.
7. **Interaction and accessibility:** use search, zoom in/out/reset, Tab and
   Enter/Space on graph nodes; check legend contrast, long-name wrapping and
   scrolling on the participant's screen size. Note issues without recording
   identity.
8. **Wording and expectations:** ask the participant to point to confusing
   labels, assumptions or moments where they expected a different next step or
   result.

### Feedback questions

Ask in neutral Spanish (the Spanish counterpart of this document contains the
same questions) and record only anonymized answers:

1. Before reading the legend, what did you think **Habilitada** and **Crítica**
   meant?
2. Did the projected graduation term and eligible subjects match what you
   expected from your situation? What surprised you?
3. After an analysis, was it clear what to do next? Which step was unclear?
4. Could you explain the difference between **Regular** and **Aprobada** for
   prerequisites after trying the regular case?
5. Did any wording feel like an official record or guarantee, or imply
   university endorsement? Quote the exact text.
6. Did the scenario comparator help you compare alternatives? Were the delta
   and explanation clear?
7. Which real academic situation was missing or not represented (equivalences,
   annual subjects, transfers, special rules, etc.)?
8. Did you encounter any error, broken layout or confusing behavior? Describe
   the browser/device type only if useful; include no personal data.

### Where to record feedback

- Open or update a GitHub issue referencing #8 (or add a comment to #8 using
  the issue template). Use one item per issue or a clearly numbered list.
- For each item record: anonymized participant label (for example `P1`),
  fixture/cap/objective, observed behavior versus expected behavior, browser
  and device type if relevant, and severity.
- Do not paste names, emails, student IDs, academic records, or screenshots
  containing personal data. Do not commit feedback files with personal data.
  Aggregate only anonymized notes in the issue/PR.

### Severity and decision rules

| Severity | Examples | Decision rule |
|---|---|---|
| **Blocker** | Wrong rule/result against a hand-checked case; privacy/security problem; missing disclaimer or data version | Stop the pilot and sharing; open an issue; fix with a regression test before continuing. |
| **High** | Repeated confusion about eligibility, `Regular`/`Aprobada` or optative count; wording implying official guarantee; scenario result mismatch | Open an issue; fix and add/adjust automatically tested evidence before broad sharing. |
| **Medium** | Clarity, layout, localization or accessibility issue that does not change results | Open an issue and schedule the fix; batch with other pilot adjustments. |
| **Low** | Typo or cosmetic issue | Open an issue/backlog item; optional follow-up. |

Triage rule: every feedback item must become an issue or a documented
adjustment with its reason. Never silently change data or engine behavior, and
preserve alternatives/trade-offs when recommendations tie.

### Pending activity tracker

| Activity | Owner | Status | Evidence |
|---|---|---|---|
| Automated validation suite | Implemented in this branch | DONE (local evidence) | Commands and observed results in [Automated evidence](#automated-evidence). |
| Faculty/coordination review | Human reviewer/coordinator TBD | **PENDING** | Checklist above has no sign-off yet. |
| Student pilot sessions (5–10 suggested) | Human coordinator TBD | **PENDING** | No students, sessions or feedback recorded. |
| Feedback triage into issues/adjustments | Maintainer/team TBD | **PENDING** | No feedback received yet. |
| Explicit approval to share the link | Task owner/maintainer TBD | **PENDING** | Do not distribute the link; issue #8 remains open. |

---

[Español](validation_ES.md)
