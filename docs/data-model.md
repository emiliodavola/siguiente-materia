# Data model and planning rules — Plan 2005

Decision record for issue #3. Implementation: dataset and validators (#4), engine (#5), UI (#6).

## Scope and sources

- Initial plan: **Licenciatura en Estadística, Plan 2005** (UNTREF public program material; see sources below).
- The legacy CSV and ProjectLibre files are migration inputs only. Canonical plan data lives under `data/plans/2005/` and is versioned in Git.
- The optative list is confirmed by the maintainer: Bioestadística, Estadística Actuarial y de Seguros, Técnicas de Investigación en Ciencias Sociales, Psicometría, Econometría and Técnicas de Muestreo Aplicado. Their prerequisite sets were supplied by the maintainer and are encoded in `prerequisites.csv`.
- The legacy ProjectLibre `Biometría` entry is replaced by the confirmed `Bioestadística` optative (same prerequisite: Introducción a la Biometría).

## Format and canonical layout

Plain-text UTF-8 CSV and JSON are the source of truth. Parquet is not used for the source: the plan has roughly 50 rows, and CSV stays readable, diff-friendly and dependency-free for version control. Derived application artifacts may use another format.

```text
data/plans/2005/
  plan.json
  subjects.csv
  prerequisites.csv
```

**`plan.json`**

```json
{
  "schema_version": 1,
  "plan_id": "2005",
  "name": "Licenciatura en Estadística — Plan 2005",
  "institution": "Universidad Nacional de Tres de Febrero",
  "duration_unit": "term",
  "updated_at": "2026-12-18",
  "elective_groups": [{"id": "optativas", "choose": 2}],
  "sources": []
}
```

`updated_at` is optional metadata (ISO date `YYYY-MM-DD`) shown by the UI as
the data version date; when absent the UI states that no update date is
recorded. `sources` lists origin references shown in the UI. The web metadata
reader requires `updated_at`, when present, to be a non-empty string and
`sources`, when present, to be a list of strings; the canonical plan validator
keeps its existing rules for these display fields.

**`subjects.csv`**

| Column | Meaning |
|---|---|
| `id` | Stable lowercase snake_case ASCII identifier; unique. Used by prerequisites and student state. |
| `name` | Canonical display name. |
| `kind` | `mandatory` or `elective`. |
| `elective_group` | Group id for electives; empty for mandatory subjects. |
| `duration_terms` | Positive integer number of terms; `1` for every subject in Plan 2005 unless corrected. |

**`prerequisites.csv`**

| Column | Meaning |
|---|---|
| `subject_id` | Subject being unlocked. |
| `prerequisite_id` | Required subject. |

Each row is an AND dependency. Prerequisite rows do not carry per-edge requirement levels: every edge follows the global rule below.

The legacy synthetic `FINAL` node is **not a subject**; completion is defined by the graduation requirement rule. `CURSO DE INGRESO` stays modeled as one subject, as in the legacy data, unless the plan owner splits it.

## Student state

One status per subject; an unlisted subject defaults to `pending`.

| Status | Meaning | Satisfies to enroll | Satisfies to approve/final |
|---|---|---|---|
| `pending` | Not started. | No | No |
| `in_progress` | Currently enrolled; cursada not yet completed. | No | No |
| `regular` | Cursada/regularizada completed; final exam pending. | Yes | No |
| `approved` | Final exam approved. | Yes | Yes |

Equivalences are treated as `approved` for the MVP; explicit equivalence data is not modeled yet.

## Prerequisite rule

User decision: *“podés cursar una correlativa pero no podés aprobarla o solicitar el examen final hasta que no hayas aprobado el examen final la materia previa.”*

For every prerequisite `P` of subject `S`:

- **Enrolling/cursar `S`** requires every prerequisite in status `regular` or `approved`.
- **Approving `S` or sitting its final exam** requires every prerequisite in status `approved`.

All prerequisites are AND; no OR relations are represented in Plan 2005. A student may be `regular` in `S` while a prerequisite final is pending, but cannot approve `S` until that prerequisite is `approved`.

## Electives

- Elective subjects belong to a group defined in `plan.json`. Plan 2005 requires choosing **2** optatives (`choose: 2`), per the user decision *“elegir solo 2 de todas las disponibles”*.
- Prerequisite rules apply to each optative individually.
- The set of available optatives depends on the student's state (`regular`/`approved` prerequisites); it is not a fixed list across students.
- Choosing which optatives to take is part of the planning decision.
- Confirmed optative prerequisites:

