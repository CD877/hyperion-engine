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

Sony's reporting can be incomplete. A played title does not prove ownership. Play counts and trophy timestamps do not reconstruct session lengths or precise playing frequency. PS4/PS5 editions and trophy sets remain distinct. Canonical matching and recommendation scoring are follow-up work; this release does not falsely claim that existing recommendations already use PSN.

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
