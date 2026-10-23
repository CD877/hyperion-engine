> Moved from the repository root on 2026-10-22. This is the internal build-status page for the private validation release, written in the project's gate vocabulary (M2, Q2, R6). The public-facing overview is now [`README.md`](../README.md) at the root.

# Hyperion

Hyperion helps choose from Steam history and explicit preferences. The default
scope is **My library**; **Discover** and **Either** are deliberate choices.
Recommendations contain dated evidence, stated limitations and user corrections.
Imported playtime and achievement unlocks do not establish session duration,
enjoyment, difficulty preference or recommendation success. Completion is claimed
only from a cited record: an unlock whose own text says the game was finished, the
platinum trophy, or a complete unlock set.

This is a **private Steam-first validation build**. M2 technical acceptance is
pending final source-scoped runtime and genuine Steam operator evidence. M3
personal efficacy, M4 friend transfer and public readiness remain unassessed.
Engineering tests and synthetic browser journeys establish capability, not human
outcomes. See [release checklist](releases/private-release-checklist.md),
[product gates](PM_BRIEF.md) and [security posture](SECURITY.md).

## Architecture

FastAPI/SQLAlchemy async, PostgreSQL 16 with pgvector, Redis, a verified local
384-dimensional MiniLM encoder, and Next.js 15/React 19/Tailwind. The API and durable
sync worker share the existing datastores; there is no additional broker.
The canonical pipeline captures versioned profile/preferences/state/membership,
retrieves and ranks candidates once, generates factual reasons and persists an
immutable saved run. All recommendation surfaces project that output. Current
and history reads do not rebuild profiles. See [CLAUDE.md](../CLAUDE.md) for current
producer boundaries and [contracts index](superpowers/execution/2026-10-15-hyperion/contracts-index.md).

## Development

Use Python 3.12, uv, pnpm 9.15.9 and the existing frozen lockfiles. The selected
private runtime Node version and immutable image tuple belong to the accepted Q2
report; do not infer them from development tooling. Docker Desktop supplies local
datastores. `just`, sops, age and Gitleaks support the existing development secret
workflow in [docs/secrets.md](secrets.md).

From the explicitly selected development checkout:

```bash
just bootstrap
cd backend
uv sync --frozen
# Configure the selected disposable/development environment first.
uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload
```

In another terminal, `cd frontend`, `pnpm install --frozen-lockfile`, then `pnpm dev`.
Migrations are explicit (`just migrate`), never startup work. New private startup
also requires two correctly initialized, protected erasure journals outside the
database restore set; follow [data lifecycle](runbooks/private-data-lifecycle.md).
Do not run bootstrap/development commands against a packaged operator environment
or attach tests to the original database.

Backend checks are pytest, ruff check/format and mypy. Frontend checks are
`pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check` and `pnpm build`.
SQL/browser tests require the guarded disposable environment described in
[disposable-test-data.md](runbooks/disposable-test-data.md); infrastructure
failures are errors. Browser mock-provider proof is separately identified from
real Steam authentication. No remote CI execution or push is implied by a local
check. A hook that skips missing Gitleaks is not a secret-scan result.

## Private operation and evidence

Use the accepted [private operations runbook](private-operations.md) and
[prepared operator proof](releases/private-operator-proof.md), with exact
runtime/config/schema/model
identities selected by Q2. Source preparation alone does not certify deployed
binding, Redis authentication, cookie/origin settings, secret rotation, worker
recovery or backup restore. Q3 must consume accepted source-scoped proofs and
complete the genuine origin → Steam → session → sync → correction → decision →
intent → logout journey before M2 can pass.

`GET /me/export` streams a complete owner-scoped JSON export, including referenced
public feature blobs once. `DELETE /me` requires captured account context and CSRF;
acknowledged erasure is backed by two durable generation journals. Offline backups
expire separately. Restoration stays quarantined until the latest journals are
verified and reconciled; never reset journals to recover availability. Follow
[data lifecycle](runbooks/private-data-lifecycle.md) and
[sync worker](runbooks/private-sync-worker.md). Keep completed exports and
study records outside Git. Never remove operator volumes as a routine reset.

After evidence is accepted, run:

```bash
python scripts/release-report.py --input <sanitized-evidence.json> \
  --output docs/releases/reports/<UTC-date>-<revision>.json
```

The version 1 schema/evaluator validates supplied evidence and never fills missing
proofs with passes. It creates a new report exclusively; prior reports are
immutable evidence. See the checklist for input fields and gate semantics.
No final-ready report is supplied by the deterministic implementation prefix.

The blank [private study](releases/private-study.md) is handed to R6c for
prospective collection and day-14 review. Intent, clicks and counter deltas are
not successful user outcomes. JSON owner export is already separate from optional
post-core private PNG export (U5). Public sharing/OG routes require explicit
artifact consent, revocation, authorization and a separate privacy/security
review. Public deployment, payments, invitations and automations remain separately
scoped decisions.

## Repository conventions

`.gitattributes` normalizes LF; `.editorconfig` specifies UTF-8 and indentation.
Use pathlib/Node path utilities for filesystem paths. Preserve the original
baseline and private captures. Current task evidence is versioned under
`docs/superpowers/execution/2026-10-15-hyperion/`; older reports retain their exact
source and data scope, never a certificate for later code.
