#!/usr/bin/env bash
#
# Hyperion dev stack launcher (macOS / Linux).
# Brings up Postgres + Redis in Docker, then points the dev at the next steps.
# Deliberately does NOT start backend + frontend — run those in their own
# terminals so reload, logs, and Ctrl+C stay sane on both OSes.

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose_file="${repo_root}/infra/docker-compose.yml"
env_file="${repo_root}/infra/.env"
env_example="${repo_root}/infra/.env.example"

if ! command -v docker >/dev/null 2>&1; then
  echo "error: docker is not installed or not on PATH." >&2
  echo "install Docker Desktop and re-run this script." >&2
  exit 1
fi

if [[ ! -f "${env_file}" ]]; then
  echo "infra/.env not found — copying from .env.example"
  cp "${env_example}" "${env_file}"
fi

docker compose --env-file "${env_file}" -f "${compose_file}" up -d

cat <<'EOF'

Services up. Next steps (each in its own terminal):

  backend:
    cd backend && uv sync && uv run uvicorn hyperion.main:create_app \
      --factory --port 8000 --reload

  frontend:
    cd frontend && pnpm install && pnpm dev

When you're done:

  cd infra && docker compose down

EOF
