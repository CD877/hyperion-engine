# GOG connection

This private connector imports GOG evidence into the existing Hyperion account from the user's **public GOG profile**, with no credential. GOG publishes no third-party API for this; the lane follows the behavioural contract verified on 2026-10-19 from Playnite's MIT connectors (`docs/superpowers/reviews/2026-10-19-playnite-donor-dissection.md`): a public profile exposes per-game playtime and last session at `https://www.gog.com/u/{username}/games/stats?page={n}` and per-game achievements with unlock times inside the HTML of `https://www.gog.com/u/{username}/game/{gameId}?sort=user_unlock_date&sort_user_id={userId}`. This is tolerated-unofficial website access: read-only, the user's own linked profile only, never population scraping, one paced request at a time. The lane mirrors `docs/runbooks/xbox-connection.md`; where the two differ it is because GOG needs a username instead of a sign-in.

## Human dependencies before a live import works

1. **A GOG username with a public profile.** On gog.com: *Privacy & settings → Profile visibility → Public* (games and achievements visible). The username is the profile slug in `https://www.gog.com/u/{username}`; the connect form accepts `[A-Za-z0-9][A-Za-z0-9_.-]{2,63}` only.
2. **Saved live pages for the parser fixtures.** `backend/tests/gog/fixtures/` holds reconstructions of the documented shapes, not captured pages. Save one stats page and one game page from the owner's profile and replace them (keep the synthetic user id and names, see the fixtures README) so the parsers are proven against real markup. The owner's username is needed for this.
3. **Apply migration 0018** (after the Xbox migration 0017) explicitly using the private deployment backup/stop/migrate procedure, then restart API and worker.
4. Nothing else: no app registration and no key. `GOG_TOKEN_KEY` is reserved for the private-profile fallback below and may stay empty.

Private-profile fallback (seam only, not implemented): Playnite's private route uses the gog.com website session (cookies from a webview login) to call `https://gameplay.gog.com/clients/{galaxyClientId}/users/{userId}/achievements` (bearer; `date_unlocked`, `rarity`, `rarity_level_slug`) and `https://embed.gog.com/user/data/games` (owned ids). The worker only talks to a `Provider` protocol (`profile`, `games`, `achievements`); a second implementation can seal that session cookie under `GOG_TOKEN_KEY` (the `gog_connections.credentials` column and `service.seal/unseal` already exist for it) without touching the worker or routes.

## Connect

Open the profile page (`/dna#gog`), enter the GOG username and press *Connect GOG*. The server validates the username against the strict pattern before any network call, reserves the connection (120-second window, a newer attempt supersedes an abandoned one), fetches `https://www.gog.com/u/{username}` and reads `window.profilesData.currentUser` for the numeric `userId` and canonical `username` (the page must describe the requested profile, never the viewer), refuses profiles marked private (`hook-test="isPrivate"`), then fetches stats page 1 to prove the games stats are public. On success it stores `account_id` (numeric user id) and `online_id` (username) and queues both streams. Nothing is sealed; `credentials` stays `NULL`.

Fixed outcomes: `invalid_username` (400, before any request), `private_profile` (400), `profile_not_found` (400), `malformed_response` (400), `different_gog_account` (409, disconnect first), `connection_busy` (409), `provider_rate_limited` / `provider_unavailable` (503). Each failure releases the reservation so a retry is not held up.

## What is imported

- Games (`/games/stats?page=n`, JSON): game id, title, URL, achievement-support flag, playtime in minutes and last session. Stored as kind `game` keyed by game id. **Absent playtime is stored as `null` (unknown), never 0**; GOG returns an empty stats array for games without stats. One dated observation per game per day is kept as kind `timepoint` for 90 days.
- Achievements per game (`/game/{gameId}?sort=user_unlock_date&sort_user_id={userId}`, HTML with `window.profilesData.achievements = [...]`): achievement key (falls back to `achievementKey`, then `id`), achievement id, name, description, visibility, `isUnlocked`, `unlockDate` (unix seconds) and rarity percent plus rarity level. Stored as kind `achievement` keyed `gameId:achievementKey`. Games whose stats page says `achievementSupport: false` are skipped without a request.

