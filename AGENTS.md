# AGENTS.md

> Project conventions and hard rules for AI coding agents working in this repository.

## What this repository is

`siguiente-materia` is an interactive, student-facing degree-planning tool for Spanish-speaking students. A student records their situation per subject and gets:

- which subjects are eligible next term;
- their personalized critical path;
- a projected completion (graduation) term;
- enrollment recommendations and comparisons that minimize delays.

It is an **unofficial orientation tool**, not the university's academic record. See "Non-negotiable rules".

## Roadmap and source of truth

- Work is tracked in GitHub issues. Epics:
  - **#1** — Phase 1: interactive MVP without offering sync.
  - **#2** — Phase 2: offering sync and new study plan (medium term).
- Issues are linked as native sub-issues; read the relevant issue and its acceptance criteria before starting work.
- Phase 1 must not ingest the university offering: all subjects are assumed available every term. Availability is a replaceable mask so Phase 2 can plug in without rewriting the engine.

## Non-negotiable rules

1. **Single source of truth for academic data.** Plan data lives in a versioned canonical dataset (schema and plan source decided in #3/#4); the app consumes generated artifacts, never legacy ProjectLibre artifacts or a hand-maintained duplicate. Do not encode business rules in the UI.
2. **Anti-clickops across the whole repository.** Everything must be reproducible from code, checked-in scripts or CLI: dataset generation and validation, builds, tests, dependency/version updates, publishing/deploy, and repository operations where tooling exists (`uv`, `git`, `gh`). Never rely on manual dashboard/portal edits, hand-modified generated files, or undocumented console state. When a step truly cannot be automated (for example, an official university download or a GitHub setting), document it as an explicit checklist in the repository and version its output.
3. **Never hide assumptions.** Rules not confirmed by the institution (prerequisite satisfied by cursada vs aprobada, optativas/credits, annual subjects, offering patterns) are explicit assumptions, documented and visible in the UI.
4. **Correctness matters to real students.** A wrong prerequisite or recommendation can make a student enroll badly. Add tests for every rule; never show unofficial output without data version/date, source and disclaimer. When multiple recommendations tie, show alternatives/trade-offs instead of inventing one answer.
5. **Local-first and private.** Student state lives in the browser (`localStorage`); no accounts, no server-side personal data. No student state leaves the device by default. If a stateless solver API is added, send only anonymized subject IDs/states; never identity.
6. **No secrets in the repo.** Use environment variables or a gitignored local env file; never commit tokens or credentials. Never force-add ignored files.
7. **Commit the locks.** Commit the Python dependency manifest and the uv lockfile once the project exists. Never commit virtual environments, caches or local env files.
8. **Unofficial by default.** Do not imply endorsement by the university; no official logos/names without permission.
9. **Docstrings (Python).** Every module, class and function needs a docstring describing purpose, arguments and return value. Applies to scripts, tests and library code.
10. **Explicit typing.** In Python annotate every declaration as `name: type = value`, every parameter and every function return. In browser code use typed interfaces (TypeScript preferred once the UI stack is chosen); no untyped business logic.
11. **Every issue and PR has an assignee.**
12. **Issue-first.** Non-trivial changes reference an issue; use `Closes #N` only when the PR truly completes it (GitHub closes the issue even if the phrase is negated). Trivial docs fixes may open a PR without an issue.
13. **Docs stay aligned.** Keep user documentation, its Spanish `_ES` counterpart, the issue's decisions/checklists and engineering docs aligned in the same PR when behavior, commands, data format, assumptions or roadmap change.
14. **No direct pushes to `main`.** Use a branch (`feat/...`, `fix/...`, `docs/...`, `chore/...`) and a small PR. Conventional Commits. Keep tests and docs with the code.
15. **Keep the command surface in sync.** When a command or script is added or renamed, update the docs and add a guard test when the tooling exists.
16. **Language and bilingual docs.** English is the primary language: code, identifiers, README and `docs/` are written in English. `README.md` and every document under `docs/` also have a neutral-Spanish counterpart using the `_ES` suffix before the file extension (for example `README_ES.md`, `docs/foo_ES.md`); keep both versions in sync in the same PR. Student-facing UI copy and student documentation are in neutral Spanish. Commit messages: Conventional Commits, English preferred.

## Organic Driven Development (ODD)

ODD is the default workflow for every task in this repository.

1. **Authorize.** Confirm the request authorizes a change. Investigation, review, audit and proposal work stays read-only unless implementation is explicitly requested.
2. **Explore first.** Read the relevant issue, its acceptance criteria and the current code/data before proposing or editing. Never fill an unknown with an unstated assumption.
3. **Resolve uncertainty before acting.** Confirm open product decisions in the issue or with the user; record accepted assumptions. Ask one focused question at a time when a genuine decision is still open.
4. **Classify the task.**
   - **Small**: outcome clear, risk contained, resumable from the request/issue and diff → work inline, no durable task document.
   - **Large**: multi-session, broad exploration or independent work units → track progress in the issue and create a feature document under `odd/tasks/` with specs (verbatim requirements), tasks linked to specs, and a log of decisions/evidence. Mirror progress in the issue.
   File count alone never decides the classification.
5. **Test-first for behavior changes.** When deterministic behavior is touched, observe a failing test first, implement until green, then refactor. Add a regression test for every existing behavior that shares the changed code. Docs-only changes need structural readback instead; state the exception.
6. **Implement and verify.** Keep the change inside the issue scope. Tests and docs (both English and `_ES`) ship with the code. Run the required checks, record commands and observed results, and never claim completion without evidence; list skipped or unavailable checks.
7. **Keep it anti-clickops.** Every operation must be a checked-in script, command or explicit checklist; never rely on undocumented portal state.
8. **Close honestly.** Report the outcome, verification evidence, blockers and next step. Pending reviews, CI or dependencies are not a pass. Follow the branch, issue-first, assignee and bilingual documentation rules.

## Current state (pre-Phase 1)

The legacy CPM prototype is intentionally outside this bootstrap's version control; local copies remain reference only until replaced in #4:

- A legacy CSV model of 43 activities and 78 arcs; it encodes an activity-on-node graph in AOA format with duplicate arcs, unit durations and a `FINAL` activity; it is stale relative to the ProjectLibre model (optativas Econometría and Biometría missing) and carries the `DISE?O` typo.
- The ProjectLibre binary and rendered PDFs are not a source of truth.
- A legacy R script depends on `plot_crit_pathAOA()`, no longer available in `critpath` >= 0.1.5 per its NEWS; do not build on it.
- Legacy artifacts may still carry old `cpm_carrera` names; the project and repository name is `siguiente-materia`.
- Local agent tooling directory is not committed.

## Target architecture (from issues #1/#2)

- **Language:** Python is the implementation language for the dataset pipeline, analysis engine and build tooling; the browser layer stays local-first and its stack is decided in #5/#6.
- **Phase 1:** static site with the analysis running in the browser; state in `localStorage`; no backend. If exact optimization cannot run client-side, evaluate a small stateless solver API in #5 before compromising privacy or cost.
- Availability is a per-term mask; in Phase 1 every subject is available every term.
- **Phase 2:** offering Excel → normalize names to subject IDs with an alias table → validate and diff → human review → versioned snapshot. Future offerings are unknown; require explicit base/pessimistic assumptions (#9/#10).
- Study plans are versioned; the new plan is added as data (#12), not a code fork.
- **Publishing:** the repo is private; GitHub Pages on private repositories needs a paid plan. Decide in #7 between making the repo public or using an alternative static host (Cloudflare Pages, Netlify, Vercel). Verify no personal data is published.

## Environment & tooling

- **Python**: managed with **uv** (Python 3.13; pin the exact version in the project configuration).
- **Commands**: use `uv add <package>` for dependencies, `uv sync --frozen` to install the locked environment, and `uv run <command>` to run scripts, tests and tooling. Never `pip install` into the project.
- **Locks**: commit dependency manifests and the uv lockfile; keep virtual environments, caches and env files untracked.
- **Pre-commit hooks**: install once per clone with `uv run pre-commit install`; git hooks are not cloned, so every fresh clone must install them.
- **R**: legacy only; do not start new implementation code in R.

## Commands and verification

There is no application engine or rule/recommendation suite yet. The bootstrap gate runs dependency sync, lint, format check, convention check, type checking, the smoke tests and dependency auditing through `uv`.

Do not claim completion of rule/recommendation changes without tests once the engine exists. Required checks for a change:

- data validation: unique IDs, existing prerequisites, acyclic graph, reachable nodes;
- rule/recommendation tests with hand-checked student scenarios (initial, advanced, pending regular, load caps 1/2/3, long chains, optativas);
- for docs-only edits, structural readback of the final file is sufficient.

Record observed checks and any skipped or unavailable ones when reporting.

## Security

- Never commit secrets, tokens or personal data.
- Student state stays local; no third-party analytics or telemetry carrying academic data.
- Published data/source snapshots must come from official or public sources; review terms of use before automating download of the university Excel.
- Secret scanning and dependency auditing are part of the gate and must never be bypassed.

## References

- GitHub epics: #1 (Phase 1, MVP without offering sync) and #2 (Phase 2, offering sync and new plan). Child issues hold scope and acceptance criteria.
