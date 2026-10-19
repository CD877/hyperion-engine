#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/private-common.sh"
private_config
# No implicit install, journal initialization or migration.
"${HYPERION_PYTHON:-python}" "$root/scripts/private-config-check.py" "$PRIVATE_ENV_FILE"
"${compose[@]}" up -d --wait --wait-timeout 90 postgres redis
if ! "${compose[@]}" run --rm --no-deps --entrypoint python api /opt/hyperion/private_preflight.py --check; then
  printf 'private: preflight failed; migrations are explicit: PRIVATE_ENV_FILE=%q bash scripts/private-migrate.sh\n' "$PRIVATE_ENV_FILE" >&2
  exit 1
fi
"${compose[@]}" up -d --wait --wait-timeout 180 api worker web
bind="$(private_value PRIVATE_BIND_HOST)"
printf 'private: API http://%s:%s Web http://%s:%s\n' "$bind" "$(private_value PRIVATE_API_PORT)" "$bind" "$(private_value PRIVATE_WEB_PORT)"
