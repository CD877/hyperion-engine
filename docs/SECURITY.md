# Hyperion — security posture

Reconciled 16 October 2026 against selected source
`93c8bc2d29a98d53e585d2f65a60f637e0f50b64` for the Q3 deterministic prefix.
Accepted Q2 source was subsequently merged from 82b82fb5444f1b77bb789650b38c867bd32d0c95;
its historical image tuple remains distinct from a final common-source runtime.
Accepted P1 implementation is included through adbd17e32ee676b92b4218c04654ebee6e59c42f;
its final measured HTTP acceptance and final common-source/runtime proof are pending.
An implemented defense with a test path is not a final passing-suite/deployment
claim. Accepted producer/runtime/operator evidence remains required. Historical
reports retain their exact source, failures and limits.

## 1. Scope and authority

This inventory distinguishes implemented source defenses, missing blockers and
explicitly deferred surfaces. Approved A1–A10 amendments and coordinator rulings
are binding. Documenting absence never accepts a risk or waives its gate. When
code/prose disagree, correct the claim and fix the defense before its stage opens;
prose cannot provide security. No public ingress/signup, payments, marketing email,
B2B export or public sharing is enabled by a private release. M2 technical, M3
personal efficacy and M4 transfer are separate; public additionally requires §7
and discovery evidence. Public readiness is informational, not deployment authority.

## 2. Selected private perimeter

The initial selected runtime is private **loopback**. Q2 owns exact Compose project,
protected config, immutable app/datastore images, schema, model and journal mounts.
Q3 consumes accepted evidence and inspects actual reachability read-only. Source
alone proves no Hetzner/Tailnet/TLS/firewall deployment or secret rotation.

Preserved `infra/docker-compose.yml` publishes no datastore ports, pins digests,
requires Redis authentication and rotates Docker logs10 MiB × 3/service. Its bridge is
not declared internal:true; do not claim stronger network isolation. Development
override publishes 127.0.0.1:5432/6379 and must not merge implicitly into deployment.
Q2's private overlay is assessed separately; original pins and dependency-only
images do not certify it. Do not change original/baseline/D0 resources.

Before M2, prove expected local/Tailnet web/API reachability, no public API/datastore
ports, Redis unauthenticated refusal plus protected authenticated success, readiness,
origin/CORS/cookies and rotation from examples. Never use command-line passwords.
An explicit home-LAN opt-in exists (`PRIVATE_BIND_HOST`, `docs/runbooks/lan-access.md`):
one private IPv4 bind for the web/API ports, plain HTTP, validator-enforced URL
consistency, loopback by default; it is not a public perimeter and keeps every §7 gate.
Tailnet access, if later chosen, needs ACL/reachability/TLS qualification. A private
perimeter does not eliminate local abuse, XSS, CSRF, cross-user or supply-chain risk.
Single-host local HTTP loopback is an explicit private qualification, not host-loss
recovery. Two paths alone do not prove independent recoverability. Private p95 is
not the public 10× load/isolation test. None of these limits relaxes §7.

## 3. Trust boundaries

Browser→Next.js/FastAPI carries opaque cookie, captured account assertion and CSRF.
Redis session plus existing SQL incarnation chooses identity; headers never do.
API/worker→datastores/journals requires protected selected config/mounts.
Browser→Steam→callback stays untrusted until nonce and Steam verification.
Worker→Steam data imports use shared provider admission and bounded checkpoints.
Immutable public catalog blobs are distinct from private profile/run traces and
provider secrets; cached public metadata is not fresh private membership evidence.

## 4. Defense inventory

### 4.1 Steam OpenID forgery, replay and login CSRF

**Implemented + tests:** `auth/steam.py` checks claimed-ID shape, required signed
fields, exact nonce-bearing return_to, configured endpoint and response-nonce clock
window, then re-POSTs check_authentication to Steam. Realm is request-side: Steam
does not echo it. `auth/nonce.py` signs 10-minute cookies and atomically consumes
Redis nonces; routes reject duplicate callback fields. Tests:
`backend/tests/auth/test_openid_hostile.py`, `test_steam_unit.py`, `test_nonce.py`,
`test_routes.py`.
**Missing/blocking M2 until proven:** genuine Steam origin→login→callback/session
→sync→evidence/correction→decision→intent→logout proof. Mock provider is insufficient.
Inspect existing browser session before requesting necessary password/MFA/captcha
interaction; never request secret text, capture credentials or add an auth bypass.