### Timestamp quarantine

Every `unlockDate` and `lastSession` passes through `quarantine_unlock_time`. Values in the future (beyond a five-minute skew), before GOG.com opened on 2008-09-01, at epoch zero (including negative seconds), missing, or unparseable are stored as `null` with the reason in `unlock_time_quarantine` / `last_session_quarantine` (`future`, `before_gog`, `epoch_zero`, `missing`, `unparseable`). The unlock itself still counts; only its timing can never reach session inference. The panel reports how many unlock times were withheld.

GOG reporting is partial. Playtime comes from GOG Galaxy session tracking and is missing for games played without Galaxy; achievement dates are unlock events, not play sessions; a public profile does not prove current ownership of a game.

## Operations and failure handling

The existing worker runs one bounded GOG page per iteration after the PSN and Xbox pages. Two streams with separate checkpoints and schedules: `games` (stats pages until the declared page count or an empty page) and `achievements` (its own stats walk, so it never depends on the other stream, then one game page per lease). Checkpoints are kept per page and per game, so a resumed job never refetches completed work. A changed page shape (`malformed_response`) or an unavailable page (`private_or_unavailable`) fails that single game: the stream moves on and finishes as `partial` with that code. `private_profile`, `profile_not_found`, `malformed_response` on the stats walk, and five consecutive failures block the stream for a day; `provider_rate_limited` and `provider_unavailable` re-queue with exponential backoff (up to an hour). Repeated page keys are refused rather than looped, and the walk is capped at 200 pages.

Politeness: the client sends one request at a time with a one-second minimum interval (`GogClient(pace_seconds=...)`), a descriptive `User-Agent`, clears its cookie jar before every public read so no website session ever rides along, and treats a redirect away from `www.gog.com/u/...` as "not public". Connection-wide 120-second leases serialize the two streams; account generation, connection ID, connect attempt and lease tokens fence every commit after erasure, disconnect or reconnect. External calls never hold database locks.

`GET /connections/gog` returns status, counts (`game`, `achievement`, `timepoint`, `unlocked`, `quarantined_unlocks`), the 50 most recently played games and the ten latest unlocked achievements with their game title. `GET /connections/gog/evidence?kind=game|achievement|timepoint&after=...` exposes paginated normalized records to the authenticated owner. Every route requires the captured account incarnation; `POST`, `POST /sync` and `DELETE` also require CSRF and share the PSN/Xbox rate limits (5/min). Private export includes evidence and connection metadata, excluding `credentials` and the connect-attempt/lease fields; erasure removes everything with the owner.

Diagnostics: `gog.provider.response` events carry an allowlisted stage (`profile`, `stats`, `achievements`), HTTP status, body class (`object`, `html`, `non_json`, `oversized`), the types of fixed expected JSON fields (`_embedded`, `page`, `pages`, `total`, `limit`) and whether the HTML markers (`currentUser`, `achievements`, `isPrivate`) are present. They never log URLs with usernames, page bodies, cookies, user ids, titles or achievement names.

## Verification

Run `tests/gog` using the disposable test database runbook (`docs/runbooks/disposable-test-data.md`), plus `frontend/src/components/gog-panel.test.tsx`, typecheck and lint. A synthetic provider does not establish live GOG availability: the request shapes follow Playnite's connector and the fixtures are reconstructions, unverified against live gog.com until the owner's public username is used once. Record real counts, stream status and any `malformed_response` after the first live import; never save the profile's user id in the verification record.

## Not yet integrated (second PR, after the game-identity layer lands)

GOG evidence is stored and shown but does not yet reach recommendations. The follow-up edits are `backend/src/hyperion/profile/connected.py` (generalise connected history beyond PSN so GOG games and unlocks contribute), the platform filter in `backend/src/hyperion/recommender/retrieval.py`, and catalog cross-platform columns for GOG. All three were deliberately left untouched here.
