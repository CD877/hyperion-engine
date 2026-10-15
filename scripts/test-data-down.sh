#!/usr/bin/env bash
# Read only generated allowlisted assignments; never execute an input env file.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
state="${1:?Usage: test-data-down.sh GENERATED_ENV_FILE}"
[[ -f "$state" ]] || { echo "Missing generated env file" >&2; exit 1; }
unset HYPERION_TEST_RUN_ID HYPERION_TEST_PROJECT HYPERION_TEST_SENTINEL HYPERION_TEST_DB_USER HYPERION_TEST_DB_PASSWORD HYPERION_TEST_REDIS_PASSWORD TEST_DATABASE_URL DATABASE_URL TEST_REDIS_URL REDIS_URL
while IFS= read -r line || [[ -n "$line" ]]; do
  if [[ "$line" =~ ^export\ ([A-Z_]+)=\'([a-zA-Z0-9_:/+.@-]*)\'$ ]]; then
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    case "$key" in
      HYPERION_TEST_RUN_ID|HYPERION_TEST_PROJECT|HYPERION_TEST_SENTINEL|HYPERION_TEST_DB_USER|HYPERION_TEST_DB_PASSWORD|HYPERION_TEST_REDIS_PASSWORD|TEST_DATABASE_URL|DATABASE_URL|TEST_REDIS_URL|REDIS_URL)
        export "$key=$value" ;;
      *) echo "Unknown state field" >&2; exit 1 ;;
    esac
  else
    echo "Invalid generated state syntax" >&2; exit 1
  fi
done < "$state"
[[ "${HYPERION_TEST_RUN_ID:-}" =~ ^[0-9a-f]{12}$ \
   && "${HYPERION_TEST_PROJECT:-}" == "hyperion-test-$HYPERION_TEST_RUN_ID" \
   && "${HYPERION_TEST_SENTINEL:-}" == disposable \
   && "${HYPERION_TEST_DB_USER:-}" == "ht_$HYPERION_TEST_RUN_ID" ]] || {
  echo "Refusing cleanup: mismatched test identity" >&2; exit 1;
}
project="$HYPERION_TEST_PROJECT"
# Verify all resources before removing any. No broad prune, orphan removal or shared volumes.
containers="$(docker ps -aq --filter "label=com.docker.compose.project=$project")"
for id in $containers; do
  identity="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "io.hyperion.test.run"}} {{index .Config.Labels "io.hyperion.test.sentinel"}} {{index .Config.Labels "com.docker.compose.service"}}' "$id")"
  [[ "$identity" == "$project $HYPERION_TEST_RUN_ID disposable postgres" \
     || "$identity" == "$project $HYPERION_TEST_RUN_ID disposable redis" ]] || {
    echo "Refusing cleanup: container identity mismatch" >&2; exit 1;
  }
done
networks="$(docker network ls -q --filter "label=com.docker.compose.project=$project")" || {
  echo "Refusing cleanup: network enumeration failed" >&2; exit 1;
}
for id in $networks; do
  identity="$(docker network inspect --format '{{index .Labels "com.docker.compose.project"}} {{index .Labels "io.hyperion.test.run"}} {{index .Labels "io.hyperion.test.sentinel"}}' "$id")"
  [[ "$identity" == "$project $HYPERION_TEST_RUN_ID disposable" ]] || {
    echo "Refusing cleanup: network identity mismatch" >&2; exit 1;
  }
done
volumes="$(docker volume ls -q --filter "label=com.docker.compose.project=$project")" || {
  echo "Refusing cleanup: volume enumeration failed" >&2; exit 1;
}
[[ -z "$volumes" ]] || {
  echo "Refusing unexpected project volumes" >&2; exit 1;
}
docker compose --env-file "$state" -p "$project" -f "$root/infra/docker-compose.test-data.yml" down --timeout 10
rm -- "$state"