### 4.2 Network exposure

**Implemented configuration:** baseline no datastore ports, dev loopback, Redis
requirepass and authenticated healthcheck. **Missing/blocking M2 until proven:**
actual private binding, paired Redis auth, readiness, cookie/origin flags, protected
config and rotated secrets. Q2/Q3 own that evidence. Public DNS/firewall changes
are outside Q3. Source comments cannot certify installed perimeter.

### 4.3 Secrets and logging

**Implemented + tests:** gitignore and sops/age bootstrap support encrypted source
and ignored per-tier files. `config.py` SecretStr covers selected session/nonce/CSRF/
provider fields; database/Redis URLs are plain strings, so never print Settings or
connection URLs. Accepted `observability/logging.py::mask_query_string` now recursively masks
sensitive keys/query fields/credential URLs in bounded structured values; standard
library and structured logs share the boundary. Exception text and access request
headers/query/body are omitted; operation fields use an allowlist and keyed owner
pseudonym. Tests: `backend/tests/security/test_no_secret_leak.py`,
`backend/tests/observability/test_logging.py`, `test_operation_fields.py`,
`test_worker_shutdown.py` and `test_queue_summary.py`. Bounded fixtures are not
complete DLP or proof that arbitrary raw private content is safe. Keep identity/library/activity/feedback/exports out of
logs/reviewer context. Q2 qualifies actual package/worker logging and rotation.

The catalog command line (`python -m hyperion.catalog`) is outside that boundary: it logs
plain text through `logging.basicConfig`, and its output lands in whatever the operator
captures. It quiets `httpx` to WARNING so no request URL is logged, and the IGDB client
sends the Twitch client ID and secret in the token request's form body, never in a URL, so
neither the request log nor an `HTTPStatusError` can print them. Tests:
`backend/tests/catalog/test_cli_logging.py` and the token tests in
`backend/tests/catalog/test_igdb.py`. Before 2026-11-10 the secret rode in the token URL and
was printed in operator output whenever a catalog command requested a token; a secret used
before that fix is exposed and must be rotated (`docs/runbooks/console-title-metadata.md`). Nothing masks the
plain-text CLI output, so a new provider call there must keep credentials out of URLs.

**Scan requirement:** `scripts/pre-commit.sh` warns/skips absent Gitleaks; silence
is no result. `.github/workflows/security.yml` configures scans, not executed proof.
Record actual version/checksum, staged command, literal committed range, exit code
and findings; use process-only PATH/config, no new allowlist. Final source/history
scope stays explicit. Config/journal ACLs need actual-path proof; gitignore is not
access control. Private captures stay outside build/distribution and Git.

### 4.4 Tenancy and captured account intent

**Implemented + tests:** `auth/session.py` binds Redis to SQL User.auth_generation
and journals. `auth/deps.py` provides strict context/CSRF helpers. New private sync,
profile, preferences/state, runs/events, export and DELETE require captured
X-Account-Incarnation. Identity comes only from server session. Final SQL generation,
version and lease fences guard async writes. Frontend transport/AccountShell fence
originating incarnation/epoch, CSRF cache, retries and responses. Tests:
`backend/tests/data/test_account_context.py`, `test_identity_contract.py`,
`test_erasure_races.py`, `frontend/src/lib/api.test.ts`,
`frontend/src/components/account-shell.test.tsx`,
`frontend/tests/e2e/account-auth.spec.ts`.

**Explicit private debt/public blocker:** legacy authenticated routes temporarily
accept absent assertions, validating any supplied one. Headerless bundles retain
session/CSRF protection, not account-intent fencing. Close/reload pre-upgrade tabs;
retire compatibility before public. New privacy routes never accept missing context.
Mismatch is 409 account_context_changed; strict absent/malformed is 400
account_context_required; strict CSRF failure 403 csrf_failed. Wrong-context logout
cannot revoke B or erase its newer cookie. Never rebind an old draft after bootstrap.

