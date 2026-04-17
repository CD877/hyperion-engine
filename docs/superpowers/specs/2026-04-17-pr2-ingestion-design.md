# PR 2 — Ingestion Foundation

**Date:** 2026-04-17
**Status:** Approved, ready for implementation plan
**PR scope:** First working data pipeline. Pulls the author's Steam data (library + recently played + player summary) into Postgres via a CLI command, with the transaction and snapshot plumbing in place to support every downstream module.

## 1. Goal

Run `uv run python -m hyperion.ingestion` and end up with:

- A populated `player_summary` row for the author's steam_id.
- Per-game rows in `owned_games` with total and per-platform playtime, plus `playtime_2weeks` merged in from recently-played.
- An append-only snapshot row per owned game in `playtime_snapshots` tagged with the run's `snapshot_at` timestamp.

The ingestion runs idempotently (safe to re-run), rolls back cleanly on any error, and never leaks the Steam API key into logs, errors, or the database.

## 2. Security requirements (non-negotiable)

Every one of these is a spec requirement, not aspirational. Tests must cover each.

| # | Requirement |
|---|---|
| SR1 | `STEAM_API_KEY` is required — app refuses to start if missing or empty. Never logged, never echoed in error messages or exception details. |
| SR2 | `STEAM_ID` validated as a 64-bit positive integer (`1 ≤ value < 2^63`) at startup. Reject anything else. |
| SR3 | All Steam calls use HTTPS. The client rejects HTTP URLs. |
| SR4 | Response parsing is defensive: unexpected shape, missing fields, or malformed JSON raises a typed `SteamApiError` with no part of the raw response or key embedded in the message. |
| SR5 | Logs capture counts, endpoint names, status codes, and timings only — never raw payloads, never the API key. A log formatter masks the `key=` query param so accidental URL logs are safe. |
| SR6 | No external input reaches SQL as a string literal. All DB writes use parameterized SQLAlchemy. No f-string SQL anywhere. |
| SR7 | Alembic migrations run only when explicitly invoked (`alembic upgrade head`). The FastAPI process does not auto-migrate on startup. |

## 3. Architecture

```
CLI: uv run python -m hyperion.ingestion
        │
        ▼
┌──────────────────────────────────────────────────┐
│  runner.ingest_once(steam_id)                    │
│    │                                             │
│    ├─► client.get_owned_games(steam_id)          │
│    ├─► client.get_recently_played(steam_id)      │
│    ├─► client.get_player_summary(steam_id)       │
│    │                                             │
│    ▼ all three succeed, or exception → rollback  │
│   store.write_ingestion(owned, recent, summary)  │
│      │ single DB transaction:                    │
│      │   upsert player_summary                   │
│      │   upsert owned_games (w/ 2-week playtime) │
│      │   insert playtime_snapshots rows          │
│      ▼                                           │
│   return IngestionReport(counts, elapsed)        │
└──────────────────────────────────────────────────┘
```

All rows written in a single run share the same `snapshot_at` timestamp (generated once at the top of `ingest_once`). That timestamp is the grain of the history table.

## 4. Module layout

```
backend/src/hyperion/
  ingestion/
    __init__.py
    client.py         # SteamApiClient: httpx wrapper, tenacity retries, log masking
    parsers.py        # pure: parse_owned_games, parse_recently_played, parse_player_summary
    store.py          # write_ingestion(session, snapshot_at, owned, recent, summary)
    runner.py         # ingest_once(steam_id) orchestrates fetch + store
    __main__.py       # CLI entrypoint
    errors.py         # SteamApiError, IngestionError
  models/
    __init__.py       # SQLAlchemy declarative Base
    player_summary.py
    owned_game.py
    playtime_snapshot.py
migrations/
  env.py              # async Alembic config
  versions/
    0001_ingestion_schema.py
```

`ingestion/` is self-contained: no imports from `routes/`, no FastAPI types. It's callable from a CLI, from tests, and later from an HTTP handler without code changes.

## 5. Data model

