#!/usr/bin/env bash
# Own generated D0 only; this prefix tests real auth/account intent with a mock provider.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root/backend"
if [[ -n "${HYPERION_E2E_PYTHON:-}" ]]; then
  export PYTHONPATH="$root/backend/src:$root/backend"
  # Windows Python requires native paths rather than a POSIX colon path list.
  if [[ "${OS:-}" == Windows_NT ]]; then
    export PYTHONPATH="$(cygpath -w "$root/backend/src");$(cygpath -w "$root/backend")"
  fi
  exec "$HYPERION_E2E_PYTHON" -m tests.e2e_runner "$@"
fi
exec uv run --frozen python -m tests.e2e_runner "$@"
