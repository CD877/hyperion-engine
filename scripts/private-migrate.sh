#!/usr/bin/env bash
# Explicit one-shot migration. Stop API/worker and back up before schema changes.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/private-common.sh"
private_config
"${HYPERION_PYTHON:-python}" "$root/scripts/private-config-check.py" "$PRIVATE_ENV_FILE"
running="$("${compose[@]}" ps --status running --services)"
if printf '%s\n' "$running" | grep -Eq '^(api|worker)$'; then
  private_error "stop API and worker before explicit migration"
fi
"${compose[@]}" up -d --wait --wait-timeout 90 postgres redis
"${compose[@]}" run --rm --no-deps migrate upgrade head
