# syntax=docker/dockerfile:1

FROM python:3.13-slim-trixie

# Pin the uv binary image so every build uses the same uv release.
COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app \
    && chown appuser:appuser /app

WORKDIR /app

# Copy only what the build and runtime need; .dockerignore keeps the context clean.
COPY --chown=appuser:appuser pyproject.toml uv.lock README.md LICENSE ./
COPY --chown=appuser:appuser src/ ./src/
USER appuser
RUN uv sync --frozen --no-dev

COPY --chown=appuser:appuser web/ ./web/
COPY --chown=appuser:appuser scripts/serve_ui.py ./scripts/serve_ui.py
COPY --chown=appuser:appuser data/plans/2005/ ./data/plans/2005/

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000

CMD ["sh", "-c", "exec python scripts/serve_ui.py --host 0.0.0.0 --port ${PORT:-8000}"]