```sql
CREATE TABLE player_summary (
  steam_id       BIGINT PRIMARY KEY,
  persona_name   TEXT NOT NULL,
  avatar_url     TEXT NOT NULL,
  profile_url    TEXT NOT NULL,
  last_logoff    TIMESTAMPTZ,                 -- nullable; Steam may omit
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE owned_games (
  steam_id                      BIGINT NOT NULL,
  app_id                        INTEGER NOT NULL,
  playtime_forever              INTEGER NOT NULL DEFAULT 0,  -- minutes
  playtime_windows_forever      INTEGER NOT NULL DEFAULT 0,
  playtime_mac_forever          INTEGER NOT NULL DEFAULT 0,
  playtime_linux_forever        INTEGER NOT NULL DEFAULT 0,
  playtime_deck_forever         INTEGER NOT NULL DEFAULT 0,
  playtime_2weeks               INTEGER,                     -- null when not in recently-played
  rtime_last_played             TIMESTAMPTZ,                 -- null when Steam returned 0
  updated_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (steam_id, app_id)
);
CREATE INDEX idx_owned_games_steam_id ON owned_games (steam_id);

CREATE TABLE playtime_snapshots (
  id               BIGSERIAL PRIMARY KEY,
  steam_id         BIGINT NOT NULL,
  app_id           INTEGER NOT NULL,
  snapshot_at      TIMESTAMPTZ NOT NULL,
  playtime_forever INTEGER NOT NULL,
  playtime_2weeks  INTEGER,
  rtime_last_played TIMESTAMPTZ,
  UNIQUE (steam_id, app_id, snapshot_at)
);
CREATE INDEX idx_snapshots_steam_app_time
  ON playtime_snapshots (steam_id, app_id, snapshot_at DESC);
```

No foreign keys to a catalog table — `app_id` is a bare integer. The catalog lands in a later PR and will backfill.

## 6. Steam API client (`client.py`)

- Long-lived `httpx.AsyncClient` entered as an async context manager (`async with SteamApiClient() as c`).
- Base URL `https://api.steampowered.com/`.
- Refuses to build a request URL that isn't `https://`.
- Three methods:
  - `get_owned_games(steam_id: int) -> list[OwnedGameRow]`
  - `get_recently_played(steam_id: int) -> dict[int, int]`  (`{app_id → playtime_2weeks_minutes}`)
  - `get_player_summary(steam_id: int) -> PlayerSummaryRow`
- Timeouts: 10s connect, 30s read (config-driven).
- Retries via `tenacity`: on `httpx.HTTPStatusError` for 5xx and 429, and on `httpx.TransportError`. Max 3 attempts, exponential backoff (1s → 2s → 4s).
- Log masking: the `key=` query param is replaced with `key=***` in any log line emitted by the client. Unit test asserts the key string never appears in captured logs across happy and failure paths.

## 7. Parsers (`parsers.py`)

Pure functions. Each takes a `dict` (parsed JSON) and returns typed domain objects, or raises `SteamApiError` with a sanitized message.

- `parse_owned_games(payload) -> list[OwnedGameRow]` — validates `response.game_count` and `response.games`, extracts per-game fields, converts `rtime_last_played=0` to `None`, converts non-zero to UTC `datetime`.
- `parse_recently_played(payload) -> dict[int, int]` — returns `{app_id: playtime_2weeks}`. When `response.games` is absent or empty, returns `{}`.
- `parse_player_summary(payload) -> PlayerSummaryRow` — validates `response.players` has exactly one entry, extracts persona_name, avatar_url (use `avatarfull`), profile_url, last_logoff (nullable).

Defensive style: every field access uses `.get(...)` with explicit type checking. Missing required fields → `SteamApiError("malformed <endpoint> response")` with no value interpolation.

## 8. Store (`store.py`)

```python
async def write_ingestion(
    session: AsyncSession,
    snapshot_at: datetime,
    owned: list[OwnedGameRow],
    recent: dict[int, int],
    summary: PlayerSummaryRow,
) -> None:
    ...
```

Inside the caller's transaction:

1. `INSERT ... ON CONFLICT (steam_id) DO UPDATE SET persona_name = EXCLUDED.persona_name, ... , updated_at = NOW()` on `player_summary`.
2. For each owned game, merge `playtime_2weeks` from `recent` (None if not present), then `INSERT ... ON CONFLICT (steam_id, app_id) DO UPDATE ...`.
3. Single bulk `INSERT` into `playtime_snapshots` for every owned game with the shared `snapshot_at`.

The function never commits — the caller's `async with session.begin():` commits on success or rolls back on exception.

## 9. Runner + CLI

```python
# runner.py (pseudocode)
async def ingest_once(steam_id: int) -> IngestionReport:
    start = time.monotonic()
    snapshot_at = datetime.now(UTC)
    async with SteamApiClient() as client:
        owned = await client.get_owned_games(steam_id)
        recent = await client.get_recently_played(steam_id)
        summary = await client.get_player_summary(steam_id)
    async with get_sessionmaker()() as session:
        async with session.begin():
            await write_ingestion(session, snapshot_at, owned, recent, summary)
    return IngestionReport(
        snapshot_at=snapshot_at,
        game_count=len(owned),
        recent_count=len(recent),
        elapsed_ms=int((time.monotonic() - start) * 1000),
    )
```

