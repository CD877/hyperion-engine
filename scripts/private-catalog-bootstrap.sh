#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
: "${PRIVATE_CATALOG_MANIFEST:?explicit protected manifest required}"
: "${PRIVATE_CATALOG_FILE:?explicit catalog-only JSONL required}"
: "${PRIVATE_CATALOG_MANIFEST_SHA256:?verified manifest digest required}"
exec "${HYPERION_PYTHON:-python}" "$root/scripts/private_catalog_operator.py" --manifest "$PRIVATE_CATALOG_MANIFEST" --catalog "$PRIVATE_CATALOG_FILE" --manifest-sha256 "$PRIVATE_CATALOG_MANIFEST_SHA256"
