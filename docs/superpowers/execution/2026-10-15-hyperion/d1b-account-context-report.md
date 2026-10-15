# D1b account-context producer prefix

Base: 236e6c3339b59a79de40a82456df12bf041b20bf. Prefix commit: see this report's containing commit (exact HEAD reported to coordinator).
Scope: auth/deps.py captured assertion checks plus strict dependencies; typed PrivateAccessError canonical examples; focused real HTTP/SQL tests; coordinator A10 contract/review copied unchanged. Worker/catalog/profile/callback implementation is deliberately outside this prefix.

Helpers: require_session and optional_session validate any supplied X-Account-Incarnation after real server-session validation. require_account_context requires it; require_private_csrf composes strict context then token. Header is assertion only, never an identity selector. Missing/malformed strict assertion returns 400/account_context_required; valid mismatch 409/account_context_changed with no generation in response; strict token mismatch 403/csrf_failed. /api/csrf inherits supplied-context validation from require_session. Missing legacy assertion remains temporary compatibility as ruled in account-context-contract.md.

Validation used selected durable-sync source (explicit PYTHONPATH, verified hyperion.__file__) with the existing locked interpreter, own guarded disposable project hyperion-test-bedd90c3154b. No Steam calls or live database operations.
- pytest tests/data/test_account_context.py tests/data/test_producer_contracts.py tests/data/test_identity_contract.py -q: 28 passed.
- mypy src/hyperion/auth/deps.py src/hyperion/private_api_contract.py --follow-imports=silent: success, 2 files.
- ruff check same source files plus test_account_context.py: pass.
- ruff format --check same files: pass, 3 formatted.
- Earlier real /sync regression observed RED404 before strict route/guard wiring; subsequent strict route GREEN1 (not part of this prefix).
- Self-review: dependency order is session then optional/strict assertion then CSRF; no domain call before these dependencies. Tested overlapping user-preference revision1, malformed/missing context, bad/valid B CSRF with A assertion, CSRF fetch, rotated session, same-Steam new incarnation.

New route owners must use strict dependencies. Legacy headerless callers are not claimed account-intent safe. Full D1b remains in progress, including final R1 adoption and integrated service evidence.