### 4.5 Supply chain, image and model

**Implemented:** frozen uv/pnpm locks, baseline image digests, audit CI and Dependabot
config. Use uv sync --frozen; plain sync may alter locks. CI definitions are not
fresh scans. Q2 owns final source/build/image/fix/model tuples. Verified local
encoder loads offline and matches input/encoder provenance; shape never stamps a
legacy vector verified. Tests: `backend/tests/data/test_encoder_verification.py`,
`test_feature_contracts.py`, `test_catalog_membership.py`. Accepted Q2 distribution evidence supplies Apache 2.0 license/attribution outside
the fixed 11-file model manifest and proves final historical image bytes/offline
384-dimensional load. Its actual image/source tuple remains explicit; that proof
is not a final later-source certificate.

**Qualified limits:** F1 dependency audit is not an OS/runtime/app certificate.
Node 22.23.3 has announced HIGH fixes on/after 21 October 2026, reachability unassessed;
private loopback only, refresh primary release evidence if execution reaches that
date, public closed. App OS assessment retains133 backend/111 web unresolved advisory
records/reachability unknown. Zero missing published fixes is not vulnerability-free.
Accepted Q2 minimal same-major datastore layers preserve PostgreSQL 16.15,
pgvector 0.8.2 and Redis 7.4.11, with exact historical image/version/vector-query/
compressed-restore proof. The failed earlier 0.8.7 default drift is retained; final
original 0.8.2 binary/control/SQL checksums match. PostgreSQL OS 155 unresolved records
and reachability limits remain disclosed. Never borrow an older image's certificate.

### 4.6 XSS, links and sharing

**Implemented + tests:** React text rendering, numeric Steam URLs and native safe
external target/rel. `frontend/tests/e2e/dna-card-xss.spec.ts` tests hostile Unicode
text/no injected script/image and safe links, plus component tests. This is
synthetic authenticated UI proof, not public OG/share or general XSS assurance.

**Absent/public blocking:** no SafeText, sanitizeForOg, dangerous-HTML ESLint ban,
CSP/HSTS/security-header middleware or active share route. next.config.mjs has no
such headers; main.py installs CORS/access logging, not CSP. Do not cite nonexistent
defenses. CSP/HSTS/observation remain §7 blockers. Optional U5 private PNG is
post-core, separate from D5 JSON export. Public share/OG needs explicit artifact
consent, revocable links, authorization, hostile fixtures and exposure/privacy review.

### 4.7 CSRF, rate limits and quota

**Implemented + tests:** strict mutation dependencies check intent before HMAC CSRF;
configured single-origin credentialed CORS and SameSite provide additional defense.
Typed one-retry transport preserves method/body/operation ID and scope; generic403,
401 or context mismatch do not authorize replay. Tests:
`backend/tests/security/test_csrf.py`, `backend/tests/data/test_account_context.py`,
frontend transport tests. Legacy CSRF detail compatibility is explicit.
Redis minute/provider admission differs from SQL successful-refresh quota. Canonical
claims/generation/version/journal fences protect runs; ordinary current creation is
free and failed/empty work does not spend successful quota. Tests:
`backend/tests/security/test_ratelimit.py`, `backend/tests/data/test_provider_budget.py`,
`test_run_quota.py`, `test_runs.py`. Public load/isolation remains unproven.

### 4.8 Sessions and logout

**Implemented + tests:** random 32-byte opaque IDs, HttpOnly/SameSite=Lax, configurable
Secure, Redis idle 30 days/absolute 90 days, new session per login and SQL/journal checks.
Session secret is not a claimed opaque-cookie signature. Logout server-revokes but
intentionally avoids fixed-name cookie deletion: delayed A must not erase B's newer
cookie. Tests: `backend/tests/auth/test_session.py`,
`backend/tests/data/test_privacy_logout.py`, browser account-auth. Private HTTP
loopback Secure=false needs explicit qualification; HTTPS exposure requires Secure/TLS
proof. Multi-device management/privilege-change rotation UI is deferred, revisited
before relevant exposure.

