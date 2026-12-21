# Operations and deployment (#7)

**Live status: DEPLOYED (validation only).** The Render service
`siguientemateria` is live from `main` and the deployment smoke check passes; the
URL is recorded in issue #7. The repository is private and no deployment
credentials are committed. Do not share the public link broadly before the #8
pilot/faculty approval and explicit sharing approval.

## Quick path

1. Validate the data and run locally: `uv sync --frozen`,
   `uv run python scripts/validate_plan.py`, `uv run python scripts/serve_ui.py`.
2. Build and run the container: `docker build -t siguiente-materia .` then
   `docker run --rm -p 8000:8000 siguiente-materia`.
3. Smoke-test the running service:
   `uv run python scripts/smoke_deployment.py http://127.0.0.1:8000`.
4. Connect a container host to the private repository and apply `render.yaml`
   (or configure another Docker host with `PORT` and health check `/api/plan`),
   then run the smoke script against the public URL and record it in issue #7.
5. Verify the privacy/version/source/disclaimer checklist below and get human
   approval before sharing the URL.

## Architecture and topology

The app is a **single Python service**, not a static site:

- `scripts/serve_ui.py` starts `siguiente_materia.web` (stdlib
  `ThreadingHTTPServer`), which serves the static browser UI in `web/` at `/`,
  `/app.js`, `/styles.css` and `/graph.css`.
- The same process exposes the stateless JSON API: `GET /api/plan`,
  `POST /api/analyze` and `POST /api/simulate`.
- The exact CP-SAT solver runs in Python with `ortools`. GitHub Pages or another
  static-only host cannot run the solver or the API, even if the repository
  becomes public; a container-capable host is required.
- There is no database, no session store and no server-side student state.
  Browser state stays in `localStorage`.
- The container listens on `0.0.0.0:${PORT:-8000}`. The host provides public
  HTTPS and injects `PORT` (Render does this for web services). The health
  check path is `GET /api/plan`.
- The canonical Plan 2005 dataset under `data/plans/2005/` is bundled into the
  image and read once at startup.

## Local run and data

