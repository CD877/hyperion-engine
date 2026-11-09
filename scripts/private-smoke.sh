#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/private-common.sh"
private_config
"${compose[@]}" exec -T api python /opt/hyperion/private_preflight.py --check
api="$(private_value PRIVATE_API_URL)"
curl --fail --silent --show-error "$api/healthz" >/dev/null
curl --fail --silent --show-error "$api/readyz" >/dev/null
# Optional protected cookie file: GET only, no provider sync or recommendation generation.
if [[ -n "${PRIVATE_COOKIE_FILE:-}" ]]; then
  [[ -f "$PRIVATE_COOKIE_FILE" && "${PRIVATE_ACCOUNT_INCARNATION:-}" =~ ^[0-9a-f-]{36}$ ]] || private_error "explicit cookie/context required"
  for route in sync/status recommend/runs/current; do
    status="$(curl --silent --show-error -o /dev/null -w '%{http_code}' --cookie "$PRIVATE_COOKIE_FILE" -H "X-Account-Incarnation: $PRIVATE_ACCOUNT_INCARNATION" "$api/$route")"
    [[ "$status" == 200 || ( "$route" == recommend/runs/current && "$status" == 404 ) ]] || private_error "authenticated availability check failed"
  done
fi
"${compose[@]}" ps --status running --services | grep -qx worker
"${compose[@]}" exec -T web sh -s -- /opt/hyperion/frontend/.next "$api" < "$root/scripts/private-web-origin-check.sh"
printf 'private_smoke: PASS readiness/worker; authenticated retrieval checked only when configured\n'
