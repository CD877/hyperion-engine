#!/usr/bin/env bash
# stdout is ONLY the generated env-file path; diagnostics go to stderr.
set -euo pipefail
umask 077
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export HYPERION_TEST_RUN_ID="$(openssl rand -hex 6)"
export HYPERION_TEST_PROJECT="hyperion-test-$HYPERION_TEST_RUN_ID"
export HYPERION_TEST_SENTINEL=disposable
export HYPERION_TEST_DB_USER="ht_$HYPERION_TEST_RUN_ID"
export HYPERION_TEST_DB_PASSWORD="$(openssl rand -hex 24)"
export HYPERION_TEST_REDIS_PASSWORD="$(openssl rand -hex 24)"
[[ "$HYPERION_TEST_RUN_ID" =~ ^[0-9a-f]{12}$ && "$HYPERION_TEST_DB_PASSWORD" =~ ^[0-9a-f]{48}$ && "$HYPERION_TEST_REDIS_PASSWORD" =~ ^[0-9a-f]{48}$ ]] || { echo "Random generation failed" >&2; exit 1; }
state="$(mktemp "${TMPDIR:-/tmp}/hyperion-test-$HYPERION_TEST_RUN_ID.XXXXXX.env")"
write_env() {
  local key
  : > "$state"
  for key in HYPERION_TEST_RUN_ID HYPERION_TEST_PROJECT HYPERION_TEST_SENTINEL \
      HYPERION_TEST_DB_USER HYPERION_TEST_DB_PASSWORD HYPERION_TEST_REDIS_PASSWORD \
      TEST_DATABASE_URL DATABASE_URL TEST_REDIS_URL REDIS_URL; do
    if [[ -v "$key" ]]; then printf "export %s='%s'\n" "$key" "${!key}" >> "$state"; fi
  done
}
# Ignore any inherited app URLs until this run's ports are discovered.
unset TEST_DATABASE_URL DATABASE_URL TEST_REDIS_URL REDIS_URL
write_env
printf 'D0 generated run=%s state=%s\n' "$HYPERION_TEST_RUN_ID" "$state" >&2
compose=(docker compose --env-file "$state" -p "$HYPERION_TEST_PROJECT" -f "$root/infra/docker-compose.test-data.yml")
containers="$(docker ps -aq --filter "label=com.docker.compose.project=$HYPERION_TEST_PROJECT")" || {
  echo "Refusing provisioning: container enumeration failed" >&2; exit 1;
}
networks="$(docker network ls -q --filter "label=com.docker.compose.project=$HYPERION_TEST_PROJECT")" || {
  echo "Refusing provisioning: network enumeration failed" >&2; exit 1;
}
if [[ -n "$containers" || -n "$networks" ]]; then
  echo "Generated project already exists; refusing reuse: $HYPERION_TEST_PROJECT" >&2
  exit 1
fi
cleanup_failed() {
  local status=$?
  if (( status != 0 )); then
    echo "Provisioning failed; cleaning exact project using $state" >&2
    bash "$root/scripts/test-data-down.sh" "$state" >&2 || true
  fi
}
trap cleanup_failed EXIT
"${compose[@]}" up -d --wait --wait-timeout 90 >&2
actual_db="$("${compose[@]}" exec -T postgres psql -U "$HYPERION_TEST_DB_USER" -d "hyperion_test_$HYPERION_TEST_RUN_ID" -Atc "SELECT current_database()")"
[[ "$actual_db" == "hyperion_test_$HYPERION_TEST_RUN_ID" ]] || { echo "Database identity mismatch" >&2; exit 1; }
"${compose[@]}" exec -T postgres psql -U "$HYPERION_TEST_DB_USER" -d "hyperion_test_$HYPERION_TEST_RUN_ID" \
  -v ON_ERROR_STOP=1 -c "ALTER DATABASE hyperion_test_$HYPERION_TEST_RUN_ID SET hyperion.test_run_id = '$HYPERION_TEST_RUN_ID';
ALTER DATABASE hyperion_test_$HYPERION_TEST_RUN_ID SET hyperion.test_project = '$HYPERION_TEST_PROJECT';
ALTER DATABASE hyperion_test_$HYPERION_TEST_RUN_ID SET hyperion.test_sentinel = 'disposable';
CREATE EXTENSION IF NOT EXISTS vector;" >&2
pg_binding="$("${compose[@]}" port postgres 5432)"
redis_binding="$("${compose[@]}" port redis 6379)"
[[ "$pg_binding" =~ ^127\.0\.0\.1:([0-9]+)$ ]] || { echo "Unsafe Postgres binding" >&2; exit 1; }
pg_port="${BASH_REMATCH[1]}"
[[ "$pg_port" != 5432 ]] || { echo "Refusing default Postgres port" >&2; exit 1; }
[[ "$redis_binding" =~ ^127\.0\.0\.1:([0-9]+)$ ]] || { echo "Unsafe Redis binding" >&2; exit 1; }
redis_port="${BASH_REMATCH[1]}"
export TEST_DATABASE_URL="postgresql+asyncpg://$HYPERION_TEST_DB_USER:$HYPERION_TEST_DB_PASSWORD@127.0.0.1:$pg_port/hyperion_test_$HYPERION_TEST_RUN_ID"
export DATABASE_URL="$TEST_DATABASE_URL"
export TEST_REDIS_URL="redis://:$HYPERION_TEST_REDIS_PASSWORD@127.0.0.1:$redis_port/0"
export REDIS_URL="$TEST_REDIS_URL"
write_env
trap - EXIT
printf '%s\n' "$state"
