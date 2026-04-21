#!/usr/bin/env bash
#
# Restore a Hyperion Postgres backup from the `pgbackups` named volume.
#
# Usage:
#   scripts/restore.sh                 # list available backups
#   scripts/restore.sh <filename>      # restore that backup
#   scripts/restore.sh --latest        # restore the most recent
#
# Refuses to run when the database appears to contain data (safety
# check — override with FORCE=1 if you really mean it). Intended for
# disaster-recovery and restore-drills, not routine use.

set -euo pipefail

container="hyperion-postgres"
volume_path="/backups"

log() { printf "restore: %s\n" "$*"; }
err() { printf "restore error: %s\n" "$*" >&2; exit 1; }

if ! command -v docker >/dev/null 2>&1; then
    err "docker not installed or not on PATH."
fi

if ! docker inspect --format='{{.State.Running}}' "$container" 2>/dev/null | grep -q '^true$'; then
    err "$container is not running. Run 'just dev' first."
fi

# --- List mode ---
if [[ $# -eq 0 ]]; then
    log "available backups in pgbackups volume:"
    docker exec "$container" bash -c "ls -lh ${volume_path} | grep hyperion- || echo '(none)'"
    echo ""
    echo "  scripts/restore.sh --latest          # restore most recent"
    echo "  scripts/restore.sh <filename>        # restore specific backup"
    exit 0
fi

# --- Pick target ---
if [[ "${1:-}" == "--latest" ]]; then
    target="$(docker exec "$container" bash -c "ls -1t ${volume_path}/hyperion-*.sql.gz 2>/dev/null | head -n1")"
    if [[ -z "$target" ]]; then
        err "no backups found in $volume_path"
    fi
    log "latest: $target"
else
    candidate="$1"
    if [[ "$candidate" != /* ]]; then
        candidate="${volume_path}/${candidate}"
    fi
    if ! docker exec "$container" test -f "$candidate"; then
        err "backup file not found in volume: $candidate"
    fi
    target="$candidate"
fi

# --- Safety: refuse if DB has data, unless FORCE=1 ---
if [[ "${FORCE:-0}" != "1" ]]; then
    row_count="$(docker exec "$container" bash -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT COUNT(*) FROM pg_tables WHERE schemaname='"'"'public'"'"';"' 2>/dev/null || echo 0)"
    if [[ "${row_count:-0}" -gt 0 ]]; then
        echo "restore error: database has ${row_count} tables in the public schema." >&2
        echo "restore error: this script refuses to overwrite a non-empty database." >&2
        echo "restore error: to override, re-run with: FORCE=1 scripts/restore.sh $*" >&2
        exit 1
    fi
fi

log "restoring from $target..."
docker exec \
    -e BACKUP_FILE="$target" \
    "$container" \
    bash -c 'gunzip -c "$BACKUP_FILE" | psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'

log "done."