### 4.9 Complete owner export, erasure and restore

**Implemented + tests:** `privacy/service.py`, service/journal/retention modules and
strict route dependencies. Stable REPEATABLE READ export uses global admission,
owner lock, bounded keyset streaming/deadlines, full owned sections/original legacy
text and referenced public features once; no 25 MiB truncation/manual-only fallback.
Credentials/sessions/lease capabilities are omitted. Migration0011 preserves original
legacy exclusions byte-for-byte, copying bounded platform 40/note 500 into current
state. Compatibility is not lossless 64-character projection; new overlength input
rejects, never truncates.
Two protected generation/time journals flush before SQL commit/erasure acknowledgement.
Missing/unflushable/divergent journals fail closed. Redis cleanup follows that
boundary. Startup/worker reconcile; restores remain quarantined until latest
independent history provenance, verified-prefix repair and replay. Replacement
same-Steam generations survive old erasure. Offline backups expire separately;
retain journals as long as any restorable backup. Tests:
`backend/tests/data/test_privacy*.py`, `test_erasure_journal.py`, `test_erasure_races.py`,
`test_retention.py`. See [data lifecycle](runbooks/private-data-lifecycle.md).
**Missing/blocking M2 until accepted:** Q2 actual mounts/ACL/independent latest copy
and real dump/restore proof. Two paths/readiness/unit tests do not prove host-loss
recovery. No genuine-account DELETE or synthetic operator-state reset is required.

### 4.10 Evidence and test isolation

**Implemented + tests:** immutable server-captured saved runs/impressions/events,
versioned checked trace refs/shared public feature lineage. Client user/score/rank/
reason/source is never authority. Intent, self-report, observed counters and legacy
feedback remain distinct. Tests: `backend/tests/data/test_run_trace_references.py`,
`test_event_routes.py`, `test_observation_links.py`, ranking/reason suites.
Guarded disposable SQL/browser tests check generated credentials, Compose labels,
loopback port, sentinel and connected identity; setup errors fail. Tests:
`backend/tests/test_e2e_isolation.py`, `test_e2e_workflows.py`. No original/live DB
fallback or production synthetic auth bypass. Q1 final common checks and genuine
Q3 operator proof remain separate.

### 4.11 Explicit tag-index migration and retained read validation

**Implemented + accepted source tests:** P1 migration 0013 creates the immutable,
parallel-safe public tag-key normalizer and shared GIN array_ops index. Bound
TEXT[] key overlap preserves exact-key/case/Unicode/NULL/empty/error behavior;
no runtime DDL, private format, ranking/policy/seed or cache boundary changes.
Malformed non-object JSON remains an error and can now reject at index creation
or maintenance. Tests: backend/tests/recommender/test_tag_index.py and
backend/tests/data/test_schema_contract.py, including 0012→0013 downgrade/reupgrade.
backend/tests/data/test_run_schema_reuse.py proves fixed-schema lifetime reuse
and exactly two complete owner/candidate/digest validation boundaries. Only the
redundant immediate third parse is removed, with no cross-request/session data
cache. This is accepted implementation evidence, not final performance acceptance.
Historical failed HTTP and failed first precheck remain disclosed; the corrected
preliminary 30-sample GET pass is not a 100+100 retained-history endpoint certificate.

## 5. Explicit deferred surfaces

Narrator activation requires structured-only prompts, output escaping/injection
fixtures and no acting tools. Current HTTP returns 503; provider config removes no
gate. Stripe needs signed webhooks/idempotency in its first scoped implementation.
Email needs opt-in/suppression/unsubscribe/domain authentication before sending.
Public sharing follows4.6. B2B requires explicit consent, provenance/aggregation/
privacy design and actual customer validation. Public proxy trust must use configured
trusted proxies, never raw forwarded headers. No provider provisioning, invitation,
email, payment, DNS/firewall change or automation follows from this document.

## 6. Operator evidence and rollback

