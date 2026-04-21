#!/usr/bin/env bash
#
# Backup Hyperion's Postgres database to the `pgbackups` named volume.
#
# Stage A: local only. Before Stage B, retarget this at B2/S3/Backblaze
# AND test restore at least once before any paying user exists.
# SECURITY.md §7 gate: "Backup restore tested at least once on a
# non-production database."
#
# Output files: /backups/hyperion-YYYYMMDDTHHMMSSZ.sql.gz inside the
# volume. Inspect the volume with:
#   docker exec hyperion-postgres ls -lh /backups

set -euo pipefail

container="hyperion-postgres"
volume_path="/backups"
retention_days="${BACKUP_RETENTION_DAYS:-30}"

log() { printf "backup: %s\n" "$*"; }
err() { printf "backup error: %s\n" "$*" >&2; exit 1; }

# --- Pre-flight ---
if ! command -v docker >/dev/null 2>&1; then
    err "docker not installed or not on PATH."
fi

if ! docker inspect --format='{{.State.Running}}' "$container" 2>/dev/null | grep -q '^true$'; then
    err "$container is not running. Run 'just dev' first."
fi

# --- Dump ---
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="${volume_path}/hyperion-${stamp}.sql.gz"

log "dumping to $target inside the pgbackups volume..."
# POSTGRES_USER and POSTGRES_DB are set in the container's env via compose.
docker exec \
    -e BACKUP_FILE="$target" \
    "$container" \
    bash -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner | gzip -9 > "$BACKUP_FILE"'

# --- Retention ---
log "applying ${retention_days}-day retention..."
docker exec "$container" \
    find "$volume_path" -name 'hyperion-*.sql.gz' -type f -mtime "+${retention_days}" -delete || true

# --- Summary ---
log "current backups in volume:"
docker exec "$container" bash -c "ls -lh ${volume_path} | grep hyperion- || echo '(none)'"

log "done. file: $target"
