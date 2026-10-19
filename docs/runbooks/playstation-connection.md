# PlayStation connection

This private connector imports PlayStation evidence into the existing Hyperion account. It uses the community PSN protocol documented by [psn-api](https://psn-api.achievements.app/authentication/authenticating-manually), verified against the [maintainer's source](https://github.com/achievements-app/psn-api) on 2026-10-18. It is not a Sony-approved public integration, and access may change.

## Connect

Open the evidence profile at `/dna#playstation`. Sign in to PlayStation in your own browser, open Sony's linked session page in the same browser, and paste only its NPSSO value into Hyperion's masked input. Never paste it into a chat, command line, issue or log. Hyperion exchanges it for renewable credentials; the NPSSO itself is not persisted. No Sony password is collected.

The server requires a dedicated random Fernet key in `PSN_TOKEN_KEY` in the existing protected runtime environment. Generate it with `cryptography.fernet.Fernet.generate_key()` and write it directly to that protected file without printing it. Preserve that key with the protected configuration backup; changing it requires reconnecting accounts. Restart API and worker after changing configuration. Apply migration 0014 explicitly using the private deployment backup/stop/migrate procedure.

## What is imported

- Played titles: Sony title/concept identifiers, name, platform category, cumulative duration (seconds parsed from Sony's ISO duration), reported play count, first and last played dates.
- Trophy sets: namespace, platform, version, progress, earned/defined counts by grade, last updated time and hidden flag.
- Trophy definitions and earnings: bronze/silver/gold/platinum, names, descriptions, group identifiers, hidden status, rarity/earned rate, progress fields and unlock timestamps when supplied.
- One dated cumulative playtime observation per title per day, retained for 90 days. Current evidence remains until disconnect or account deletion.

Sony's reporting can be incomplete. A played title does not prove ownership. Play counts and trophy timestamps do not reconstruct session lengths or precise playing frequency. Raw PS4/PS5 editions and trophy sets remain distinct; matched game history now contributes to recommendations as described below.

## Operations and failure handling

The existing worker runs one bounded PSN page per iteration. Game history and trophy streams have separate checkpoints/status, successful timestamps and daily schedules. Trophy metadata and earnings join by service, trophy-set ID and trophy ID, never by game name. Each stream retries transient failures with backoff; unavailable per-title trophies are skipped with a partial status so remaining titles can import. Last successful evidence is preserved.

Connection-wide 120-second leases serialize refresh-token rotation. Credentials are encrypted with Fernet; only fixed error codes cross the provider boundary. Account-generation, connection ID and lease tokens fence commits after erasure/disconnect/reconnect. External calls do not hold database locks. A crash after provider-side refresh but before the database commit can require reconnecting; there is no way to transactionally commit across Sony and PostgreSQL.

`GET /connections/playstation` returns status, counts, recent games and earned trophies. `GET /connections/playstation/evidence?kind=game|title|definition|earning|timepoint&after=...` exposes paginated normalized records to the authenticated owner. Every route requires the captured account incarnation; mutations also require CSRF. Private export includes evidence and connection metadata, excluding credentials and connection-attempt/lease secrets.

Disconnect removes this provider's current records and encrypted credentials. Account deletion cascades through the same tables and remains fenced by the existing erasure journal. Previously created backups follow the existing private backup/erasure policy.

## Verification

Run `tests/psn` using the disposable test database runbook, plus the new frontend panel tests and typecheck. A synthetic test does not establish live Sony availability. Record real counts and stream status after the owner signs in; never save credentials in the verification record.

Connection attempts emit `psn.provider.response` with an allowlisted stage, HTTP status,
JSON shape, types of fixed expected fields, and numeric provider error code when present.
They never log request headers, query strings, response bodies, field values or credentials.
Use these events to distinguish authorization, exchange, profile and trophy-summary failures.
Live diagnostics on 2026-10-19 confirmed authorization (302) and credential exchange (200)
succeeded, followed by profile lookup failing with HTTP 400 / provider code 2281473.
The profile endpoint does not accept `me`. Identity resolution now obtains the numeric
account ID from the authenticated `me` trophy summary, validates it, then requests that
profile. The numeric ID comes only from Sony, never from caller-supplied input, and is
not recorded in diagnostic logs. The owner retry connected successfully and imported
111 played titles and 85 trophy sets. The first unlock page then exposed Sony's textual
`progress` field: individual earnings may report strings while title summary progress is
numeric. Earnings preserve that bounded provider representation without treating it as an
inferred percentage. Regression tests cover both adapter validation and durable import.

## Connected recommendation integration (19 October 2026)

Matched PlayStation game history now contributes to profile interests and recent
last-played support. Recommendations use the union of positive Steam library and
PlayStation history evidence. `owned` remains an internal grouping name; the
public label identifies Steam library membership or prior PlayStation play and
does not promise a Sony license or access to the Steam edition.

Matching uses unique Unicode/case/trademark/punctuation-normalized catalog names
and explicit edition aliases in `profile/connected.py`, versioned with the profile
builder. It never performs fuzzy/sequel matching. Unmatched games remain available
in the import; media/unknown-category records are excluded from gaming interests.
The connection panel reports matched catalog games, matched provider records,
total game records and excluded records. Regional/console/PC duplicates use the
maximum reported playtime for a matched title, not a sum. Last-played timestamps
support recency without being presented as recent minutes or session measurements.
The panel marks recent games as matched/unmatched and separately lists up to 100
unmatched game records, including older games outside the recent-50 preview.
Source recency is rechecked per game at request time, even within a cached profile's
day. Missing Sony playtime cannot preserve stale Steam recent minutes.
The PS4 original of Until Dawn is explicitly excluded from the same-named PC
rebuild match ([Sony's edition description](https://www.playstation.com/en-us/games/until-dawn/)).

Provider writes and disconnect bump the existing ingestion revision transactionally.
Builder/policy version changes invalidate previously saved current recommendations
without requiring another Sony sign-in or import. Disconnect removes the provider
import and invalidates current suggestions; existing historical reports and
profiles are retained under the normal privacy retention policy, as disclosed in
the UI. No historical deletion is performed by this change.

Explicit refresh prioritizes supported candidates absent from the latest report
in the same mode/scope, then falls back with an explanatory note if alternatives
are insufficient. Normal reads remain stable. Simultaneous refreshes recheck the
previous report before persistence/quota consumption; exact request retries replay
the same saved result. Store actions remain clearly labeled for Steam.
