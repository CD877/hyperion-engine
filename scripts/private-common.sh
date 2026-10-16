#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
# Normalize host paths explicitly before suppressing MSYS rewriting of container paths.
if command -v cygpath >/dev/null 2>&1; then
  root="$(cygpath -m "$root")"
  if [[ -n "${PRIVATE_ENV_FILE:-}" ]]; then PRIVATE_ENV_FILE="$(cygpath -m "$PRIVATE_ENV_FILE")"; fi
fi
export MSYS_NO_PATHCONV=1
private_error() { printf 'private: %s\n' "$*" >&2; exit 1; }
private_value() {
  "${HYPERION_PYTHON:-python}" -c 'from pathlib import Path; import sys; lines=Path(sys.argv[1]).read_text().splitlines(); values=dict(line.split("=",1) for line in lines if line and not line.startswith("#")); print(values.get(sys.argv[2],""))' "$PRIVATE_ENV_FILE" "$1"
}
private_config() {
  : "${PRIVATE_ENV_FILE:?set PRIVATE_ENV_FILE to a protected explicit Compose env file}"
  [[ -f "$PRIVATE_ENV_FILE" ]] || private_error "missing explicit environment file"
  project="$(private_value PRIVATE_PROJECT)"
  revision="$(private_value PRIVATE_REVISION)"
  [[ "$project" =~ ^hyperion-private-[0-9a-f]{12}$ && "$revision" =~ ^[0-9a-f]{40}$ ]] || private_error "invalid explicit private project/revision"
  compose=(docker compose --env-file "$PRIVATE_ENV_FILE" -p "$project" -f "$root/infra/docker-compose.yml" -f "$root/infra/docker-compose.private.yml")
}