Record exact source/data/model/config/schema/image identities and command/results,
applicability and protected artifact locations without secrets/account IDs. Protected
config stays outside build/distribution. SSH/firewall/Tailnet/Cloudflare settings
are operator-controlled, not inherited verified facts from old prose. Q3 checks only
after accepted prerequisites. A blocker pauses private distribution; follow Q2's
accepted image/data rollback and journal quarantine procedure. Preserve failed
reports; issue a new version rather than rewriting evidence.

### Future public-host SSH controls — unverified

The pre-existing public-host requirement remains: key-only SSH authentication
(no password), a non-default SSH port, fail2ban, and UFW restricting inbound to
Tailscale-assigned interfaces only. Deployment and evidence for every control are
**UNVERIFIED**. These are future public-host conditions, not a claim about the
current Windows loopback package or an additional private M2 gate. This correction
installs/configures no SSH server, fail2ban, UFW, firewall or host access.

## 7. Public security gate

Every item needs dated final-source/runtime evidence before public signup. All
remain unchecked in this deterministic prefix. Required M3/M4 human evidence and
three attributable unexpected played/bought titles with complete grouping remain
separate from overall usefulness. Readiness is informational, not deployment authority.

- [ ] Hostile OpenID, session lifecycle, secret leak, all mutation CSRF and every
  owner/account-context authorization fixture pass at selected final source.
- [ ] Scripted 10× peak load and per-user isolation pass; rate unit tests alone do not.
- [ ] Authenticated hostile-title XSS fixtures pass; share/OG fixtures and consent/
  revocation/authorization/privacy review separately gate any proposed share surface.
- [ ] Complete owner export/erasure/no-resurrection/recovery evidence accepted;
  headerless legacy account-context compatibility deliberately retired.
- [ ] No PostgreSQL/Redis/unintended API port on public interfaces, independently
  inspected at deployed target (original requirement: public-interface scan).
  Redis unauthenticated refusal and protected authenticated success both proven.
- [ ] Database/Redis/session/nonce/CSRF examples rotated, old sessions invalidated,
  correct HTTPS Secure cookie/origin/CORS proven.
- [ ] CSP enforced with no unexpected report-only violations for 7 days; HSTS deployed
  on qualified public TLS/proxy. Missing middleware remains blocking.
- [ ] Actual main last30-commits Gitleaks green; hook silence is insufficient.
- [ ] Fresh pip-audit and production pnpm audit: no outstanding high-severity items;
  final runtime/OS advisory qualifications and available fixes reviewed.
- [ ] Dependabot PRs older than 14 days triaged; stale local counts are insufficient.
- [ ] IGDB data terms settled for commercial use (the free tier is non-commercial under the
  Twitch Developer Services Agreement) before any public exposure of
  `console_title_metadata` tags, `catalog_igdb_platforms` labels, IGDB-sourced PlayStation-native
  rows (names, tags and `images.igdb.com` cover-art URLs) or IGDB citations.
- [ ] Public TLS/Cloudflare proxy/WAF/bot mitigation and trusted client-IP handling
  qualified before exposure; forwarded-header forgery refused.
- [ ] Future public-host SSH hardening verified per §6: key-only authentication
  (no password), non-default SSH port, fail2ban, and UFW restricting inbound to
  Tailscale-assigned interfaces only. All remain unverified; no Windows/private
  loopback deployment claim or new M2 gate is implied.
- [ ] Off-host backup strategy and real nonproduction restore accepted, including
  latest erasure-journal provenance, independent recoverability and quarantine.
- [ ] All deferred items reviewed with relevant stage triggers met; design-spec
  risk summary updated for promoted active risks.
- [ ] Second-pair review of security-affecting changes and this posture completed;
  no second reviewer does not waive the gate.

The report public_checks names these proofs. M2 never opens public signup.
No new finance/business approval is invented; payments/entitlements are separately scoped.

## 8. Maintenance

Changes to endpoints/integrations/private data/dependencies/secrets reconcile this
inventory and tests, or explain concretely why unchanged. Reassess each exposure/
stage transition. Citations resolve to existing source/tests, while implementation
and actual execution remain distinct. Missing defenses block their stage. Preserve
historical reports with qualified failures and limitations.
