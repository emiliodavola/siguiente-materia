# Phase 1 — Interactive MVP without offering sync

Source of truth: GitHub epic #1 and child issues #3–#8. Decision records: `docs/data-model.md` and `docs/data-model_ES.md`.

## Specs

- **S1 (plan data, issue #3/#4).** User: “plan inicial usá los archivos legacy pero renombralos a plan_de_estudio_2005 o de cualquier otra manera que te parezca profesional, moverlos a data/ o algo así, convertirlos a .csv o algún formato de texto plano (es mejor que sean .parquet y versionalos?)”
- **S2 (correlatives, issue #3/#5).** User: “semántica de correlativas, super importante este tema, podés cursar una correlativa pero no podés aprobarla o solicitar el examen final hasta que no hayas aprobado el examen final la materia previa”
- **S3 (optatives, issue #3/#5).** User: “este plan (2005) tiene varias optativas y el estudiante tiene que elegir solo 2 de todas las disponibles, las materias disponibles (cada una tiene sus dependencias padre específicas) no son las mismas siempre”
- **S4 (canonical schema, issue #3/#4).** User: “documentá el esquema canónico”
- **S5 (objective, issue #3/#5).** User: “el objetivo tiene que ser elegible, minimizar el cuatrimestre de egreso es una opción”

## Tasks

- T1 (#3) Define data model, states and rules — done (PR #16, merged `dc27965`); decision record in `docs/data-model.md` / `docs/data-model_ES.md`.
- T2 (#4) Prepare canonical Plan 2005 dataset and validators — done (PR #17, merged `0fecb8c`); dataset in `data/plans/2005/`, loader/validator in `src/siguiente_materia/plan.py`, executable in `scripts/validate_plan.py`, tests in `tests/test_plan_validator.py`.
- T3 (#5) Personalized analysis engine and recommendation — done (PR #18, merged `c9eb0aa`); engine in `src/siguiente_materia/engine.py`, tests in `tests/test_engine.py`, API doc in `docs/engine.md` / `docs/engine_ES.md`.
- T4 (#6) Interactive local-first UI — in progress on `feat/6-ui-local-first`; static UI in `web/` (`index.html`, `styles.css`, `app.js`), stateless stdlib API and static server in `src/siguiente_materia/web.py`, CLI in `scripts/serve_ui.py`, tests in `tests/test_web.py`, docs in `docs/ui.md` / `docs/ui_ES.md`.
- T5 (#7) Publish MVP and document operation — pending T4.
- T6 (#8) Validation with real cases and pilot — pending T5.

## Log

- L1 (2026-12-18): User requested starting epic #1 with decisions: legacy files become canonical Plan 2005 plain-text data; prerequisites require regular to enroll and approved for final/approval; Plan 2005 has optatives where the student chooses two; canonical schema must be documented; objective is selectable with `minimize_graduation_term` as one option.
- L2 (2026-12-18): Decision: canonical source is plain-text CSV/JSON under `data/plans/2005/` (not Parquet); schema and rules documented in `docs/data-model.md` (+ `_ES`). Open data item: full optative list and each one's prerequisites, plus `Biometría` vs `Bioestadística` reconciliation, before #4 can finish.
- L3 (2026-12-18): Maintainer confirmed the six-optative list from the public UNTREF Plan 2005 page: Bioestadística, Estadística Actuarial y de Seguros, Técnicas de Investigación en Ciencias Sociales, Psicometría, Econometría and Técnicas de Muestreo Aplicado.
- L4 (2026-12-18): Maintainer supplied all six optative prerequisite sets; legacy `Biometría` maps to `Bioestadística` (prerequisite: Introducción a la Biometría). #4 is no longer blocked by optative data.
- L5 (2026-12-18): Implemented canonical Plan 2005 dataset (42 mandatory + 6 elective subjects; optative group `choose: 2`; 74 prerequisite edges), JSON/CSV loader and validator, validator CLI, and tests. Chosen source format: plain-text CSV/JSON under `data/plans/2005/`; raw legacy `.pod` is not needed at runtime.
- L6 (2026-12-18): Started #5 engine with CP-SAT (ortools): term model defined in `docs/engine.md` / `engine_ES.md`; `regular` allows enrollment, `approved` required for approval/final; finals do not consume course slots; `in_progress` completes cursada in term 1; availability mask supported; `minimize_graduation_term` implemented; scenario add/remove compared in terms; 13 engine tests added.
- L7 (2026-12-18): Implemented #6 UI on `feat/6-ui-local-first`: static neutral-Spanish browser UI in `web/` (status table grouped obligatorias/optativas with filter, load/objective config, analyze/example/reset actions, results summary, simple timeline, eligible subjects, all optimal enrollment sets with truncation note, critical path, scenario comparator add/remove, assumptions/data version/sources/disclaimer, `localStorage` key `siguiente-materia:ui:v1`); stdlib-only stateless HTTP server and JSON API in `src/siguiente_materia/web.py` with CLI `scripts/serve_ui.py`. Privacy exception documented in `docs/ui.md` / `docs/ui_ES.md`: server-side CP-SAT API receives only anonymized subject ids/states/limit/objective/scenario, keeps no state, does not log bodies, and binds to `127.0.0.1` by default; no rules duplicated in the UI. Added optional `updated_at: 2026-12-18` to `data/plans/2005/plan.json` and documented it in `docs/data-model.md` / `docs/data-model_ES.md`. Evidence: `uv run pytest -q tests/test_web.py` -> 12 passed in 1.09s; `uv run pytest -q` -> 36 passed in 14.91s; `uv run ruff check .`, `uv run ruff format --check .`, `uv run python scripts/check_conventions.py`, `uv run mypy scripts src tests`, `uv run python scripts/validate_plan.py` and `pre-commit` on changed files all passed; local server smoke on port 8765 returned `GET /` 200, `GET /api/plan` 200 (plan_id 2005, updated_at 2026-12-18, 48 subjects) and real `POST /api/analyze` (Curso de ingreso approved, load 4) 200 with graduation_term 11.
