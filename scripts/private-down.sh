#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/private-common.sh"
private_config
# Keep all data volumes; no -v, orphan cleanup, prune or migration.
"${compose[@]}" stop --timeout 150 worker api web
"${compose[@]}" down --timeout 30
