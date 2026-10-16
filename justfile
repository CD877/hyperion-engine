# Hyperion task runner.
# Prereqs: just, bash (Git Bash on Windows), age, sops, docker, uv, pnpm.
# See docs/secrets.md for one-time setup.

# Use bash consistently across platforms. On Windows this requires Git Bash
# to be on PATH — Git for Windows ships it at C:\Program Files\Git\bin\bash.exe.
# `just`'s own default is `sh -cu` which doesn't exist on vanilla Windows.
set shell := ["bash", "-c"]
set windows-shell := ["C:/Program Files/Git/bin/bash.exe", "-c"]

# Default: list available recipes.
default:
    @just --list --unsorted

# Idempotent setup: verifies age + sops + key, decrypts root .env, splits
# into per-tier files, installs the pre-commit hook. Safe to re-run; cheap
# enough to invoke on every `just dev`.
bootstrap:
    @bash scripts/bootstrap.sh

# Bring up Postgres + Redis in Docker (wait for healthchecks), then start
# the backend on host with auto-reload in the foreground. Runs bootstrap
# first so env state is current. Frontend runs separately via `just frontend`.
dev: bootstrap
    @docker compose --env-file infra/.env -f infra/docker-compose.yml -f infra/docker-compose.override.yml up -d --wait postgres redis
    @echo ""
    @echo "Datastores healthy. Starting backend on host (Ctrl+C to stop; datastores keep running)..."
    @echo "Frontend: open a second terminal and run 'just frontend'."
    @echo ""
    @cd backend && uv sync --quiet && uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload

# Frontend dev server (host). Assumes `just dev` is already running in another terminal.
frontend:
    @cd frontend && pnpm install --silent && pnpm dev

# Take a fresh Steam-playtime snapshot. Cheap: hits 3 Steam endpoints, upserts
# owned_games, writes one row per game into playtime_snapshots. Idempotent
# (unique constraint dedupes same-second invocations).
#
# Wire this to Windows Task Scheduler weekly for forward-looking weekly
# playtime analytics. After ~8 weeks of data, the snapshot query layer can
# diff consecutive snapshots into per-game weekly playtime.
snapshot:
    @cd backend && uv run python -m hyperion.ingestion ingest

# Run pending database migrations against the configured DATABASE_URL.
# SECURITY.md §4 SR7: migrations run only when explicitly invoked — the
# FastAPI process does not auto-migrate on startup.
migrate:
    @cd backend && uv run alembic upgrade head

# Show current migration revision.
migrate-status:
    @cd backend && uv run alembic current

# Create a new migration stub. Usage: just migrate-new "message here"
migrate-new message:
    @cd backend && uv run alembic revision --autogenerate -m "{{message}}"

# Dump Postgres to the pgbackups named volume. Stage A: local only.
# Before Stage B, retarget this at B2/S3/Backblaze and test restore.
backup *args:
    @"$BASH" scripts/backup.sh {{args}}

# Restore the latest backup from the pgbackups volume. Refuses to run
# against a nonempty database without exact --confirm-nonempty identity. Usage:
#   just restore             # list available backups
#   just restore --latest    # restore most recent
#   just restore <filename>  # restore specific file
restore *args:
    @"$BASH" scripts/restore.sh {{args}}

# Stop datastores. Backend / frontend are managed via their own terminals.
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

# Private fixed-revision package: protected PRIVATE_ENV_FILE is required.
private-up:
    @"$BASH" scripts/private-up.sh

private-migrate:
    @"$BASH" scripts/private-migrate.sh

private-down:
    @"$BASH" scripts/private-down.sh

private-smoke:
    @"$BASH" scripts/private-smoke.sh

private-package-test:
    @"$BASH" scripts/tests/private_package.sh

# Requires explicit immutable PRIVATE_BACKEND_IMAGE; creates only strict D0 targets.
restore-drill *args:
    @"$BASH" scripts/restore-drill.sh {{args}}

private-catalog-bootstrap:
    @"$BASH" scripts/private-catalog-bootstrap.sh