# Xbox connection

This private connector imports Xbox Live evidence into the existing Hyperion account. There is no official third-party Xbox Live API; Hyperion uses the self-brokered route documented by the [xbox-webapi-python](https://github.com/OpenXbox/xbox-webapi-python) community client, verified on 2026-10-19: a Microsoft OAuth sign-in through Hyperion's own Entra application, then `user.auth.xboxlive.com` and `xsts.auth.xboxlive.com` token derivation, then the achievements and user-stats endpoints. It is not a Microsoft-approved public integration, and access may change. The lane mirrors `docs/runbooks/playstation-connection.md`; where the two differ it is because Xbox uses a redirect sign-in instead of a pasted token.

## Human dependencies before live sign-in works

1. **Entra application** (preferred; Hyperion holds the sealed token, same posture as PSN). In the Azure portal register an app with *Personal Microsoft accounts only*, add a Web redirect URI equal to `XBOX_REDIRECT_URI` (default `http://localhost:8000/connections/xbox/callback`, the backend origin, not the frontend), and create a client secret. Scopes requested at sign-in are `XboxLive.signin XboxLive.offline_access`. Write `XBOX_CLIENT_ID` and `XBOX_CLIENT_SECRET` into the protected runtime environment without printing them. Copy the secret's **Value**, never its Secret ID (a GUID); Microsoft rejects the ID.
   - **Run the private package on `http://localhost`, not `http://127.0.0.1`.** Entra's Web platform accepts plain http only for `localhost`. Registering `http://127.0.0.1/...` under *Mobile and desktop* instead makes Microsoft treat the app as a public client, and the code exchange then fails with `invalid_request` because Hyperion sends the secret (verified 2026-10-19). Set `PRIVATE_API_URL=http://localhost:8000`, `FRONTEND_URL=http://localhost:3000`, the Steam realm/return URL and `XBOX_REDIRECT_URI` on that same name, and rebuild the web image (its API URL is fixed at build time). The config checker accepts `localhost` only for a loopback bind and only when API and web share the name, because session cookies are host-only. Sign in to Hyperion again at the new origin.
2. **`XBOX_TOKEN_KEY`**: a dedicated random Fernet key, generated with `cryptography.fernet.Fernet.generate_key()` and written directly to the protected file. Empty disables Xbox linking without affecting Steam or PSN. Changing it requires reconnecting accounts.
3. **A gamertag to test with**, on an adult Microsoft account that has an Xbox profile. XSTS refuses child accounts (`xbox_adult_account_required`) and accounts with no Xbox profile (`xbox_profile_required`).
4. Entra accepts `http://` redirect URIs only for `localhost`/`127.0.0.1`; if the package is
   bound to a LAN address (`docs/runbooks/lan-access.md`), do the one-time Xbox connect on the
   PC with the loopback configuration or add TLS.
5. Apply migration 0017 (after the game-identity migration 0016) explicitly using the private deployment backup/stop/migrate procedure, then restart API and worker.

Alternative if the Entra registration is not available: an [OpenXBL](https://xbl.io) API key (`X-Authorization` header, 150 requests/hour free tier). The worker only talks to a `Provider` protocol (`refresh`, `titles`, `achievements`, `stats`), so an OpenXBL provider can be swapped in behind it; its `refresh` is a no-op and connect becomes a pasted-key flow like PSN's. That provider is not written yet.

## Two ways to link

**Sign in (default, richest).** The owner signs in at Microsoft through Hyperion's Entra app;
Hyperion holds their sealed credential and reads their own account. Proves ownership, reads
private profiles, and is the only route that returns MinutesPlayed reliably.

**Gamertag (public history).** The owner types a gamertag and Hyperion reads what that profile
shows to everyone, using Hyperion's own *reader* account. Nothing is installed and no consent
screen is shown, but: it works only when the Xbox privacy setting "Others can see your game and
app history" is Everybody; playtime is usually unavailable; and nothing proves the gamertag is
theirs. The card says all three before the field. Migration 0019 adds
`xbox_connections.link_mode` (`signed_in` | `gamertag`) and the reader table.

### Several Xbox identities per account (migration 0020)

One person often has several Xbox accounts over the years: an old Xbox 360 gamertag, a
later one, the current sign-in. Each is one `xbox_connections` row keyed by XUID
(`uq_xbox_owner_account`), with its own streams and evidence; the profile combines them
(the same title under two identities is one history entry with summed minutes and the
latest unlock). Link each the same two ways: sign in with it (the callback resolves the
reported XUID into an existing identity, upgrading a gamertag link, or a new one), or add
its gamertag while already connected. A sign-in reservation is a placeholder row with no
XUID until Microsoft answers; it is reused across attempts and consumed by the callback.
Renewing an identity while the worker has a page in flight for it is refused with
`connection_busy`; try again in a moment. The card lists every identity under *Manage
connection* with its own **Remove**; *Sync now* and *Disconnect & remove* act on all of them.

### Reader account (operator, once)

Create a dedicated Microsoft account for Hyperion (never a personal one), with an Xbox profile
(adult account). Set `XBOX_READER_OPERATOR_STEAM_ID` in the protected runtime env to the Steam
ID of the one Hyperion account allowed to manage it. That account then sees a "Hyperion reader
account" section on the Xbox card: **Sign in reader account** runs the same Microsoft sign-in
through the same callback and stores the reader's sealed tokens in the single-row
`xbox_reader_credentials` table (operator infrastructure, outside the owner export/erasure
inventory); **Remove reader account** deletes them. Unset the setting to disable gamertag links
entirely; signed-in links are unaffected. The worker rotates the reader's refresh token under
its own 120-second lease; a rejected refresh blocks gamertag streams with
`reader_reauth_required` until the operator signs the reader in again.

## Connect

Open the evidence profile at `/dna#xbox` and press *Connect Xbox*. The server reserves the connection, mints a signed one-time `state` bound to the current session and account incarnation (10-minute Redis TTL), and returns Microsoft's sign-in URL; the browser follows it only when its origin is `login.live.com`. After sign-in Microsoft redirects to `GET /connections/xbox/callback`, which consumes the state (a foreign session can neither complete nor burn it; a replay fails), exchanges the code server-side, derives the XSTS identity (XUID and gamertag) and sends the browser back to `/dna?xbox=connected` or `/dna?xbox_error=<fixed code>`. The frontend shows that outcome once and strips it from the URL. No Microsoft password or authorization code is persisted or logged.

Credentials sealed with `XBOX_TOKEN_KEY` hold the Microsoft refresh token plus the derived `XBL3.0 x=<uhs>;<xsts>` authorization value and its expiry. The worker re-derives the XSTS value through a refresh when it is within two minutes of expiry; each refresh rotates the Microsoft refresh token and is persisted under the connection lease before the next page. A refresh token older than 90 days is treated as expired and the stream blocks with `reauth_required`.

## What is imported

- Title history, two walks of `GET achievements.xboxlive.com/users/xuid({xuid})/history/titles` (`maxItems=100`, continuation tokens, each with its own paging). **Contract version 2 lists Xbox One and later titles only**: title ID, service config ID, name, platform, title type, last unlock, earned achievements, current and maximum gamerscore. **Contract version 1 is the only history that lists Xbox 360 titles** (verified live 2026-10-22: the same account returned 19 titles under version 2 and 104 under version 1) and has its own shape: integer `titleType` (1 retail game, 3 Arcade, 5 app; mapped to `Game`/`DGame`/`App`, anything else unknown), a `platforms` list, `currentAchievements`/`totalAchievements`, `currentGamerscore`/`totalGamerscore`, no service config ID (so MinutesPlayed can never be asked) and `lastPlayed` instead of `lastUnlock`. `lastPlayed` is stored as `last_played` but never used as play evidence: the service stamps whole batches of titles with one identical moment. Legacy rows carry `platform: Xbox360`, `last_unlock: null`, and the profile takes their last play from the latest unlocked achievement instead. A refused version-1 walk after a successful version-2 walk is recorded as `legacy_history: unavailable` in the stream checkpoint and skipped, never treated as a private profile. Stored as kind `title` keyed by title ID.
- Achievements per title (`.../achievements?titleId=` contract 2; for `Xbox360` titles two contract-1 reads, see below): achievement ID, name, descriptions, secret flag, progress state, unlock time, gamerscore and, when present, the unverified rarity fields. Stored as kind `achievement` keyed `titleId:achievementId` with `unlocked` derived from `progressState == "Achieved"` (v1: the merged earned state).
- **Xbox 360 earned state.** Contract-1 `titleachievements` lists a title's definitions only; every row says `unlocked: false` whatever the player earned (seen live on 8e2ce26: 2,259 rows across 40 titles all `NotStarted` while the history summary said 2,160 earned). This player's earned rows come from the same user path as modern titles, `.../users/xuid({xuid})/achievements?titleId=`, under **contract 1**, which returns only earned achievements with `unlocked` and `timeUnlocked` (the approach Playnite's Xbox library plugin uses). For each 360 title the worker reads that earned list in full first (phase `earned`, its own continuation tokens, held in the checkpoint as `earned`, at most 2,000 ids, a repeated id across pages blocks the stream as `malformed_response`), then pages `titleachievements` and writes each definition with the earned state and time applied by id. A definition with no earned entry is written not unlocked. Titles whose history summary says `currentAchievements: 0` skip the earned read. A refused earned read skips that title with `partial: private_or_unavailable` rather than writing it as unearned. Earned times go through the same quarantine as every other unlock time.
- MinutesPlayed (`POST userstats.xboxlive.com/batch`, contract 2, batches of 50 service config IDs): stored as kind `stat` keyed by title ID with `minutes_played` as an integer or `null`. **Absent means unknown, never zero.** One dated observation per title per day is kept as kind `timepoint` for 90 days.

### Timestamp quarantine

TrueAchievements documents corrupt and future unlock timestamps network-wide, so every `timeUnlocked` and `lastUnlock` passes through `quarantine_unlock_time`. Values in the future (beyond a five-minute skew), before Xbox Live's launch on 2005-11-22, at epoch zero or the .NET minimum date, missing, or unparseable are stored as `null` with the reason in `time_unlocked_quarantine` / `last_unlock_quarantine` (`future`, `before_xbox_live`, `epoch_zero`, `missing`, `unparseable`). The unlock itself still counts; only its timing can never reach session inference. The panel reports how many unlock times were withheld.

Xbox reporting is incomplete. A title in history does not prove ownership or current access; MinutesPlayed is unavailable for many titles; unlock timestamps are unlock events, not play sessions.

## Operations and failure handling

The existing worker runs one bounded Xbox page per iteration after the PSN page. Two streams with separate checkpoints and schedules: `titles` (history pages, then MinutesPlayed batches) and `achievements` (its own history walk so it never depends on the other stream having run, then one title at a time). Each stream retries transient failures with backoff; a per-title `private_or_unavailable` is skipped with a partial status so the remaining titles import; `reauth_required`, `malformed_response`, the XSTS account denials and five consecutive failures block the stream for a day. Repeated continuation tokens and repeated page keys are refused rather than looped.

Per-identity 120-second leases serialize token rotation; a connect reservation is a placeholder row the worker never claims, held for 600 seconds, and a newer reservation supersedes an abandoned one. Only fixed error codes cross the provider boundary. Account generation, connection ID, connect attempt and lease tokens fence every commit after erasure, disconnect or reconnect. External calls never hold database locks.

`GET /connections/xbox` returns status across every linked identity: the fronting `online_id`/`link_mode` (the signed-in identity when there is one), `reader` availability (and whether the caller is the operator), combined counts (including `unlocked` and `quarantined_unlocks`), recent titles and the latest unlocked achievements (each tagged with its identity's `online_id`), the streams of every identity, and a `connections` list with each identity's id, link mode, counts and streams. `POST /connections/xbox/gamertag` links a gamertag beside any existing identity (CSRF, bounded body, fixed codes `invalid_gamertag`, `gamertag_not_found`, `reader_not_configured`); `POST`/`DELETE /connections/xbox/reader` are operator-only (`operator_required`). `POST /connections/xbox/sync` and `DELETE /connections/xbox` act on all identities; `POST /connections/xbox/{id}/sync` and `DELETE /connections/xbox/{id}` act on one, answering `404 connection_not_found` for an unknown, malformed or foreign id without echoing it. `GET /connections/xbox/evidence?kind=title|achievement|stat|timepoint&after=...` exposes paginated normalized records to the authenticated owner, identity by identity; each item carries its `connection_id` and the cursor is `<connection id>/<source key>`. Every route requires the captured account incarnation; `POST`, the sync routes and the `DELETE` routes also require CSRF and share the PSN rate limits (5/min); the callback is limited to 10/min and is bound by the signed state instead of a header. Private export includes evidence and connection metadata, excluding credentials and connection-attempt/lease secrets.

Diagnostics: `xbox.provider.response` events carry an allowlisted stage (`exchange`, `user_auth`, `xsts`), HTTP status, JSON shape, the types of fixed expected fields and the numeric XSTS `XErr` when present. They never log request headers, query strings, bodies, field values, codes, states, claims or credentials.

### Re-syncing Xbox 360 rows after the earned-state fix

Rows written before the fix say `NotStarted` for every 360 achievement. No migration or one-off script is needed. Each pass of the `achievements` stream re-walks every stored title from the start (a finished stream's checkpoint is reset on its next claim), and evidence writes replace the stored row's data. So:

1. Deploy the fix through the build session.
2. If a pass was mid-walk at deploy time, the worker restarts the 360 title it was on, so that title is never written half merged. Titles already walked in that pass keep their old rows until the next pass.
3. When the Xbox card shows the achievements feed as up to date, press **Sync now** once, or wait for the daily sync. That pass rewrites every 360 title with earned state.

Check, read-only, after that pass. Every Xbox 360 title's Achieved count should equal its history summary's earned count:

```sql
WITH titles AS (
  SELECT connection_id, source_key AS title_id, (data->>'earned_achievements')::int AS earned
  FROM xbox_evidence WHERE kind = 'title' AND data->>'platform' = 'Xbox360'
), achieved AS (
  SELECT connection_id, data->>'title_id' AS title_id,
         count(*) FILTER (WHERE data->>'progress_state' = 'Achieved') AS achieved
  FROM xbox_evidence WHERE kind = 'achievement' GROUP BY 1, 2
)
SELECT count(*) AS titles_360,
       count(*) FILTER (WHERE coalesce(a.achieved, 0) = t.earned) AS matching,
       sum(t.earned) AS earned_in_summaries,
       sum(coalesce(a.achieved, 0)) AS achieved_rows
FROM titles t LEFT JOIN achieved a USING (connection_id, title_id);
```

`matching` should equal `titles_360`. A title skipped as `private_or_unavailable` shows as a mismatch with zero rows, and the stream reports `partial`.

## Verification

Run `tests/xbox` and `tests/profile/test_xbox_history.py` using the disposable test database runbook, plus `frontend/src/components/xbox-panel.test.tsx`, typecheck and lint. A synthetic provider does not establish live Microsoft availability; the request bodies for the user-token, XSTS and MinutesPlayed calls follow the community client and are unverified against the live service until the owner signs in. Record real counts, stream status and any `XErr` codes after the first live sign-in; never save credentials or the gamertag's XUID in the verification record.

Live record, 2026-10-22 (owner's signed-in account, read-only probe with the reader token, no values saved): `history/titles` contract 2 → HTTP 200, 19 titles (XboxOne 11, Durango 6, Scarlett 1, WindowsOneCore 1), no continuation; contract 1 → HTTP 200, 104 titles (`totalRecords` 104, one continuation after 100), title types 1/3/5, no service config IDs, `lastPlayed` shared to the millisecond across batches of titles; `titleachievements` contract 1 for one of them → HTTP 200, 50 achievements with `unlocked`/`timeUnlocked` (locked ones carry a 2002 placeholder date, quarantined as `before_xbox_live`). The worker's Xbox 360 achievement path is otherwise unverified live until the first sync after deploying migration 0020.

Live record, 2026-10-23 (owner's signed-in account, read-only probe with the stored access token, no refresh, no values saved): `titleachievements` contract 1 for Halo 3 and Gears of War 2 → HTTP 200, 79 items each, **every item `unlocked: false` with a 2002 placeholder `timeUnlocked`**, on two consecutive calls, while `history/titles` contract 1 reported 79 of 79 and 76 of 79 earned with matching gamerscore; a scheduled sync fourteen minutes earlier had stored the same Halo 3 achievements as `unlocked: true`. The per-achievement Xbox 360 progress is therefore unreliable, and a resumed sync that day revoked 654 stored unlocks across 17 titles (restored from the pre-migration backup). Since then `store_rows` never downgrades an achievement row already observed unlocked: the earlier row's data and `observed_at` stand, and only a genuine new unlock changes a row. Title-level `earned_achievements`/gamerscore remain the reliable Xbox 360 counts.

## Not yet integrated (second PR, after the game-identity layer lands)

Xbox evidence is stored and shown but does not yet reach recommendations. The two follow-up edits are `backend/src/hyperion/profile/connected.py` (generalise connected history beyond PSN so Xbox titles and unlocks contribute) and the platform filter in `backend/src/hyperion/recommender/retrieval.py`, plus any catalog cross-platform columns for Xbox. Both depend on the canonical game-identity work in progress on this branch and were deliberately left untouched here.
