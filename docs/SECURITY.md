# Hyperion — Security posture

> **Note on code citations.** Section 4's "Stopped by" lists cite specific files and symbols — `backend/src/hyperion/auth/steam.py::verify_callback()` and the like. Some exist today; others arrive with the deliverable that builds them. The citations are load-bearing by design: renaming a file cited here means updating SECURITY.md in the same PR. This is the mechanism that keeps this document from drifting into generic threat-catalogue prose.

## 1. Purpose & scope

**What this document is.** A living threat model for Hyperion's Stage A — the personal-tool build for the author plus 2–3 friend testers. It names the threats we defend against, the defences that stop them (with specific code citations), what's explicitly deferred to Stage B and why, and a concrete gate checklist that must be satisfied before Stage A opens to public signups.

**What it isn't.** Not a production runbook, not a pentest report, not a compliance filing. This is source-of-truth for *what Hyperion does and doesn't defend against right now*.

**Authority.** SECURITY.md is the authoritative source for Hyperion's security posture. Per-PR security sections (e.g. the SR list in `docs/superpowers/specs/2026-04-17-pr2-ingestion-design.md`) expand on SECURITY.md with PR-specific concerns — API key handling, response log masking, cache key construction — but never override the cross-cutting defences defined here. If a per-PR spec implies a different posture from SECURITY.md, SECURITY.md wins and the PR spec gets updated.

**Relationship to the design spec.** The design spec's §10 Risks references this document as the living source for security posture. New risks land here first; §10 summarises only if structurally significant.

## 2. Stage A posture

Stage A's perimeter is **Tailscale**. The Hetzner VPS that hosts Hyperion has no public ingress path to the FastAPI port, Postgres, or Redis. Only nodes on the author's Tailnet can reach the app at all. Friend testers are added as named Tailnet devices before they can sign in.

This perimeter is decisive for some threat classes and irrelevant for others. Being explicit about which is which matters more than any single defence below — it shapes what's actually at the end of each attack path.

**Tailscale eliminates:**
- Automated internet-scale scanners (Shodan-style) finding exposed Postgres, Redis, or the FastAPI port.
- Volumetric DDoS / DoS against the service.
- Opportunistic credential-stuffing, login brute-forcing, and scraping.
- Anonymous account registration — there are no accounts to register at Stage A.

**Tailscale does NOT reduce:**
- **Steam OpenID forgery (4.1)** — the handshake happens out-of-band between the user's browser and Steam; a forged callback hits `/auth/steam/callback` like any legitimate one.
- **XSS / OpenGraph injection (4.6)** — runs in the already-authenticated user's browser; perimeter is irrelevant.
- **CSRF (4.7)** — attacker's page runs in the victim's browser on any network the victim uses.
- **Authorization bypass (4.4)** — every attacker here is a logged-in friend tester, already inside the perimeter.
- **Supply chain (4.5)** — compromises code and build, not network paths.
- **Secrets leakage (4.3)** — git, disk, and logs are the surface, not the network.

**Explicitly accepted at Stage A** (revisited at the A → B gate in §7):
- No public signups. No payment data. No email collection. No stranger traffic.
- Single host, no redundancy; backups are manual (`scripts/backup.sh`, deliverable 8).
- TLS only at the Tailscale layer — no in-cluster TLS, no host-to-container TLS. Localhost traffic on the single host is unencrypted; this is standard Docker Compose posture given the Tailnet perimeter.
- Rate limits enforced and unit-tested (`backend/tests/security/test_ratelimit.py`) but not load-tested.
- No audit log of authentication events beyond structlog output. The "did someone else sign in as me?" failure mode is surfaced by log review, not a dedicated audit trail.
- Logs kept local (Docker json-file + rotation); no SIEM, no external log shipping.

None of the above blocks Stage A shipping. Every one of them changes before the first public signup — §7.

## 3. Trust boundaries

```
╔══ Tailnet perimeter ════════════════════════════════════════════════╗
║   author's laptop + 2–3 named friend testers                        ║
║                                                                      ║
║    Browser ─ HTTPS ─► Next.js ─ HTTPS ─► FastAPI ─── Docker net ──┐ ║
║       │                 :3000            :8000                    │ ║
║       │                                    │                      │ ║
║       └── redirect via Steam ──────────────┤               ┌──────┴──────┐
║            (out-of-band)                   │               ▼             ▼
║                                            │         Postgres         Redis
║                                            │         (no port)     (no port)
╚════════════════════════════════════════════╪═══════════════════════════════╝
                                             │
                            outbound HTTPS ──┘
                                             ▼
                                    steamcommunity.com
                                    /openid/login
                                    (also hit by browser
                                     during the redirect)
```