```python
# __main__.py  — invoked as: uv run python -m hyperion.ingestion
# Reads steam_id from settings, runs ingest_once, prints the report as one line.
```

The CLI exits 0 on success, 1 on any `SteamApiError` or `IngestionError`, printing the error class and masked message.

## 10. Config additions (backend `Settings`)

```python
steam_api_key: str                          # required, no default; app refuses to start if missing
steam_id: int                               # required; validated as 64-bit positive integer
steam_api_base_url: str = "https://api.steampowered.com"
steam_http_timeout_connect_s: float = 10.0
steam_http_timeout_read_s: float = 30.0
```

A pydantic `field_validator` on `steam_id` enforces `1 ≤ value < 2^63`. `steam_api_key` has `repr=False` (or equivalent) so it never appears in accidental `Settings()` string representations.

## 11. Alembic setup

- Async-compatible `env.py` that reads `database_url` from `Settings`.
- First migration `0001_ingestion_schema.py` creates the three tables plus indexes above.
- `alembic upgrade head` becomes a documented step in the backend README (first-run checklist).
- Migration never runs implicitly from the FastAPI app or the ingestion CLI (SR7).

## 12. Testing

### Unit — parsers (no I/O)

- Valid `GetOwnedGames` payload → correct list of rows; `rtime_last_played=0` becomes `None`; non-zero becomes aware UTC datetime.
- Valid `GetRecentlyPlayedGames` → correct `{app_id → playtime}` map.
- Empty recently-played (missing `games` key) → `{}`.
- Valid `GetPlayerSummaries` → correct row; missing optional `lastlogoff` → `None`.
- Malformed payloads (missing `response`, wrong types, extra/missing keys) → `SteamApiError` with sanitized message.

### Unit — log masking

- Client emits log lines containing the request URL; the API key string never appears in captured `caplog` output across happy path and every failure path (5xx, 4xx, transport error, bad JSON).

### Integration — with httpx `MockTransport` + real Postgres (Docker)

- Happy path: three mocked endpoints → one ingestion run → DB has expected rows in `player_summary`, `owned_games`, `playtime_snapshots`. `playtime_2weeks` is correctly merged from recently-played into owned_games.
- Transient failure: first attempt at `GetOwnedGames` returns 503, retry succeeds → ingestion completes.
- Permanent failure: `GetOwnedGames` returns 500 on all retries → `SteamApiError` raised, no DB writes (verified by row counts before/after).
- Partial run failure: `GetPlayerSummaries` raises → transaction rolls back entirely; `owned_games` from the same run is not persisted.
- Idempotent re-run: second run with a different `snapshot_at` appends a new snapshot set and updates `updated_at` on existing rows. No duplicates in `owned_games`.
- Same-instant collision: running twice at an identical `snapshot_at` is a no-op-or-raise on the second (unique constraint).

### Config

- Missing `STEAM_API_KEY` → app refuses to start, error message does not echo config values.
- Invalid `STEAM_ID` (string, `0`, negative, `>= 2^63`) → validation error at startup.

## 13. Error paths

| Condition | Behavior |
|---|---|
| Steam 5xx or 429 | Retry up to 3 times with exponential backoff. Exhausted → `SteamApiError`; no DB transaction opened. |
| Steam 4xx (other) | No retry. `SteamApiError` immediately. |
| Malformed JSON or bad shape | `SteamApiError`. No DB writes. |
| Network timeout / transport error | Counts as transport error — retried. Final failure → `SteamApiError`. |
| Postgres unavailable | `IngestionError` from the sessionmaker. Connection error details are logged but credentials never appear. |
| Unique violation on `playtime_snapshots` | Run treated as a no-op duplicate and rolled back. |

## 14. Out of scope for PR 2

- Achievements (`GetPlayerAchievements`) — later PR.
- Per-game stats (`GetUserStatsForGame`) — later.
- Catalog table / global Steam game metadata — separate PR.
- OpenID login + users table — deferred; see `2026-04-17-pr2-steam-auth-design.md`.
- HTTP endpoint to trigger ingestion — wait for UI reason.
- Scheduled / background ingestion — Stage B.
- Redis caching of Steam responses — when we have a frequency reason.

## 15. Open items for the implementation plan

- `httpx.AsyncClient` lifecycle: currently one client per ingestion run (fine). Consider whether to reuse across runs in a future scheduler PR.
- Pydantic `repr=False` syntax vs. `SecretStr` wrapping for `steam_api_key` — pick one canonical approach during implementation.
- Exact structure of `IngestionReport` (dataclass vs. pydantic model) — either is fine; choose during implementation.
