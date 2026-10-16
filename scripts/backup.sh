#!/usr/bin/env bash
# Local archive only; encrypted off-host copies require a separate operator procedure.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/archive-common.sh"
parse_archive_args "$@"
identify_archive_target
(( dry_run == 0 )) || exit 0
filename="${filename:-hyperion-$(date -u +%Y%m%dT%H%M%SZ).sql.gz}"
validate_filename "$filename"
docker exec -e BACKUP_FILE="/backups/$filename" -e TARGET_DB="$database" -e TARGET_USER="$dbuser" "$container" bash -euo pipefail -c '
  [[ -d /backups && ! -L /backups ]]
  [[ ! -e "$BACKUP_FILE" && ! -L "$BACKUP_FILE" ]]
  [[ ! -e "$BACKUP_FILE.partial" && ! -L "$BACKUP_FILE.partial" ]]
  umask 077
  partial="$(mktemp "$BACKUP_FILE.partial.XXXXXX")"
  trap '\''rm -f -- "$partial"'\'' EXIT
  pg_dump -U "$TARGET_USER" -d "$TARGET_DB" --clean --if-exists --no-owner --no-acl | gzip -9 > "$partial"
  gzip -t "$partial"
  # Same-volume hard-link publication is atomic and refuses a concurrent winner.
  ln -- "$partial" "$BACKUP_FILE"
  rm -- "$partial"
  trap - EXIT
  sha256sum "$BACKUP_FILE"
  wc -c < "$BACKUP_FILE"
'
printf 'backup: PASS /backups/%s\n' "$filename"
