# PR 2 — Steam OpenID Auth + Users Table

**Date:** 2026-04-17
**Status:** Approved, ready for implementation plan
**PR scope:** Stage A, single user, builds real OpenID flow that will carry forward into Stage B unchanged.

## 1. Goal

Log a user in with their Steam account and carry that identity across HTTP requests. On success, we have:

- A Steam-verified `steam_id` persisted in a `users` table.
- A session cookie bound to a Redis-stored session record.
- A `/me` endpoint any authenticated route can rely on.
- A working "Sign in with Steam" button on the Next.js frontend.

This PR does **not** fetch Steam profile data (persona name, avatar) — that lives in the ingestion work in PR 3.

## 2. Security requirements (non-negotiable)

Every one of these is a spec requirement, not aspirational. Tests must cover each.

| # | Requirement |
|---|---|
| SR1 | Every callback is re-verified via `openid.mode=check_authentication` POST to `https://steamcommunity.com/openid/login`. Reject on any response other than `is_valid:true`. |
| SR2 | Login CSRF: on `/auth/steam/login`, set a short-lived (10 min) signed cookie with a random nonce. Embed it in `openid.return_to`. Reject any callback whose nonce is missing, expired, or mismatched. |
| SR3 | `openid.return_to` must byte-exactly match the URL sent to Steam. |
| SR4 | Trust only fields listed in `openid.signed`. Ignore all other params. |
| SR5 | Session cookie flags: `HttpOnly`, `SameSite=Lax`, `Secure=True` outside dev, `Path=/`, `Max-Age` matching session TTL. |
| SR6 | Logout endpoint accepts `POST` only. Never `GET`. |
| SR7 | No `next=` parameter. Always redirect to `/` after successful login. |
| SR8 | Callback failures redirect to `/?error=auth_failed`. Never leak internal error details to the client. |
| SR9 | `openid.claimed_id` must start exactly with `https://steamcommunity.com/openid/id/`. Extract the trailing digits, validate as a 64-bit positive integer. Reject anything else. |
| SR10 | Rate-limit the callback: Redis-backed counter, max 10 callback hits per IP per minute. |

## 3. Architecture

```
Browser
  │  GET /auth/steam/login
  ▼
FastAPI ──┐ set nonce cookie (10 min, signed)
          │ 302 → steamcommunity.com/openid/login?...&return_to=...
          ▼
       Steam
          │ user signs in
          │ 302 → /auth/steam/callback?openid.*
          ▼
FastAPI ──┐ validate nonce cookie, return_to, openid.signed
          │ POST Steam /openid/login (check_authentication)
          │ on is_valid:true: upsert user, create Redis session
          │ set session cookie, 302 → /
          ▼
Browser  │ SWR calls /me on mount → 200 {steam_id}
```

### Module layout

```
backend/src/hyperion/
  auth/
    __init__.py
    steam_openid.py    # pure functions: build_login_url, parse_callback, verify
    sessions.py        # Redis session store: create, read, delete, refresh TTL
    nonce.py           # signed nonce cookie helpers
    deps.py            # FastAPI dependency: require_session → (steam_id, session)
    routes.py          # /auth/steam/login, /auth/steam/callback, /auth/logout
    rate_limit.py      # Redis-backed per-IP counter
  users/
    __init__.py
    models.py          # SQLAlchemy User model
    repo.py            # upsert_user, get_user
  routes/
    me.py              # /me
migrations/            # Alembic
  env.py
  versions/
    0001_create_users.py
```

## 4. Data model

```sql
CREATE TABLE users (
  steam_id       BIGINT PRIMARY KEY,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_login_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

- `steam_id` is the natural key. No surrogate UUID.
- On successful login: `INSERT ... ON CONFLICT (steam_id) DO UPDATE SET last_login_at = NOW()`.

Redis session record:

```
Key:   session:{uuid4}
Value: JSON {"steam_id": 76561198..., "created_at": "2026-04-17T..."}
TTL:   session_ttl_seconds (default 30 days), refreshed on each authenticated request
```

## 5. OpenID implementation: manual, not library

`python3-openid` is unmaintained. Steam OpenID 2.0 is a small, well-defined subset — a hand-rolled module under 100 lines with full test coverage is lower-risk than pulling a stale dependency.

`hyperion.auth.steam_openid` exposes:

- `build_login_url(realm: str, return_to: str) -> str` — constructs the 302 target URL.
- `parse_callback(params: Mapping[str, str]) -> CallbackData` — extracts signed fields, validates prefix on `claimed_id`, returns typed data or raises `InvalidCallback`.
- `async verify(params: Mapping[str, str], http: AsyncClient) -> bool` — re-POSTs to Steam with `openid.mode=check_authentication`, returns `True` iff response contains `is_valid:true`.

Pure functions + one async side-effect. Trivially testable.

## 6. Backend endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/auth/steam/login` | Generate nonce, set signed nonce cookie, 302 to Steam |
| GET | `/auth/steam/callback` | Validate nonce + `return_to` + `openid.signed`, call Steam `check_authentication`, upsert user, create session, 302 to `/` |
| POST | `/auth/logout` | Delete Redis session record, clear cookie, 204 |
| GET | `/me` | 200 `{steam_id, last_login_at}` or 401 |

