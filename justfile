# Hyperion task runner.
# Prereqs: just, bash (Git Bash on Windows), age, sops, docker, uv, pnpm.
# See docs/secrets.md for one-time setup.

# Default: list available recipes.
default:
    @just --list --unsorted

# Idempotent setup: verifies age + sops + key, decrypts root .env, splits
# into per-tier files, installs the pre-commit hook. Safe to re-run; cheap
# enough to invoke on every `just dev`.
bootstrap:
    @bash scripts/bootstrap.sh

# Bring up Postgres + Redis in Docker (backend + frontend run on host).
# Runs bootstrap first so env state is current.
dev: bootstrap
    @docker compose --env-file infra/.env -f infra/docker-compose.yml up -d
    @echo ""
    @echo "Services up. Next steps (each in its own terminal):"
    @echo "  backend:   cd backend && uv sync && uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload"
    @echo "  frontend:  cd frontend && pnpm install && pnpm dev"

# Stop services.
down:
    @docker compose -f infra/docker-compose.yml down

# Open the encrypted root .env in $EDITOR (sops handles encrypt/decrypt).
edit-secrets:
    @sops .env

# Re-encrypt root .env after adding/removing .sops.yaml recipients.
rekey:
    @sops updatekeys .env

# Print a strong random password. Use this to mint POSTGRES_PASSWORD and
# REDIS_PASSWORD values; paste the output into `just edit-secrets`.
# Shared app/datastore credentials are not auto-generated (Stage B will
# source them from managed-service providers).
gen-password:
    @openssl rand -base64 32 | tr -d '\n' | tr '/+' '_-' | cut -c1-32 && echo

# Run local checks mirroring CI.
check:
    @cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy hyperion
    @cd frontend && pnpm lint && pnpm typecheck
    @gitleaks detect --source=. --verbose
