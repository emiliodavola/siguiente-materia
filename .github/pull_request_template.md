## What this changes

<!-- Two or three lines. What changed and why. Link the issue or decision involved. -->

Closes #

## Type

- [ ] Documentation or repository bootstrap
- [ ] Data model or canonical dataset
- [ ] Analysis engine or recommendation
- [ ] Interactive UI
- [ ] Tests or CI
- [ ] Tooling or dependencies

## Product and data impact

- [ ] Phase 1 scope respected: no university offering ingestion added before Phase 2.
- [ ] Assumptions are explicit and visible (for example, every subject offered every term in Phase 1).
- [ ] Student state stays local; no personal data or identity leaves the device.
- [ ] Student-facing output includes data version/date, source and disclaimer.
- [ ] Tied recommendations show alternatives/trade-offs instead of inventing one answer.

## Documentation

- [ ] User documentation reflects the new state and commands.
- [ ] English and neutral-Spanish (`_ES`) versions of `README.md` and every affected document under `docs/` are updated and in sync.
- [ ] `AGENTS.md` and issue decisions/checklists are updated if behavior, commands, data format, assumptions or roadmap changed.
- [ ] No stale "current state" claims or hard-coded local file lists remain.

## Checks

- [ ] The pull request has an assignee.
- [ ] `uv sync --frozen`
- [ ] `uv run ruff check .`
- [ ] `uv run ruff format --check .`
- [ ] `uv run python scripts/check_conventions.py`
- [ ] `uv run python scripts/validate_plan.py`
- [ ] `uv run mypy scripts src tests`
- [ ] `uv run pytest`
- [ ] `uv run pip-audit`
- [ ] `uv run pre-commit run --all-files` (includes gitleaks)
- [ ] No secrets, tokens, credentials or real student data in the diff.
- [ ] Commits are on a feature branch (never `main`) and are reviewable work units.
- [ ] Tests and docs updated alongside the behavior.

## Notes for the reviewer

<!-- Where should a reader look first? Any open question or known limitation? -->
