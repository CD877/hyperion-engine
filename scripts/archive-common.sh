#!/usr/bin/env bash
set -euo pipefail
# Docker exec arguments are container paths; Git Bash must not rewrite them.
export MSYS_NO_PATHCONV=1
container=hyperion-postgres
database=""
dbuser=""
project=hyperion
filename=""
confirmation=""
dry_run=0
latest=0
archive_error() { printf 'archive: %s\n' "$*" >&2; exit 1; }
parse_archive_args() {
  while (( $# )); do
    case "$1" in
      --container) container="${2:?}"; shift 2 ;;
      --database) database="${2:?}"; shift 2 ;;
      --user) dbuser="${2:?}"; shift 2 ;;
      --project) project="${2:?}"; shift 2 ;;
      --file) filename="${2:?}"; shift 2 ;;
      --confirm-nonempty) confirmation="${2:?}"; shift 2 ;;
      --dry-run) dry_run=1; shift ;;
      --latest) latest=1; shift ;;
      -*) archive_error "unknown argument" ;;
      *) [[ -z "$filename" ]] || archive_error "one archive filename required"; filename="$1"; shift ;;
    esac
  done
  [[ "$container" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ && "$project" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || archive_error "invalid target identifier"
  [[ -z "$database" || "$database" =~ ^[a-zA-Z0-9_]+$ ]] || archive_error "invalid database"
  [[ -z "$dbuser" || "$dbuser" =~ ^[a-zA-Z0-9_]+$ ]] || archive_error "invalid database role"
  [[ -z "${FORCE:-}" ]] || archive_error "FORCE is unsupported; use exact target confirmation"
  if [[ -n "$filename" ]]; then validate_filename "$filename"; fi
}
validate_filename() {
  [[ "$1" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*\.sql\.gz$ && "$1" != *..* ]] || archive_error "archive must be a basename within /backups"
}
identify_archive_target() {
  local actual
  actual="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}} {{.State.Running}}' "$container")"
  [[ "$actual" == "$project postgres true" ]] || archive_error "container project/service/running identity mismatch"
  # SQL errors remain errors. Never infer a failed check means an empty database.
  observed="$(docker exec -e TARGET_DB="$database" -e TARGET_USER="$dbuser" "$container" bash -euo pipefail -c 'psql -X -U "${TARGET_USER:-$POSTGRES_USER}" -d "${TARGET_DB:-$POSTGRES_DB}" -v ON_ERROR_STOP=1 -Atc "SELECT current_database(), current_user"')"
  [[ "$observed" =~ ^([a-zA-Z0-9_]+)\|([a-zA-Z0-9_]+)$ ]] || archive_error "connected SQL identity unavailable"
  [[ -z "$database" || "$database" == "${BASH_REMATCH[1]}" ]] || archive_error "database identity mismatch"
  [[ -z "$dbuser" || "$dbuser" == "${BASH_REMATCH[2]}" ]] || archive_error "role identity mismatch"
  database="${BASH_REMATCH[1]}"
  dbuser="${BASH_REMATCH[2]}"
  printf 'archive target: project=%s container=%s database=%s user=%s\n' "$project" "$container" "$database" "$dbuser"
}
