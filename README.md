# siguiente-materia

An interactive, local-first degree-planning tool for Spanish-speaking students: they record their academic situation per subject and decide which subjects to take to minimize delays in degree progress.

> **Unofficial orientation tool.** It does not replace the university's academic information and is not an official record. Projections and recommendations rely on versioned data and explicit assumptions that must be shown with every result.

## Project status

Phase 1 MVP is implemented and deployed on Render for validation. The roadmap and acceptance criteria live in the issues:

- [#1 — Phase 1: interactive MVP without offering sync](https://github.com/emiliodavola/siguiente-materia/issues/1)
- [#2 — Phase 2: offering sync and new study plan (medium term)](https://github.com/emiliodavola/siguiente-materia/issues/2)

Phase 1 assumes every subject is offered every term; availability is modeled behind a replaceable mask for Phase 2. Student state is stored locally in the browser, with no accounts and no server-side student state; the exact CP-SAT solver runs in a small stateless JSON API.

The legacy CPM prototype (R script, CSV data and ProjectLibre file) remains a local-only historical reference; it is not used by the application.

The Phase 1 MVP is deployed on Render for validation; its public link is not shared until the #8 pilot/faculty approval. See [docs/operations.md](docs/operations.md) for the deployment topology, current status and remaining gates.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync --frozen
uv run pre-commit install
```

Run the local-first web UI (static browser app plus stdlib stateless JSON API):

```bash
uv run python scripts/serve_ui.py
```

Open <http://127.0.0.1:8000/> for the interactive graph UI. Use `--host`,
`--port` or `--plan-dir` to change the defaults; see [docs/ui.md](docs/ui.md).

Validate the canonical data and run tests:

```bash
uv run python scripts/validate_plan.py
uv run pytest -q
```

Tests run with `uv run pytest`. Repository conventions live in [AGENTS.md](AGENTS.md).

## Deploy and operations

The exact solver runs in Python, so the app deploys as one container service (static UI plus stateless API), not on static-only hosting such as GitHub Pages.

```bash
docker build -t siguiente-materia .
docker run --rm -p 8000:8000 siguiente-materia
uv run python scripts/smoke_deployment.py http://127.0.0.1:8000
```

The hosting blueprint (`render.yaml`), deployment status, privacy verification, rollback and remaining gates are in [docs/operations.md](docs/operations.md) ([Español](docs/operations_ES.md)). The Render Blueprint is applied and the deployed service passes the smoke check; the URL is recorded in issue #7 and is not shared broadly until the #8 pilot/faculty approval.

## License and security

- MIT License: see [LICENSE](LICENSE).
- Vulnerability reporting: see [SECURITY.md](SECURITY.md).

---

[Español](README_ES.md)
