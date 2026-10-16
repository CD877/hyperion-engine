#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/private-common.sh"
private_config
# No implicit install, journal initialization or migration.
"${HYPERION_PYTHON:-python}" "$root/scripts/private-config-check.py" "$PRIVATE_ENV_FILE"
for key in PRIVATE_BACKEND_IMAGE PRIVATE_WEB_IMAGE; do
  image="$(private_value "$key")"
  actual="$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")"
  [[ "$actual" == "$revision" ]] || private_error "image revision mismatch: $key"
done
for family in postgres redis; do
  key="PRIVATE_${family^^}_IMAGE"
  image="$(private_value "$key")"
  actual="$(docker image inspect --format '{{index .Config.Labels "io.hyperion.datastore.family"}}' "$image")"
  expected=postgres16; [[ "$family" != redis ]] || expected=redis7.4
  [[ "$actual" == "$expected" ]] || private_error "patched datastore image family mismatch: $family"
done
"${compose[@]}" --profile ops config --format json | "${HYPERION_PYTHON:-python}" "$root/scripts/tests/assert_private_config.py"
"${compose[@]}" up -d --wait --wait-timeout 90 postgres redis
if ! "${compose[@]}" run --rm --no-deps --entrypoint python api /opt/hyperion/private_preflight.py --check; then
  printf 'private: preflight failed; migrations are explicit: PRIVATE_ENV_FILE=%q bash scripts/private-migrate.sh\n' "$PRIVATE_ENV_FILE" >&2
  exit 1
fi
"${compose[@]}" up -d --wait --wait-timeout 180 api worker web
printf 'private: API http://127.0.0.1:%s Web http://127.0.0.1:%s\n' "$(private_value PRIVATE_API_PORT)" "$(private_value PRIVATE_WEB_PORT)"
