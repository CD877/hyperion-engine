#!/bin/sh
# usage: private-web-origin-check.sh <next-dir> <api-origin>
# Fails unless the built web bundle embeds the configured API origin and no other local API origin.
set -eu
dir="$1"; want="$2"
[ -d "$dir" ] || { echo "web_origin_check: FAIL bundle dir missing" >&2; exit 1; }
grep -rIqF --exclude-dir=cache -- "$want" "$dir" || { echo "web_origin_check: FAIL configured API origin not in bundle" >&2; exit 1; }
other="$(grep -rIhoE --exclude-dir=cache 'http://(localhost|127\.0\.0\.1|\[::1\]):[0-9]+' "$dir" | sort -u | grep -vxF -- "$want" | grep -v ':3000$' || true)"
[ -z "$other" ] || { echo "web_origin_check: FAIL bundle embeds different local origin(s): $other" >&2; exit 1; }
echo "web_origin_check: PASS bundle API origin matches"
