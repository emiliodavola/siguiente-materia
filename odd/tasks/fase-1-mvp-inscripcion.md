# Phase 1 — Interactive MVP without offering sync

Source of truth: GitHub epic #1 and child issues #3–#8. Decision records: `docs/data-model.md` and `docs/data-model_ES.md`.

## Specs

- **S1 (plan data, issue #3/#4).** User: “plan inicial usá los archivos legacy pero renombralos a plan_de_estudio_2005 o de cualquier otra manera que te parezca profesional, moverlos a data/ o algo así, convertirlos a .csv o algún formato de texto plano (es mejor que sean .parquet y versionalos?)”
- **S2 (correlatives, issue #3/#5).** User: “semántica de correlativas, super importante este tema, podés cursar una correlativa pero no podés aprobarla o solicitar el examen final hasta que no hayas aprobado el examen final la materia previa”
- **S3 (optatives, issue #3/#5).** User: “este plan (2005) tiene varias optativas y el estudiante tiene que elegir solo 2 de todas las disponibles, las materias disponibles (cada una tiene sus dependencias padre específicas) no son las mismas siempre”
- **S4 (canonical schema, issue #3/#4).** User: “documentá el esquema canónico”
- **S5 (objective, issue #3/#5).** User: “el objetivo tiene que ser elegible, minimizar el cuatrimestre de egreso es una opción”

## Tasks

- T1 (#3) Define data model, states and rules — in progress on `docs/3-modelo-datos-reglas`; decision record in `docs/data-model.md` / `docs/data-model_ES.md`.
- T2 (#4) Prepare canonical Plan 2005 dataset and validators — in progress on `feat/4-plan-2005-dataset`; dataset in `data/plans/2005/`, loader/validator in `src/siguiente_materia/plan.py`, executable in `scripts/validate_plan.py`, tests in `tests/test_plan_validator.py`.
- T3 (#5) Personalized analysis engine and recommendation — in progress on `feat/5-motor-recomendacion`; engine in `src/siguiente_materia/engine.py`, tests in `tests/test_engine.py`, API doc in `docs/engine.md` / `docs/engine_ES.md`.
- T4 (#6) Interactive local-first UI — pending API from T3.
- T5 (#7) Publish MVP and document operation — pending T4.
- T6 (#8) Validation with real cases and pilot — pending T5.

## Log

- L1 (2026-12-18): User requested starting epic #1 with decisions: legacy files become canonical Plan 2005 plain-text data; prerequisites require regular to enroll and approved for final/approval; Plan 2005 has optatives where the student chooses two; canonical schema must be documented; objective is selectable with `minimize_graduation_term` as one option.
- L2 (2026-12-18): Decision: canonical source is plain-text CSV/JSON under `data/plans/2005/` (not Parquet); schema and rules documented in `docs/data-model.md` (+ `_ES`). Open data item: full optative list and each one's prerequisites, plus `Biometría` vs `Bioestadística` reconciliation, before #4 can finish.
- L3 (2026-12-18): Maintainer confirmed the six-optative list from the public UNTREF Plan 2005 page: Bioestadística, Estadística Actuarial y de Seguros, Técnicas de Investigación en Ciencias Sociales, Psicometría, Econometría and Técnicas de Muestreo Aplicado.
- L4 (2026-12-18): Maintainer supplied all six optative prerequisite sets; legacy `Biometría` maps to `Bioestadística` (prerequisite: Introducción a la Biometría). #4 is no longer blocked by optative data.
- L5 (2026-12-18): Implemented canonical Plan 2005 dataset (42 mandatory + 6 elective subjects; optative group `choose: 2`; 74 prerequisite edges), JSON/CSV loader and validator, validator CLI, and tests. Chosen source format: plain-text CSV/JSON under `data/plans/2005/`; raw legacy `.pod` is not needed at runtime.
- L6 (2026-12-18): Started #5 engine with CP-SAT (ortools): term model defined in `docs/engine.md` / `engine_ES.md`; `regular` allows enrollment, `approved` required for approval/final; finals do not consume course slots; `in_progress` completes cursada in term 1; availability mask supported; `minimize_graduation_term` implemented; scenario add/remove compared in terms; 13 engine tests added.