Protected routes use a `require_session` FastAPI dependency that reads the session cookie, looks up Redis, refreshes TTL, and injects `CurrentUser(steam_id: int)` or raises `HTTPException(401)`.

## 7. Frontend

- **`<SignInButton />`** — anchor tag to `/auth/steam/login`. Full-page navigation, not fetch (we need the browser to follow the redirect to Steam and back).
- **`<LogoutButton />`** — `POST` to `/auth/logout` with `credentials: 'include'`, then `window.location.reload()`.
- **`useSession()`** — SWR query of `/me` returning `{steamId} | null`. Revalidates on focus.
- **Home page** — renders `<SignInButton />` when `useSession()` is null, `<LoggedInView />` otherwise. `<LoggedInView />` just shows `steam_id` as text for this PR; polished UI comes in PR 3.
- **`apiFetch`** — gets `credentials: 'include'` so the session cookie is sent cross-origin from `localhost:3000` to `localhost:8000`.

## 8. Configuration additions (backend `Settings`)

```python
steam_openid_realm: str = "http://localhost:8000"
steam_openid_return_to: str = "http://localhost:8000/auth/steam/callback"
session_ttl_seconds: int = 60 * 60 * 24 * 30    # 30 days
session_cookie_name: str = "hyperion_session"
session_cookie_secure: bool = False              # override True in prod env
nonce_cookie_name: str = "hyperion_auth_nonce"
nonce_ttl_seconds: int = 600                     # 10 minutes
session_secret: str                              # required — app refuses to start without it
```

`session_secret` has no default. Missing value → startup error. `.env.example` documents a dev placeholder with a comment that it must be rotated for any non-local deployment.

## 9. Testing

### Unit (pure functions, no I/O)

- `build_login_url` produces the correct URL for given realm + return_to.
- `parse_callback` extracts only fields listed in `openid.signed`.
- `parse_callback` rejects `claimed_id` with wrong prefix.
- `parse_callback` rejects non-numeric or non-64-bit `steam_id`.
- Nonce signing round-trips; tampered nonce rejected; expired nonce rejected.

### Integration (FastAPI + mocked Steam)

Using `httpx.MockTransport` to stub Steam's `check_authentication` endpoint:

- Happy path: valid signature → session created, cookie set with correct flags (`HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` matching TTL), `/me` returns 200.
- Steam responds `is_valid:false` → 302 to `/?error=auth_failed`, no session.
- Missing nonce cookie → rejected.
- Tampered nonce → rejected.
- Expired nonce → rejected.
- `return_to` mismatch → rejected.
- Malformed `claimed_id` → rejected.
- Unsigned field injection (param not in `openid.signed`) → ignored.
- Rate limit trips at 11th callback from same IP in one minute.

### Session store (Redis — real, not mocked)

- Create → read returns same payload.
- Read refreshes TTL.
- Delete removes key.
- Reading non-existent key returns `None`.

### `/me`

- With valid session cookie → 200 and correct `steam_id`.
- Without cookie → 401.
- With tampered cookie → 401.
- With cookie for deleted session → 401.

## 10. Error paths

| Condition | Response |
|---|---|
| Steam returns `is_valid:false` | 302 `/?error=auth_failed` |
| Nonce cookie missing/expired/mismatched | 302 `/?error=auth_failed` |
| `return_to` mismatch | 302 `/?error=auth_failed` |
| `claimed_id` malformed | 302 `/?error=auth_failed` |
| Redis unreachable during session create | 500 with generic message; exception logged server-side via stdlib `logging` |
| Rate limit exceeded | 429 with `Retry-After` header |

The frontend reads `?error=auth_failed` on the home page and renders a toast; the actual error detail stays server-side.

## 11. Out of scope for PR 2

- Steam Web API calls (persona name, avatar, owned games) — PR 3 ingestion.
- Content Security Policy + security headers middleware — follow-up PR, worthwhile but not blocking.
- Multi-device session management UI — Stage B.
- Login event log table — Stage B. `last_login_at` suffices.
- Admin/role system — not needed until Stage B Pro tier.
- CSRF tokens on logout (SameSite=Lax + POST-only is sufficient at this scale).

## 12. Open items for the implementation plan

- Alembic async config boilerplate (pick a canonical pattern now so PR 3 doesn't reinvent).
- Exact `httpx.AsyncClient` lifecycle for the Steam verification call (app-scoped singleton or per-request client?).
- Frontend error toast implementation — minimal inline component vs. pulling a toast library.