Requirements: [uv](https://docs.astral.sh/uv/), Python 3.13 and, for the
container path, Docker.

```bash
uv sync --frozen
uv run python scripts/serve_ui.py
```

Open <http://127.0.0.1:8000/>. Use `--host`, `--port` or `--plan-dir` to
change the defaults; see [ui.md](ui.md).

The canonical dataset is the versioned plain-text source
`data/plans/2005/plan.json`, `subjects.csv` and `prerequisites.csv`. Legacy CSV,
ProjectLibre and R files are migration references only and are not read at
runtime. There is no separate generated artifact or build step: to change plan
data, edit those files, update `updated_at` and `sources` in `plan.json`, then
validate:

```bash
uv run python scripts/validate_plan.py
```

The UI reads the data version/date (`updated_at`), sources and disclaimer from
`GET /api/plan`; the current Plan 2005 metadata is `updated_at: 2026-12-18`
with official and legacy migration sources listed in `plan.json`.

Full local gate:

```bash
uv run ruff check .
uv run ruff format --check .
uv run python scripts/check_conventions.py
uv run mypy scripts src tests
uv run pytest -q
uv run python scripts/validate_plan.py
node --check web/app.js
```

## Container build and run

```bash
docker build -t siguiente-materia .
docker run --rm --name siguiente-materia -p 8000:8000 -e PORT=8000 siguiente-materia
```

The `Dockerfile` is based on `python:3.13-slim-trixie`, copies a pinned
`ghcr.io/astral-sh/uv:0.13.14` binary, runs `uv sync --frozen --no-dev`, and
starts `scripts/serve_ui.py` on `0.0.0.0` with `${PORT:-8000}`. It runs as
non-root user `appuser` (uid `10001`) and copies only `pyproject.toml`,
`uv.lock`, `README.md`, `LICENSE`, `src/`, `scripts/serve_ui.py`, `web/` and
`data/plans/2005/`.

`.dockerignore` keeps `.git`, `.venv`, caches, `.atl`, local env files, tests,
docs, `odd/` and the legacy files (`cpm_carrera.R`, `plan_estudio.csv`,
`plan_estudio.pod`) out of the build context. No secrets are baked into the
image; the only runtime environment knob is `PORT`.

Smoke-test the running container:

```bash
uv run python scripts/smoke_deployment.py http://127.0.0.1:8000
```

`scripts/smoke_deployment.py` is stdlib-only, needs no new dependencies and
accepts an optional `--timeout` in seconds. It checks:

- `GET /` returns the student UI HTML that loads `/app.js`;
- `GET /app.js` contains the plan/analyze/simulate calls and the
  `siguiente-materia:ui:v1` storage key;
- `GET /api/plan` returns Plan `2005` with 48 subjects, 74 prerequisite edges,
  a non-empty `updated_at` and non-empty `sources`;
- `POST /api/analyze` succeeds for a fast near-complete state (all subjects
  approved except one mandatory leaf left pending) and returns
  `graduation_term = 1` with that leaf eligible;
- `POST /api/simulate` excluding that leaf from term 1 is feasible and returns
  base `1`, scenario `2`, delta `1`.

The smoke state contains only canonical subject ids and statuses; it never
sends identity.

## Hosting blueprint (Render)

`render.yaml` defines one Render Blueprint service:

| Field | Value |
|---|---|
| `type` | `web` |
| `runtime` | `docker` |
| `name` | `siguientemateria` |
| `plan` | `free` |
| `region` | `oregon` |
| `branch` | `main` |
| `dockerfilePath` / `dockerContext` | `./Dockerfile` / `.` |
| `healthCheckPath` | `/api/plan` |
| `autoDeployTrigger` | `checksPass` |

These keys follow the official Render Blueprint reference (verified
2026-12-19). Render injects `PORT`; the container command already uses
`${PORT:-8000}`. `checksPass` ties automatic deploys to the repository CI
checks; the Blueprint itself commits no secrets.

Render fixes the `onrender.com` slug when a service is created; renaming an
existing service does not change its URL. The service name above
(`siguientemateria`) was chosen to keep the public URL free of a random
collision suffix.

One-time human steps (no credentials in the repository):

1. **Choose host and visibility.** The repository is private. Do not change
   visibility merely to deploy unless a human explicitly approves it; Render
   can connect to a private GitHub repository through its GitHub App.
2. **Create the account connection.** Sign in to Render with the account that
   owns the repository, authorize the GitHub repository access, and create a
   Blueprint from `main` using `render.yaml`. For CLI or API use, keep the
   token outside git (local secret store or host environment); never commit or
   paste it into an issue or doc.
3. **Deploy.** Confirm the build uses the `Dockerfile` and the health check
   `GET /api/plan` passes. A free instance sleeps after inactivity; the first
   request after idle is a cold start and can take longer.
4. **Smoke-test and record.** Run
   `uv run python scripts/smoke_deployment.py https://<assigned-host>` and
   record the resulting URL in issue #7. Do not publish the URL in the README
   or share it until the checklist and approvals below are complete.
5. **Other container host.** Build the same `Dockerfile`, expose one HTTP port,
   inject `PORT` (default 8000), set health check `/api/plan`, and repeat the
   same smoke test and checklist. No provider-specific config is committed for
   alternatives.

## Deployment checklist

- [x] Choose the container host and repository visibility: Render free Docker
      web service; the repository stays private.
- [x] Configure the host account/repository connection outside git; no secrets
      are committed.
- [x] Build the image from the repository (`docker build`) and on Render.
- [x] Confirm `PORT` handling and set the health check to `/api/plan`.
- [x] Deploy from `main` and wait for the health check to pass.
- [x] Run `uv run python scripts/smoke_deployment.py <deployed-url>`; exit code
      was `0` (2026-12-19, commit `a4a7398`).
- [x] Verify privacy, data version/date, sources and disclaimer structurally on
      the deployed page/API: unofficial disclaimer and visible assumptions,
      `updated_at` `2026-12-18`, sources present, no personal fields in
      `/api/plan`, `localStorage` key `siguiente-materia:ui:v1`, no third-party
      URLs, and no tracked secret files.
- [ ] Before broad sharing, complete the manual browser DevTools check below.
- [x] Record the public URL in issue #7.
- [ ] Ask for human approval before sharing the link; do not share it before
      the #8 pilot/faculty approval either.

## Privacy verification

- **Browser state only.** Statuses, load limit and objective live in
  `localStorage` under `siguiente-materia:ui:v1`; there are no accounts and no
  server-side profile.
- **Anonymized API input.** Requests send only the mapping of canonical subject
  ids to statuses (`pending`, `in_progress`, `regular`, `approved`),
  `max_courses_per_term`, `objective` and optional `add`/`remove` subject ids.
  They never send a name, account, identifier or free text.
- **Stateless server.** Requests are solved in memory; the server writes no
  files and stores no state. The stdlib access log records only method, path
  and status (for example `POST /api/analyze`); request bodies are never
  logged. Do not add body logging.
- **No third parties in the UI.** No analytics, external fonts, CDNs or
  third-party network calls; the browser talks only to the same-origin API.
- **Manual checks after deploy.** In browser DevTools → Network, confirm only
  same-origin `/api/plan`, `/api/analyze` and `/api/simulate` calls with
  subject-id payloads. Confirm `/api/plan` contains no personal data and shows
  `updated_at`, `sources`, plan name and institution. Confirm the page shows
  the **Herramienta orientativa no oficial** disclaimer and the visible
  assumptions list. Confirm the container image and repository contain no
  `.env` or secret files (`.dockerignore` excludes them).

## Rollback and stop

- **Local server:** `Ctrl+C`. **Local container:** `docker stop` / `docker rm`
  (or use `docker run --rm` as above).
- **Hosted service:** suspend or delete the service from the host dashboard or
  CLI; in Render, use the deploy history to rollback to a previous deploy or
  suspend/delete the service. Deleting the service removes the public URL.
  There is no database or server-side student state to restore.
- **Withdraw a broken URL:** suspend/stop the service first, then fix forward
  with a revert commit on `main` and redeploy.
- **Data rollback:** revert the data change commit, run
  `uv run python scripts/validate_plan.py`, and redeploy.

## Known limitations

- The exact solver can take roughly 10–20 s on some full Plan 2005 states; a
  free hosting plan has limited CPU and cold starts after inactivity.
- Phase 1 assumes every subject is offered every term; there is no offering
  sync yet.
- Only the `minimize_graduation_term` objective is available.
- Credits, equivalences and multi-term subject durations are not modeled.
- The timeline shows projected graduation terms only; the graph layout is a
  deterministic client-side heuristic.
- Scenario `explanation` text is currently English surrounded by Spanish UI
  labels.
- The MVP has no user accounts or application-level rate limiting; the host's
  limits and the stateless design are the only controls. Review this before
  public traffic grows.
- Browser state is per device/profile and is not synced.

## Deployment status and remaining gates

As of 2026-12-19, the Render service is live as `siguientemateria` (clean
`onrender.com` slug) from `main`, deployed via Blueprint sync at commit
`dfeb8ed`; the deployment smoke check passed and the URL is recorded in issue
#7. The repository remains private and no secrets were committed. The #7
deployment acceptance criteria are met.

Remaining human gates before broad sharing (tracked by #8):

- before broad sharing, complete the manual browser DevTools check under
  "Privacy verification";
- complete the #8 faculty/coordination review and student pilot, and triage
  feedback into issues or adjustments;
- record explicit approval before sharing the link broadly.

The deployment PRs referenced `Refs #7`; issue #7 is closed once its deployment
acceptance criteria are met, while the gates above remain #8/sharing gates.

## Related docs

- [Project README](../README.md) ([Español](../README_ES.md))
- [Local-first interactive UI](ui.md) ([Español](ui_ES.md))
- [Personalized analysis engine](engine.md) ([Español](engine_ES.md))
- [Data model and planning rules](data-model.md) ([Español](data-model_ES.md))
