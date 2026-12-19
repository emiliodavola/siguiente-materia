# siguiente-materia

An interactive, local-first degree-planning tool for Spanish-speaking students: they record their academic situation per subject and decide which subjects to take to minimize delays in degree progress.

> **Unofficial orientation tool.** It does not replace the university's academic information and is not an official record. Projections and recommendations rely on versioned data and explicit assumptions that must be shown with every result.

## Project status

Repository in bootstrap stage. The roadmap and acceptance criteria live in the issues:

- [#1 — Phase 1: interactive MVP without offering sync](https://github.com/emiliodavola/siguiente-materia/issues/1)
- [#2 — Phase 2: offering sync and new study plan (medium term)](https://github.com/emiliodavola/siguiente-materia/issues/2)

Phase 1 assumes every subject is offered every term; availability is modeled behind a replaceable mask for Phase 2. Student state is stored locally in the browser, with no accounts and no backend.

The legacy CPM prototype (R script, CSV data and ProjectLibre file) is kept out of this initial version as a local reference until it is replaced in issues #3 and #4.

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

Open <http://127.0.0.1:8000/> for the list view or
<http://127.0.0.1:8000/graph.html> for the graph view. Use `--host`, `--port` or
`--plan-dir` to change the defaults; see [docs/ui.md](docs/ui.md).

Tests run with `uv run pytest`. Repository conventions live in [AGENTS.md](AGENTS.md).

## License and security

- MIT License: see [LICENSE](LICENSE).
- Vulnerability reporting: see [SECURITY.md](SECURITY.md).

---

[Español](README_ES.md)