*Steam never contacts Hyperion directly. The browser is the return channel for the OpenID callback, which is why `/auth/steam/callback` must independently re-verify with Steam — see 4.1.*

Four named boundaries each threat in §4 references:

1. **Tailnet perimeter.** Anyone reaching FastAPI at all is network-authenticated by being on the Tailnet. Threat classes that cross this boundary are enumerated in §2.
2. **Browser ↔ Hyperion (Next.js + FastAPI).** The HTTP request boundary inside the perimeter. Session cookie + `X-CSRF-Token` ride here; 4.7 and 4.8 govern it.
3. **Hyperion ↔ Postgres / Redis.** Internal Docker network. Never reachable from outside the host (4.2). Every query is parameterised SQLAlchemy; every Redis key is namespaced (`session:`, `ratelimit:`, `csrf:`, `quota:`, `nonce:`).
4. **Hyperion ↔ Steam.** Out-of-band. The user's browser is the return channel, not our backend — which is why 4.1's re-verification (`openid.mode=check_authentication`) is load-bearing: we can't trust the channel itself.

## 4. Threats

### 4.1 Steam OpenID forgery

**What the attacker wants.** To impersonate a Steam account in Hyperion — their own alt (low value) or a friend tester's account (high value, grants read access to everything bound to that `steam_id`).

**How they'd get it.** Five vectors. (a) Forge a callback with a `steam_id` they don't own, hoping we trust `openid.claimed_id` directly. (b) Bypass signature verification via the `openid.signed` allowlist trick — adding an unsigned `claimed_id` field that the spec says we must ignore. (c) Redirect the flow through a rogue `op_endpoint` they control and sign responses with their own key. (d) Replay a legitimate callback captured from a victim. (e) Slip a bogus `claimed_id` past a weak regex — e.g. `steamcommunity.com/openid/id/foo` if the prefix check is a substring match.

