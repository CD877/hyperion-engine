# Hyperion backend

FastAPI service for Hyperion. Pure Python, one codebase, modular inside
(see the design spec in [`../docs/specs/`](../docs/specs/)).

## Prerequisites

- Python 3.12 (pinned in `.python-version`)
- [`uv`](https://docs.astral.sh/uv/) for environment + lockfile management
- Services running from [`../infra/`](../infra/) (Postgres + pgvector, Redis)

## Setup

```bash
cd backend
uv sync                  # installs runtime + dev deps into .venv
cp .env.example .env     # edit if your Postgres/Redis differ from defaults
```

## Run the API

```bash
uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload
```

Then:

```bash
curl localhost:8000/healthz     # cheap liveness
curl localhost:8000/readyz      # pings Postgres + Redis, 503 if either down
```

## Lint, format, test

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
