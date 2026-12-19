# Local-first interactive UI (#6) and graph view (#20)

The student-facing UI is a static browser app in `web/` served by a stdlib-only,
stateless local HTTP server (`src/siguiente_materia/web.py`, launched with
`scripts/serve_ui.py`). It offers two views over the same canonical Plan 2005
dataset and JSON API:

- **List view** (`/`, `index.html`, `app.js`): status table grouped by mandatory
  and elective subjects.
- **Graph view** (`/graph.html`, `graph.html`, `graph.css`, `graph.js`): a
  layered prerequisite DAG with inline status editing, search, zoom and the
  same analysis and scenario panels.

Both views delegate every academic rule to `siguiente_materia.engine`, share
the browser's `localStorage` state and never authenticate.

## Quick path

1. Install the locked environment: `uv sync --frozen`
2. Start the local server: `uv run python scripts/serve_ui.py`
3. Open <http://127.0.0.1:8000/> for the list view or
   <http://127.0.0.1:8000/graph.html> for the graph view.
4. Set subject statuses, load limit and objective; choose **Cargar ejemplo** for
   a one-click sample state, then **Analizar mi situación**.
5. After a base result, pick eligible subjects to force-add or exclude in the
   scenario comparator and choose **Simular escenario**.

CLI flags: `--host` (default `127.0.0.1`), `--port` (default `8000`) and
`--plan-dir` (default `data/plans/2005`). The server loads and validates the
plan before binding and prints the URL; stop it with `Ctrl+C`.

## Views

| View | Path | How it represents the plan |
|---|---|---|
| List | `/` | Grouped status table (obligatorias / optativas) with a name filter and a navigation link to **Vista gráfica**. Existing list behavior is unchanged. |
| Graph | `/graph.html` | Left-to-right layered DAG. Levels follow the longest prerequisite path from roots; rows are ordered with a barycenter heuristic to reduce crossings. Long names wrap, and each subject is an accessible `<button>` node with an `aria-label`; Tab moves between nodes and Enter/Space selects one. Edges are an `aria-hidden` SVG overlay with arrowheads. The layout is responsive (graph plus side panel on wide screens, stacked on narrow screens). A navigation link returns to **Vista lista**. |

## UI flow

| Area | Behavior |
|---|---|
| Plan and assumptions | Shows plan name, institution, data version/date (`updated_at`), sources, the unofficial disclaimer and the visible planning assumptions (Phase 1: every subject offered every term; `regular`/`approved` prerequisite rule; relative terms; one term per subject). |
| Student situation | Status select per subject (`Pendiente`, `Cursando`, `Regular`, `Aprobada`), grouped as mandatory and elective in the list view. In the graph view, selecting a node opens a status editor for that subject; changes update the node color and save immediately. |
| Configuration | Maximum new courses per term (`max_courses_per_term`) and objective selector (`minimize_graduation_term`). |
| Actions | **Analizar mi situación** calls the engine; **Cargar ejemplo** approves `Curso de ingreso`, marks the rest pending, sets limit 4 and runs the analysis; **Limpiar / reiniciar** clears `localStorage` and resets the form. |
| Graph controls | Zoom in, zoom out and reset zoom buttons plus vertical/horizontal scroll inside the viewport. The legend explains node statuses, **Habilitada**, **Crítica** and normal/critical prerequisite edges. A name/id search highlights matching nodes and dims the rest. |
| Results | Estimated graduation term (or the already-completed case when term 0), simple projected timeline, eligible subjects, every optimal term-1 enrollment alternative (with a truncation note when `ties_truncated`), and the personalized critical path. The graph view also adds **Habilitada** rings/badges to eligible nodes, **Crítica** rings/badges to critical-path nodes, and highlights critical-path edges. |
| Scenario comparator | Initialized from `eligible_for_enrollment`; checkboxes force-add or exclude next-term subjects, call the API, and show base term, scenario term, delta in terms, feasibility and explanation. **Limpiar escenario** resets the selections and result. |

Persistence uses the versioned `localStorage` key `siguiente-materia:ui:v1`,
storing statuses, load limit and objective. Both views read and write this same
key and sanitize invalid content; unknown subject ids are discarded when the
plan loads.

## HTTP API

All responses are JSON with UTF-8 encoding; errors return `{"error": message}`
with HTTP 400 (invalid JSON, invalid field shapes or engine validation error),
404 (unknown path) or 405 with an `Allow` header (unsupported method).

| Method and path | Request | Response |
|---|---|---|
| `GET /api/plan` | — | `plan_id`, `name`, `institution`, `duration_unit`, `updated_at`, `sources`, `elective_groups`, `subjects` (`id`, `name`, `kind`, `elective_group`) and `prerequisites` (`subject_id`, `prerequisite_id` edges in deterministic order). Prerequisite rule logic is intentionally omitted from the payload. |
| `POST /api/analyze` | `{statuses, max_courses_per_term, objective}` | `plan_id`, `objective`, `graduation_term`, `eligible_for_enrollment`, `optimal_enrollment_sets`, `critical_path`, `ties_truncated`. |
| `POST /api/simulate` | `{statuses, max_courses_per_term, objective, add, remove}` | `base_graduation_term`, `scenario_graduation_term`, `delta_terms`, `feasible`, `explanation`. |

`GET /` serves `web/index.html`; `GET /graph.html` serves `web/graph.html`,
which loads `/styles.css`, `/graph.css` and `/graph.js`. Static assets only
resolve inside `web/`. Request bodies are read in memory and are never logged
or persisted.

## Privacy and stateless solver API

AGENTS.md rule 5 keeps student state local and prohibits server-side personal
data. Because the exact CP-SAT solver runs in Python server-side (decision #5),
this slice adds a small **stateless** solver API as an explicit, documented
exception aligned with that rule:

- The browser sends only an anonymized mapping of canonical subject ids to
  statuses, the load limit, the objective and optional scenario ids. It never
  sends a name, account, identifier or free text.
- The server keeps no student state, writes nothing and does not log request
  bodies; every request is solved in memory.
- By default the server binds to `127.0.0.1`, so the app runs locally without
  exposing the API to a network.
- Browser state lives in `localStorage`; both views use no analytics, external
  fonts, CDNs or third-party network calls.

## No duplicated business rules

Both views render `GET /api/plan` and the analyzer responses verbatim. They do
not encode prerequisite sets, eligibility, graduation requirements or elective
choice logic; changing rules or data requires changing only the canonical
dataset and Python engine. The graph layout uses the plan's prerequisite edges
only to position nodes and draw arrows; eligibility, the critical path and
graduation terms always come from `/api/analyze` and `/api/simulate`. The
timeline is a simple rendering of `graduation_term` (terms `1..N` plus an end
marker; term 0 shows the already completed case) and does not assign subjects
to terms.

## Current limitations

- The exact solver can take several seconds (roughly 10–20 s on the real Plan
  2005 for some states); both views show a loading state and disable duplicate
  submissions.
- The timeline is derived only from the projected graduation term.
- The graph layout is visual only: levels and barycenter ordering are a
  deterministic client-side heuristic over canonical plan data, with no
  guarantee of minimal edge crossings. On narrow screens the graph scrolls and
  zooms instead of reflowing.
- Only the `minimize_graduation_term` objective is available.
- Phase 1 has no offering sync: every subject is assumed available every term.
- `updated_at` is optional metadata; when absent the UI states that there is no
  update date.
- Scenario `explanation` text is rendered as returned by the engine (currently
  in English), surrounded by neutral-Spanish labels.
- Hosting/publishing is decided in #7; this server is the local execution path.