**Stopped by (Stage A).**
- `backend/src/hyperion/auth/steam.py::verify_callback()` — re-POSTs to `https://steamcommunity.com/openid/login` with `openid.mode=check_authentication`; accepts only `is_valid:true` and the exact `return_to` + `op_endpoint` configured in `Settings`. (Realm is request-side only per OpenID 2.0 §11.4.2.1 — Steam never echoes `openid.realm` in the positive-assertion response. `return_to` matching IS the realm-binding defense, and `return_to` is in `openid.signed` so it's authenticated by Steam.)
- Same module, `parse_claimed_id()` — strict regex `^https://steamcommunity\.com/openid/id/(\d{17,20})$`, never substring.
- Same module, `extract_signed_fields()` — processes only fields listed in `openid.signed`; unsigned fields are discarded before any comparison.
- `backend/src/hyperion/auth/nonce.py::issue()` / `verify()` — short-lived (10 min) signed cookie set at `/auth/steam/login`, checked on callback. Prevents replay and login-CSRF.
- `openid.response_nonce` timestamp validated against server clock within ±5 min tolerance (same module).
- `backend/tests/auth/test_openid_hostile.py` — hostile fixtures per **D3**: tampered signature, wrong return_to (realm-binding), wrong op_endpoint, replayed nonce, claimed_id regex bypass, missing required fields, duplicated fields. Ship is blocked until all pass.
- Handoff to 4.8 for the session created after a successful callback.

**Deferred.** Nothing. Load-bearing at Stage A because friend testers bind real `steam_id`s.

### 4.2 Postgres / Redis exposure on the VPS

**What the attacker wants.** Direct network access to Postgres or Redis. Postgres holds ingestion data, embeddings, and the users table. Redis holds live session cookies — a Redis read is account takeover for every logged-in user without ever touching OpenID.

**How they'd get it.** The classic Docker footgun: `ports: "5432:5432"` binds to `0.0.0.0`, exposing Postgres to the internet. Default credentials (`hyperion:hyperion` in our `.env.example`) plus Shodan equals takeover. Same for Redis with no `requirepass`. Hetzner's default firewall is permissive until configured.

**Stopped by (Stage A).**
- `infra/docker-compose.yml` — production baseline. No `ports:` on `postgres` or `redis`; both reachable only on the `hyperion` internal Docker network.
- `infra/docker-compose.override.yml` — dev only, auto-merged by Compose, adds `127.0.0.1:5432` / `127.0.0.1:6379` for host-side backend dev. Not deployed.
- Tailscale perimeter (§2): the VPS has no public ingress path to the FastAPI port either; the attacker needs Tailnet credentials to reach anything at all.
- Non-default Postgres password sourced from the sops-encrypted root `.env` via `just bootstrap`. Redis requires `command: redis-server --requirepass "${REDIS_PASSWORD}"` in the compose file. See 4.3.

**Deferred.** Cloudflare WAF (§5.5), container-to-container TLS (overkill on one host), managed Postgres (Stage B).

### 4.3 Secrets leakage

**What the attacker wants.** The Steam API key, the Postgres password, the session signing secret, the nonce signing secret, or the age private key. Each breaks a different part of the system; the session secret is worst — forges cookies without needing OpenID.

**How they'd get it.** (a) A committed `.env`. (b) A decrypted env file sitting on a laptop with permissive `chmod`. (c) A key echoed in logs because the logger printed a URL containing `?key=...`. (d) A key leaked via `repr(Settings())` or a stray `print(settings)` during debugging. (e) A key exfiltrated via a compromised dev dependency (pytest plugin, ESLint plugin, etc.).

**Stopped by (Stage A).**
- `.gitignore` — `.env`, `.env.local`, `.env.*.local` (present since PR #1).
- `scripts/pre-commit.sh` (installed by `just bootstrap`) — runs gitleaks against the staged diff and errors if any per-tier `.env*` on disk is newer than the encrypted root `.env` (drift check, **D7b**).
- `.github/workflows/security.yml::gitleaks` — same scan on every PR and on push to main.
- sops + age (**D2**): root `.env` encrypted at rest; recipients pinned in `.sops.yaml`; `just bootstrap` decrypts into gitignored per-tier files with `chmod 600`.
- `backend/src/hyperion/config.py` — every secret field declared as `pydantic.SecretStr`, so the default repr never echoes the value.
- `backend/src/hyperion/observability/logging.py::mask_query_string()` — structlog processor replaces `key=`, `password=`, `token=` query params with `***`. Applied in the logging config it ships with, so it's active rather than defined-but-unregistered.
- `backend/tests/security/test_no_secret_leak.py` — captures full log output across happy + every failure path of the ingestion run and auth flow; asserts the API key and session secret strings never appear in captured records.

**Deferred.** HSM / cloud KMS (Stage B), automated secret rotation (manual for Stage A; rotation playbook lives in `docs/secrets.md`, delivered with deliverable 2).

### 4.4 Authorization on `/recommend` and profile endpoints

**What the attacker wants.** To read another user's profile, library, or recommendations. Low-volume at Stage A (2–3 friend testers), but a tester pulling another tester's data ruins the friend-test dynamic and the trust it depends on.

**How they'd get it.** The obvious failure mode: an endpoint that accepts `?steam_id=` from the client. User A sends user B's `steam_id` and reads B's data. Secondary: internal queries that build SQL off the request path rather than the session. Tertiary: rate-limit counters keyed by IP, letting one user drain another's free-tier allowance.

**Stopped by (Stage A).**
- `backend/src/hyperion/auth/models.py::User` — authoritative record of who has logged in. `steam_id` (`BIGINT`) is the primary key and the authorization boundary every route reads via `require_session`.
- `backend/src/hyperion/auth/deps.py::require_session()` — returns `CurrentUser(steam_id: int)` read from the session cookie only. Applied as a FastAPI dependency on every non-public route.
- `backend/src/hyperion/routes/recommend.py::recommend()` — takes no `steam_id` from query or body; reads `current_user.steam_id` from `require_session`. Same pattern for `/me`, `/me/library`, `/me/profile`.
- `backend/src/hyperion/security/ratelimit.py::redis_limiter()` — counter key is `ratelimit:{scope}:{steam_id}` for authenticated routes; falls back to `ratelimit:{scope}:ip:{addr}` only for anonymous routes (`/auth/steam/login`). Custom implementation per **D5** (~40 lines, no library).
- `backend/src/hyperion/entitlements/quota.py` — free-tier "3 refreshes per day" counter, separate from the rate limiter. Key shape `quota:{steam_id}`. Lives outside `recommender/` because it is an entitlements concern, not a recommendation concern.
- `backend/tests/routes/test_recommend_authz.py` — logs in as user A, confirms `/recommend` never returns rows bound to user B even when `?steam_id=<B>` is injected on the URL.
- CSRF protection on state-changing endpoints (4.7) prevents cross-origin abuse of these authorization boundaries.

**Deferred.** Per-resource ACLs beyond "owns the session" — meaningless until there is sharing (Stage B: public Pro DNA card).

### 4.5 Supply chain

**What the attacker wants.** Code execution in our process or build pipeline via a compromised dependency. Four named surfaces: `howlongtobeatpy` (HLTB scraper, thinly maintained), `sentence-transformers` (large transitive graph), shadcn/ui components (vendored source), and unpinned Docker base images.

**How they'd get it.** Typosquat or publisher-account takeover on npm or PyPI; ship a malicious version; wait for us to `uv lock --upgrade` or `pnpm update`. Alternative: a floating `:latest` or `:7-alpine` tag on `pgvector/pgvector` or `redis` gets repointed to a compromised image between pulls.

**Stopped by (Stage A).**
- `backend/pyproject.toml` + `backend/uv.lock` — exact versions of every Python dep including transitives; `uv sync` refuses to install outside the lock.
- `frontend/package.json` + `frontend/pnpm-lock.yaml` — same on the Node side.
- `infra/docker-compose.yml` — base images pinned by digest (`pgvector/pgvector@sha256:…`, `redis@sha256:…`), not tag. Lands in deliverable 3.
- `.github/workflows/security.yml::pip-audit` and `::npm-audit` — every PR and push to main; fail on `--audit-level=high` or any known-exploited PyPI CVE.
- `.github/dependabot.yml` — weekly bumps for pip, npm, docker, and github-actions, each producing a PR we review.
- shadcn/ui components live under `frontend/src/components/ui/` — vendored, we own them; upstream changes enter only via explicit copy-paste at review time.

**Deferred.** SBOM generation, reproducible builds, sigstore verification of base images — Stage B+.

### 4.6 DNA card XSS / OpenGraph injection

**What the attacker wants.** To inject HTML or JavaScript via user-controlled strings — specifically Steam persona names and game titles. The user doesn't write these on Hyperion but can influence them on Steam. Stored XSS in the DNA card reaches every in-app viewer of that card; in an `og:title` meta tag, it reaches link-preview renderers and becomes a social-engineering vector.

**How they'd get it.** Set a persona name to `<script>...</script>` or `" onerror="..."`. Rename an owned game via Steam's depot tools to the same. React escapes most of this by default; the three breakouts that bite are (a) `dangerouslySetInnerHTML`, (b) `href={untrusted}` with `javascript:` URLs, (c) raw interpolation into `<meta content=...>`, which does not go through React at all.

**Stopped by (Stage A).**
- `frontend/src/components/dna-card/safe-text.tsx::<SafeText>` — wrapper that every user-controlled string in the card flows through. Rejects non-strings, strips control characters, relies on React's default escaping.
- `frontend/src/lib/sanitize.ts::sanitizeForOg()` — HTML-entity-escapes before injection into server-rendered `<meta>` tags. Same function used for the Stage A authenticated render and the Stage B public share route, locking the rule in early.
- ESLint override at `frontend/.eslintrc.json` bans `dangerouslySetInnerHTML` across the component tree; any exception requires an inline `// security-review:` comment and is flagged in CR.
- `backend/src/hyperion/security/middleware.py::csp_middleware()` — Content-Security-Policy middleware: `default-src 'self'; script-src 'self'; img-src 'self' https://cdn.akamai.steamstatic.com data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none';`. Same module is the home for HSTS, X-Frame-Options, and any future request-level security middleware.
- `frontend/tests/e2e/dna-card-xss.spec.ts` (Playwright) — persona-name fixtures `<script>alert(1)</script>`, `"onerror="alert(1)"`, `javascript:alert(1)`; asserts rendered DOM has no script execution and no unescaped entities.

**Cross-reference.** State-changing interactions inside the card ("refresh my recommendations", "delete my profile") share the CSRF chokepoint — see 4.7.

**Deferred.** The public share route is Stage B (design spec §7). The card's escaping/sanitization lands with the component in Stage A, so the only Stage B addition is the route and its `og:*` output path.

### 4.7 CSRF on state-changing endpoints

**What the attacker wants.** To induce a logged-in user's browser to fire a state-changing request — logout, recommendation refresh, data delete — without the user's intent, piggybacking on the session cookie. SameSite=Lax blocks naive cross-origin form posts but not all cases: same-site subdomain takeover, credentialed `fetch` from a permitted origin, and the occasional GET-with-side-effects mistake all slip through.

**How they'd get it.** Host a page that auto-submits a form targeting `https://hyperion.tailnet/auth/logout`. A malicious browser extension running on the user's profile. Subtler still: a compromised dev dependency in the Next.js build that plants a request-issuing script.

**Stopped by (Stage A).**
- `backend/src/hyperion/security/csrf.py::mint_token()` / `require_csrf()` — synchronizer-token pattern. The server mints a short-lived HMAC-signed token tied to the current session, served by `GET /api/csrf` in the response body. The frontend stores it in memory and echoes it in `X-CSRF-Token` on every `POST`/`PUT`/`PATCH`/`DELETE`. `require_csrf` is a FastAPI dependency layered on top of `require_session` and enforced on every mutating route.
- Session cookie remains `SameSite=Lax` (4.8) — first line of defence; CSRF tokens are defence-in-depth.
- `backend/src/hyperion/auth/routes.py::logout()` — `POST` only, requires session and CSRF token.
- `frontend/src/lib/api.ts::apiFetch()` — single helper that fetches the CSRF token on first call, caches in memory, and attaches `X-CSRF-Token` to every non-`GET` request. Central helper means no component forgets.
- `backend/tests/security/test_csrf.py` — missing token → 403, wrong token → 403, token for a different session → 403, valid token → 200. Also: `GET /api/csrf` under an expired session returns a new token only after re-auth.

**Cross-reference.** CSRF tokens protect the authorization boundaries enforced in 4.4 — without them, 4.4's session-based `steam_id` read is exploitable cross-origin. State-changing buttons rendered in the DNA card (4.6) route through the same `apiFetch` chokepoint, so XSS and CSRF share this one enforcement point.

**Deferred.** SameSite=Strict on the session cookie (would break the Steam OpenID return flow), per-action capability tokens (Stage B, if ever).

### 4.8 Session management post-login

**What the attacker wants.** To extend an authenticated session past the user's intent, hijack a session via cookie theft, or slide back into a session the user thought they'd logged out of. 4.1 covers the handshake itself; this subsection is every request after it.

**How they'd get it.** (a) Steal the cookie via XSS (blocked by HttpOnly but worth naming), network sniffing (blocked by HTTPS and Tailscale), or malicious extension. (b) Session fixation — trick a victim into using a session ID the attacker already knows, so when the victim authenticates, the attacker's ID is bound to the victim's account. (c) Zombie sessions — user logs out, server keeps the Redis key, attacker replays the cookie. (d) Forever-sessions — no idle or absolute cap; a leaked cookie from a year ago still works.

**Stopped by (Stage A).** All session lifecycle logic — creation, rotation (including future privilege-change rotation when Pro tier arrives), invalidation, idle and absolute timeouts — lives in `session.py`. `auth/deps.py` and `auth/routes.py` call into it but never own lifecycle state themselves. `test_session.py` therefore tests one file, not three.

- `backend/src/hyperion/auth/session.py::create_session()` — called at the end of a successful OpenID callback. Generates a fresh `uuid4` session ID, stores `{steam_id, created_at}` in Redis under `session:{id}` with TTL = 30 days, sets cookie with `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` matching TTL, `Secure=True` outside dev (`Settings.session_cookie_secure`). Any pre-existing session cookie is overwritten — fixation mitigation by construction.
- Same module, `refresh_session()` — called inside `require_session`. Reads `session:{id}`, refreshes TTL (idle timer), checks `created_at` against a 90-day absolute cap; over-cap sessions are deleted and return 401.
- Same module, `destroy_session()` — called by `/auth/logout` and by `DELETE /me` (GDPR skeleton, §5.4). Deletes the Redis key and clears the cookie via `Set-Cookie: ...; Max-Age=0`. Server-side revocation, not client-side forgetting.
- `backend/tests/auth/test_session.py` — (a) fixation: pre-set cookie is discarded after callback, (b) idle expiry: TTL elapsed → 401, (c) absolute expiry: 91-day-old session → 401 even when active, (d) logout: cookie no longer authenticates against Redis.

**Cross-reference.** The handshake that creates the session is 4.1; the cookie transported on every subsequent request is protected at the request layer by 4.7 (CSRF) and 4.4 (session-sourced `steam_id`, never client-supplied).

**Deferred.** Multi-device session list + remote revocation UI (Stage B), session ID rotation on privilege change — reserves `session.py::rotate_session()` as the destination when Stage B implements it, preventing the function from accidentally landing in a route handler.

## 5. Explicitly deferred to Stage B

Every item below is named here so it isn't forgotten. The trigger to move it from Stage B to Stage A is one of two things: Hyperion starts accepting public signups, or Hyperion starts touching the Stage-B data class the item protects (payments, emails, LLM-generated text).

### 5.1 LLM prompt injection (Taste Narrative, Prose "Why?")

**Stage B scope.** Pro-tier features send structured profile data (traits, top games, recent context) to an LLM (design spec §11) and render prose back. Injection surface: attacker-controlled game titles or Steam persona name → embedded in the prompt → LLM obeys embedded instructions → output reaches the user or is persisted.

**Trigger to Stage A.** First LLM integration, even a prototype. Nothing goes live without: (a) structured data in prompts, not freeform interpolation; (b) an output-escape pass before storage or render; (c) no tool use — narration-only, never "act on my behalf."

**Owner when implemented.** `backend/src/hyperion/narration/`, with `narration/sanitize.py` for input/output hygiene.

### 5.2 Stripe webhook signature verification

**Stage B scope.** Any handler at `/webhooks/stripe/*` must verify the `Stripe-Signature` header against the webhook signing secret before parsing the body. Unsigned or replayed events are rejected without side effects. Idempotency keyed off `event.id` in Postgres.

**Trigger to Stage A.** First Stripe endpoint lands. No "we'll add the check later" intermediate state — signature verification is in the same PR as the webhook route, or the PR doesn't ship.

### 5.3 Email opt-in compliance

**Stage B scope.** Transactional email (receipts, login alerts) and the Sale Radar feature. Requires double opt-in for marketing, per-user unsubscribe tokens, SPF/DKIM/DMARC on the sending domain, and suppression-list handling.

**Trigger to Stage A.** First email sent. A verify-your-email loop on signup is table stakes and arrives in the same PR as the provider integration.

### 5.4 GDPR data subject endpoints — skeleton shape documented

Stage A ships a **minimal skeleton** so the shape is locked and the data model supports it from day one. Full behaviour is Stage B.

**Stage A shape (built when auth lands):**
- `DELETE /me` — session-authed, CSRF-required. Deletes the caller's `auth/models.py::User` row. Cascades (via SQL `ON DELETE CASCADE` on FKs) to `owned_games`, `playtime_snapshots`, and `player_summary`.
- Redis keys for the user are flushed. **User-keyed** namespaces (`quota:{steam_id}`, `ratelimit:{scope}:{steam_id}`) enumerate and delete by prefix. **Session-keyed** namespaces (`nonce:{session_id}`, `csrf:{session_id}`) are flushed transitively by `session.py::destroy_session()` before user-row deletion. **IP-keyed** ratelimit counters are not flushed; they expire on TTL and flushing them would affect other users sharing the NAT.
- No export endpoint at Stage A. Friend testers can ask.

**Stage B adds:**
- `GET /me/export` — bundled JSON of the user's data.
- Soft-delete window (e.g. 7 days) before the hard cascade.
- Email confirmation of destructive actions.
- Cascade to Stage-B-only data: LLM narrations, Stripe customer record, email suppression-list entry.

**Trigger to full Stage B.** Public signups; or first payment (Stripe customer data is a regulated class).

### 5.5 Cloudflare WAF + bot mitigation

**Stage B scope.** Once the Tailnet perimeter drops, Hyperion is on the open internet. Cloudflare in front for TLS termination, rate-limit fallback (outside our `ratelimit:` namespace), WAF rules for OWASP top-10 classes, bot-fight mode, DDoS mitigation. Stage B additionally requires `security.ratelimit.redis_limiter` to read client IPs from `X-Forwarded-For` via a configured trusted-proxy list (Cloudflare's published ranges), not the raw header — the Stage A limiter reads `request.client.host` directly, which is correct behind Tailscale but forgeable behind a proxy.

**Trigger to Stage A.** First DNS record pointing at the VPS's public IP. (Tailscale MagicDNS hostnames are technically public DNS records; the trigger is specifically a record resolving to the VPS's public IP.) The "Tailnet-only → public + Cloudflare" change is one config + DNS cutover; it lands before the first friend tester invites a non-tester.

## 6. Out-of-repo items

These live on the VPS or in Dennie's account management, not in this repository. Listed so they don't drift out of mind.

- **VPS SSH hardening.** Key-only auth (no password), non-default port, `fail2ban`, UFW restricting inbound to Tailscale-assigned interfaces only. Not automated via IaC at Stage A; runbook in Dennie's personal notes. Revisit with Ansible/Terraform at Stage B.
- **Cloudflare DNS + proxy setup.** DNS records, proxy toggles, WAF rules, TLS provisioning. Handled in the Cloudflare dashboard when §5.5 triggers. `docs/cloudflare.md` will document the config at that point; today it's a placeholder.

## 7. A → B security gate

Mirrors the product gate from design-spec §2/§8 (≥3 acted-on recommendations). **Every item below must be checked before the first public signup.** A tester invite counts as a public signup if the invitee isn't on the Tailnet.

### Code & test gates
- [ ] All 8 hostile OpenID fixtures pass (`backend/tests/auth/test_openid_hostile.py`) — **D3 hard gate.**
- [ ] Session lifecycle tests pass (`test_session.py`) — fixation, idle + absolute expiry, logout invalidation.
- [ ] Rate limiter passes both unit tests (`test_ratelimit.py`) **and** a scripted load test simulating 10× peak traffic with correct per-user isolation.
- [ ] Secret-leak test green across happy + every failure path (`test_no_secret_leak.py`).
- [ ] CSRF coverage: every state-changing route, in tests, returns 403 without a valid token.
- [ ] Authorization test: user A cannot retrieve user B's data via any endpoint, even with injected `steam_id` parameters.
- [ ] DNA card XSS fixtures green (`dna-card-xss.spec.ts`) — authenticated render. Share-route fixtures gate separately when 4.6's deferred note ships.

### Deployment gates
- [ ] No Postgres port on any public IP. Verified by `nmap` of the deployed VPS's public interface.
- [ ] No Redis port on any public IP. Same verification.
- [ ] Redis authentication verified end-to-end: `redis-cli -a $REDIS_PASSWORD ping` succeeds AND `redis-cli ping` (no auth) is refused. Paired check — catches the healthcheck-vs-server-config mismatch class where one pass masks the other's failure.
- [ ] Dev defaults rotated: `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `SESSION_SECRET`, `NONCE_SECRET`, `CSRF_SECRET` all rotated from `.env.example` values. Prior sessions flushed from Redis.
- [ ] CSP deployed and no unexpected report-only violations for 7 days.
- [ ] HSTS deployed (once TLS is Cloudflare-terminated rather than Tailscale-terminated).

### Scanning gates
- [ ] gitleaks green on main for the last 30 commits.
- [ ] pip-audit + npm-audit green on main with no outstanding high-severity items.
- [ ] Dependabot PRs older than 14 days all triaged.

### Perimeter transition gates
- [ ] Cloudflare in front (§5.5); WAF rules committed; bot-fight mode on.
- [ ] SSH hardening confirmed per §6.
- [ ] Backup restore tested at least once on a non-production database (deliverable 8 README note).

### Governance gate
- [ ] This document reviewed and every deferred Stage B item either implemented or re-justified as deferred past the gate.
- [ ] Design spec §10 updated with any risks promoted from Stage B to active.

## 8. Maintenance

**Living-doc rule.** Any PR that adds a new endpoint, external integration, data class, secret, or dependency with security surface must touch SECURITY.md — adding a subsection under §4, expanding an existing one, or moving an item between §4 and §5. "No change needed" is allowed but must be stated in the PR description, not implied.

**Cadence.** Per PR when relevant; additionally a walkthrough review before every stage transition.

**Review ownership at Stage A.** Solo — Dennie reviews own work. This is a known limitation, not a mitigated one. The Stage B gate in §7 requires a second-pair review on any security-affecting PR before public signups; until a second author exists, Stage B does not open.

**When this doc and the code disagree.** Per §1: SECURITY.md wins. Code is updated to match and the re-align PR lands within one working day of the discovery. Never the other way around; never let code silently drift.