| Optative | Prerequisites |
|---|---|
| Bioestadística | Introducción a la biometría |
| Estadística actuarial y de seguros | Análisis demográfico; Introducción a la economía |
| Técnicas de investigación en ciencias sociales | Metodología de la investigación; Seminario de aplicaciones estadísticas 1; Métodos estadísticos no paramétricos |
| Psicometría | Metodología de la investigación; Métodos estadísticos no paramétricos |
| Econometría | Introducción a la economía; Estadística inferencial 2 |
| Técnicas de muestreo aplicado | Técnicas de investigación de mercado; Teoría y técnicas de muestreo; Estadística aplicada al control de la calidad; Introducción a la opinión pública |

## Completion requirement

A student is graduated when every mandatory subject is `approved` and the required number of electives in each elective group is `approved`.

Plan 2005 has no credit rules in the legacy data; credits are not modeled. Credit rules, if added later, require a schema version bump.

## Objective and planning inputs

- Every analysis request takes an `objective` identifier. The objective is selectable by the user.
- Phase 1 starts with `minimize_graduation_term`: minimize the term index in which the completion requirement is satisfied. Ties return every optimal alternative with trade-offs, never an arbitrary single answer.
- Additional objectives are registered by stable identifier; the list of extra Phase 1 objectives remains a product decision.
- Inputs: student statuses, `max_courses_per_term`, starting term, and an availability mask. In Phase 1 the mask marks every subject as offered every term; Phase 2 replaces this mask with the university offering.
- Default duration: one term per subject. The option to repeat a subject is not modeled in this version.

## Validation rules (#4)

The canonical validator must check at least:

- `plan.json`: supported `schema_version`, non-empty `plan_id`/`name`, valid `duration_unit`, elective groups with `choose >= 1`.
- `subjects.csv`: unique IDs, valid slug format, non-empty names, `kind` in `{mandatory, elective}`, electives have a known `elective_group`, mandatory have none, `duration_terms >= 1`.
- `prerequisites.csv`: both IDs exist, no self-dependency, no duplicate rows, no cycles (DAG), every subject reachable from subjects with no prerequisites.
- Elective groups: `choose` is not greater than the number of electives in the group.
- Errors are reported as `file:line: message`; the dataset loads only when every rule passes.
- Validation command: `uv run python scripts/validate_plan.py` (defaults to `data/plans/2005`; accepts another plan directory).

## Example test scenarios (base for engine tests)

These are the “casos de ejemplo”: concrete student states with expected results, used as test fixtures in #5.

1. **Fresh student.** Only `CURSO DE INGRESO` is approved. Eligible subjects are those whose prerequisites are empty or satisfied by that approval; graduation term is computed from that state.
2. **Regular vs approved.** A student has `regular` status in `A`, and `B` requires `A`. The student may enroll in `B`, but `B` cannot be approved or sit its final until `A` is `approved`.
3. **Load caps.** The same student state is evaluated with `max_courses_per_term = 1`, `2` and `3`. The projected graduation term must be monotonically non-increasing as the cap grows, and the enrollment set must respect the cap.
4. **Prerequisite chain.** A long prerequisite chain cannot be shortened by taking dependents early; the projected term reflects one term per chain step.
5. **Electives.** A student who satisfies prerequisites for only one optative cannot choose two until another optative becomes eligible; when several choices satisfy the requirement, every optimal alternative is shown.
6. **In progress.** A subject marked `in_progress` does not unlock its dependents until it becomes `regular`.

## Open data and validation owners

- **Optative data:** list and prerequisite sets confirmed by the maintainer (2026-12-18); encoded in the canonical dataset.
- **Additional objectives for Phase 1:** confirm which objectives besides `minimize_graduation_term` must be selectable.
- **Special prerequisites:** confirm whether any relation deviates from the global `regular`/`approved` rule (for example special OR rules or equivalences).
- **Name normalization:** maintainer validates the normalized subject names produced from the legacy files.

## Sources

- UNTREF degree page and Plan 2005 program PDF: <https://untref.edu.ar/carrera/estadistica>
- Legacy Plan 2005 migration files: local CSV and ProjectLibre inputs (not part of this bootstrap commit).
