#!/usr/bin/env bash
# Never use FORCE=1. A nonempty target needs its full explicit identity.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/archive-common.sh"
parse_archive_args "$@"
identify_archive_target
(( dry_run == 0 )) || exit 0
if (( latest )); then
  [[ -z "$filename" ]] || archive_error "--latest cannot be combined with a filename"
  filename="$(docker exec "$container" bash -euo pipefail -c 'find /backups -maxdepth 1 -type f -name "hyperion-*.sql.gz" -printf "%f\n" | sort -r | head -n 1')"
  [[ -n "$filename" ]] || archive_error "no matching archive for --latest"
fi
if [[ -z "$filename" ]]; then
  docker exec "$container" find /backups -maxdepth 1 -type f -name '*.sql.gz' -printf '%f\n'
  exit 0
fi
validate_filename "$filename"
# Validate full gzip before touching SQL; the restore pipeline is also fail-closed.
docker exec -e BACKUP_FILE="/backups/$filename" "$container" bash -euo pipefail -c 'test -d /backups && test ! -L /backups && test -f "$BACKUP_FILE" && test ! -L "$BACKUP_FILE" && gzip -t "$BACKUP_FILE"'
tables="$(docker exec -e TARGET_DB="$database" -e TARGET_USER="$dbuser" "$container" bash -euo pipefail -c 'psql -X -U "$TARGET_USER" -d "$TARGET_DB" -v ON_ERROR_STOP=1 -Atc "SELECT count(*) FROM pg_tables WHERE schemaname = '\''public'\''"')"
[[ "$tables" =~ ^[0-9]+$ ]] || archive_error "table check failed"
if (( tables > 0 )); then
  [[ "$confirmation" == "$project/$container/$database" ]] || archive_error "nonempty target requires --confirm-nonempty $project/$container/$database"
fi
docker exec -e BACKUP_FILE="/backups/$filename" -e TARGET_DB="$database" -e TARGET_USER="$dbuser" "$container" bash -euo pipefail -c 'gunzip -c "$BACKUP_FILE" | psql -X -U "$TARGET_USER" -d "$TARGET_DB" --single-transaction -v ON_ERROR_STOP=1'
printf 'restore: PASS database=%s archive=%s (journal reconciliation still required before admission)\n' "$database" "$filename"
