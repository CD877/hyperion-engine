#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${HYPERION_PYTHON:-python}"
"$python" "$root/scripts/tests/test_private_package.py"
testdir="$(mktemp -d)"
trap 'rm -f -- "$testdir/synthetic.env"; rmdir -- "$testdir"' EXIT
cat > "$testdir/synthetic.env" <<'ENV'
POSTGRES_USER=synthetic_private
POSTGRES_PASSWORD=synthetic-only-not-real-credential
POSTGRES_DB=synthetic_private
REDIS_PASSWORD=synthetic-only-not-real-credential
PRIVATE_PROJECT=hyperion-private-000000000001
PRIVATE_REVISION=0000000000000000000000000000000000000001
PRIVATE_POSTGRES_IMAGE=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
PRIVATE_REDIS_IMAGE=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
PRIVATE_BACKEND_IMAGE=hyperion-backend:synthetic
PRIVATE_WEB_IMAGE=hyperion-web:synthetic
PRIVATE_MODEL_CONTEXT=../.cache/synthetic-model-context
PRIVATE_RUNTIME_ENV=../.cache/synthetic-runtime.env
PRIVATE_JOURNAL_PRIMARY=../.cache/synthetic-primary
PRIVATE_JOURNAL_RECOVERY=../.cache/synthetic-recovery
ENV
docker compose --env-file "$testdir/synthetic.env" -p hyperion-private-000000000001 -f "$root/infra/docker-compose.yml" -f "$root/infra/docker-compose.private.yml" --profile ops config --format json | "$python" "$root/scripts/tests/assert_private_config.py"
for context in backend frontend; do
  grep -qx '\*\*' "$root/$context/.dockerignore"
  if grep -Eq '^!.*(\.env|\.git|backups|logs|\.cache)' "$root/$context/.dockerignore"; then exit 1; fi
done
grep -qx 'src/test-fixtures/' "$root/frontend/.dockerignore"
grep -qx 'src/\*\*/\*.test.tsx' "$root/frontend/.dockerignore"
"$python" "$root/scripts/tests/test_build_contexts.py"
printf 'private_package: PASS config/negative-fixtures/context-allowlists\n'
