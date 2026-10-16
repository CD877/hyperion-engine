#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec "${HYPERION_PYTHON:-python}" "$root/scripts/restore_drill.py" "$@"
