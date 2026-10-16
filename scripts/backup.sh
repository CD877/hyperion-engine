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
  set -o noclobber
  trap '\''rm -f -- "$BACKUP_FILE.partial"'\'' EXIT
  pg_dump -U "$TARGET_USER" -d "$TARGET_DB" --clean --if-exists --no-owner --no-acl | gzip -9 > "$BACKUP_FILE.partial"
  gzip -t "$BACKUP_FILE.partial"
  mv -- "$BACKUP_FILE.partial" "$BACKUP_FILE"
  trap - EXIT
  sha256sum "$BACKUP_FILE"
  wc -c < "$BACKUP_FILE"
'
printf 'backup: PASS /backups/%s\n' "$filename"
