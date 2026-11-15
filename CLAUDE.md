# Hyperion development

The approved trustworthy-Hyperion design, execution amendments A1–A10 and current
coordinator seam decisions govern the private Steam-first release. Read the
selected task/handoff and contracts index before changing a producer. The
coordinator selects exact accepted heads and owns integration/release acceptance.
Do not silently redirect tests or runtime checks to another checkout.

## Current architecture

The stack is FastAPI/SQLAlchemy async, PostgreSQL 16/pgvector, Redis, a verified
local MiniLM 384-dimensional encoder, and Next.js 15/React 19/Tailwind. Keep existing
stack and locks. API and durable worker are separate processes in one application;
there is no new queue/broker. Development can run host processes; the private
package and immutable image identities are qualified separately by Q2. Schema
migrations through 0025 are explicit and never run automatically at startup.
Do not infer a deployed schema or runtime from repository migration files.

Steam imports enter the guarded durable sync worker. Library/recent stages publish
limited first value before achievement continuations finish. Complete successful
snapshots reconcile current presence, including complete zero; private/partial
responses preserve prior membership and mark stale. Missing owned catalog entries
receive minimal identities, without invented metadata. Periodic work is limited
to genuine authenticated app activity in the prior 30 days; polling is not use.
Public achievement metadata is shared safely by app/version/freshness. Existing
provider admission, bounded retry/checkpoints and lease fencing remain authoritative.
A Steam app without an achievement schema (`Requested app has no stats`, or `success`
with a game name and no `achievements` key) completes as `no_schema` and is never asked
for public percentages, which Steam answers with an empty 403 for such an app.
Metadata enrichment asks SteamSpy, then the Steam store, for each owned minimal app:
real tags make the row `ready`; a miss everywhere is recorded on the row
(`metadata_outcome = 'no_public_metadata'`, `metadata_checked_at`, migration 0022),
leaves it untouched, drops it from the job's pending set and re-asks after 30 days,
so a job ends `partial` only for exhausted provider errors. See
`docs/runbooks/private-sync-worker.md`.

`profile.builder.build_evidence_profile` produces a versioned observed profile and
per-app source contributions; `profile.service` owns retained snapshots/current
references. Current preference/state projections can remove rejected support
without changing immutable observations. Current ownership is independent of
retained history. Only verified matching canonical input/encoder provenance
supports vectors; legacy vectors are unverified and tag-only support is valid.
The encoder loads local verified bytes without runtime download. Pinned tzdata
supports confirmed IANA zones and real DST; timezone-data changes require versioned
rebuild treatment. Unlock bursts/distributions remain unlock observations, never
inferred play sessions, difficulty or completion curves. The one completion claim is a
cited record (`profile/completion.py`; see the completion-unlocks handoff below).

`recommendation_runs.inputs` captures incarnation, preference/state revisions,
complete membership, profile/feature references and dismissals. The canonical
producer is `recommender.run_adapter.generate_ranked_run`, using
`recommender.retrieval.SQLCandidateRepository`; `pipeline.rank_candidates` and
`decision.evidence_rules` own ordering and factual reasons/classification.
`recommender.version` alone produces `evidence-v1`.

All HTTP generation uses the saved-run application/service. Claims and renewable
leases precede expensive work; ranking runs outside short private write
transactions; finalization rechecks generation/versions/journal and records
DB-success quota only. Ordinary current creation is free; successful explicit
force refresh consumes quota. Duplicate IDs/inputs reuse saved results. Current
and history reads do not prepare/build profiles. Immutable generated content is
stored once, relational traces retain checked versioned references and shared
public blobs retain FK lineage. Complete export/replay must work for old full
traces and current references. Never drop lineage to meet a storage budget.

Legacy HTTP recommend/decision routes project the same saved canonical output.
Local engine/decision entry points only read an explicit saved run and require
`expected_auth_generation` and `run_id`; requested mode/scope must match. Display
limits cannot change candidates/scores/facts. Caller-fact narration is unavailable
with 503. The retained Anthropic dependency/config does not enable a second scorer
or an active narrative path. Legacy feedback is historical unverified self-report,
not authoritative score/reason/source or a new attributable event.

The `CandidateRepository` port supports frozen offline evaluation through
`generate_ranked_run_from_repository(..., expected_encoder_version=...)`, sharing
policy/reasons/owner checks with SQL generation. `None` means unverified vectors;
neither entry point selects another policy or captures a different profile.
R6 owns frozen baseline/replay/latency/storage measurement; do not rerun its fill
or relabel the loaded process as a later source revision.

Frontend routes include onboarding, `/dna`, `/recommend` and `/decision-report`.
Canonical saved decisions show ownership/evidence/freshness and corrective empty
states; preferences-only limited exploration is explicit. State is fenced by the
originating `{accountIncarnation, epoch}`. Transport, drafts, CSRF cache and late
responses never rebind to another account. AccountShell revalidates identity on
focus/visibility/pageshow. Free interrupted work has a bounded same-ID recovery;
paid uncertain refresh stays explicit/manual. U1/A10 transport rules remain
binding during any retry. JSON privacy export/delete is separate from optional
U5 private PNG work; public share/OG remains deferred.

Accepted P1 migration 0013 owns public.hyperion_catalog_tag_keys(jsonb), an
immutable/parallel-safe key-only TEXT[] normalizer, and one shared-public GIN
array_ops index. Retrieval uses explicit TEXT[] overlap and constant FALSE for
empty requested keys. Regex, provenance, ordering, caps, seeds and policy are
unchanged. Non-object JSON retains 22023 error semantics; the index also rejects
malformed existing/new values during creation/maintenance. There is no runtime
DDL. Fixed GeneratedItem/RunContext schemas are reused without caching account
or run data. Saved-run response creation retains both full owner/candidate/digest
validation boundaries and reuses only the immediately returned local StoredContent
for generation_key, eliminating the redundant third parse. Final 100+100 real HTTP
acceptance remains pending; a 30-sample preliminary pass is not that gate.

## Xbox provider lane (2026-10-19 handoff)

`backend/src/hyperion/xbox/{client,service,worker,routes}.py` and
`models/xbox.py` (migration 0017, after the game-identity migration 0016) mirror
the PlayStation lane: Fernet-sealed
credentials under `XBOX_TOKEN_KEY`, lease-fenced durable streams `titles`
(history then MinutesPlayed; absent means unknown, never zero) and `achievements`
(v2, v1 for Xbox 360), evidence rows `(kind, source_key, data, observed_at)`, and
`/connections/xbox` routes with the PSN rate limits. Connecting is a Microsoft
OAuth redirect: `POST` returns the sign-in URL carrying a signed one-time
session-bound state, `GET /callback` consumes it and exchanges server-side.
Unlock times that are future, pre-2005-11-22, epoch-zero, missing or unparseable
are stored as `null` with a quarantine reason so they never reach session
inference. The frontend card is `components/xbox-panel.tsx` on `/dna`. Migration 0019
adds a second link mode: a gamertag's public history read with Hyperion's own
reader account (`xbox_reader_credentials`, operator-only sign-in gated by
`XBOX_READER_OPERATOR_STEAM_ID`), shown with a privacy/playtime/ownership warning;
signing in always upgrades a gamertag link.
See `docs/runbooks/xbox-connection.md`.

2026-10-22: two fixes on top. (1) **Xbox 360 history was never imported**: the
`history/titles` endpoint lists Xbox 360 titles only under contract version 1 (verified
live: 19 titles under v2, 104 under v1 for the same account), so the worker's title
phase now walks v2 then a `legacy_titles` v1 walk with its own item shape (`normalize`
maps it; `platform: Xbox360`, no service config ID, `last_unlock` null, `lastPlayed`
kept apart as batch-stamped noise); the profile takes a legacy title's last play from its
latest unlocked achievement (`load_xbox_rows` now also returns timed unlocks). (2)
**Several Xbox identities per account** (migration 0020, `uq_xbox_owner_account` on
XUID): one `xbox_connections` row per XUID, a sign-in reservation is a placeholder row
resolved by the callback's XUID, status/evidence aggregate every identity (`connections`
list, per-identity `POST /{id}/sync` and `DELETE /{id}`, `connection_not_found`), the
projection folds the same title across identities, and the card lists identities with
their own Remove and keeps the gamertag form open while connected. `different_xbox_account`
no longer exists. Deploy needs migration 0020 then a *Sync now* to pull the 360 history.

2026-10-23: the contract-1 `titleachievements` progress is unreliable live (every Xbox 360
achievement of a title returned locked with 2002 placeholder times minutes after being
returned unlocked, while the title history kept reporting them earned). `store_rows`
therefore never revokes an achievement row already observed unlocked; the runbook's
2026-10-23 live record has the probe and the 654-row restore.

Human dependencies before live sign-in: Entra app registration (personal
Microsoft accounts only, redirect URI = `XBOX_REDIRECT_URI`, scopes
`XboxLive.signin XboxLive.offline_access`) giving `XBOX_CLIENT_ID` and
`XBOX_CLIENT_SECRET`, or an OpenXBL (xbl.io) API key for a not-yet-written
alternate `Provider`; a dedicated Fernet `XBOX_TOKEN_KEY`; an adult Xbox gamertag
to test with; apply migration 0017. Everything up to the live exchange is proven
with a fake provider.

Deliberately not done here (second PR after the game-identity layer merges):
generalise `profile/connected.py` beyond PSN and extend the platform filter in
`recommender/retrieval.py` (plus any catalog cross-platform columns for Xbox).
Xbox evidence is stored and displayed but does not yet influence suggestions.

## GOG provider lane (2026-10-19 handoff, branch claude/nice-ptolemy-e83b09)

`backend/src/hyperion/gog/{client,service,worker,routes}.py` and `models/gog.py`
(migration 0018, after the Xbox migration 0017) mirror the Xbox lane with one
difference: the user supplies only a GOG username and **no credential is stored**.
Connect resolves the numeric user id from the public profile page
(`window.profilesData.currentUser`), refuses private profiles, proves the games
stats page is public and queues two lease-fenced streams: `games`
(`/u/{username}/games/stats?page=n`, playtime minutes where absent means unknown,
never zero, plus `lastSession`) and `achievements` (own stats walk, then one
`/u/{username}/game/{gameId}` page per lease, parsing the embedded
`window.profilesData.achievements` JSON with a tolerant extractor that fails only
that game). Checkpoints per page and per game; one paced request at a time with
backoff on 429/5xx; cookie jar cleared before every public read. Unlock times
that are future, pre-2008-09-01, epoch-zero, missing or unparseable are stored
as `null` with a quarantine reason. Routes `/connections/gog` (status, connect,
sync, delete, evidence) carry the PSN/Xbox rate limits. Frontend card
`components/gog-panel.tsx` on `/` and `/dna`. See
`docs/runbooks/gog-connection.md`. Fixtures under `backend/tests/gog/fixtures/`
are reconstructions from Playnite's documented shapes, not saved live pages.

Human dependency: the owner's GOG username on a **public** profile (Privacy &
settings → Profile visibility → Public), both to run the first live import and to
replace the reconstructed fixtures with saved pages; apply migration 0018. The
private-profile fallback (sealed gog.com website session under `GOG_TOKEN_KEY`,
`gameplay.gog.com` bearer call) exists only as a seam: `Provider` protocol,
nullable `credentials` column, `service.seal/unseal`.

Deliberately not done here (second PR after the game-identity layer merges):
generalise `profile/connected.py` beyond PSN, extend the platform filter in
`recommender/retrieval.py`, and add catalog cross-platform columns for GOG. GOG
evidence is stored and displayed but does not yet influence suggestions.

## Play trajectory layer (2026-10-20 handoff)

`profile/mode_labels.py` (keyword mode labels over trophy text), `profile/trajectory.py`
(normalised unlock events, per-game trajectory numbers, rule-based archetypes with
auditable firing, name-stem franchise runs, player-level observations) and
`profile/trajectory_sources.py` (Steam/PSN adapters, sync-delta windows, account-fenced
loaders) feed `build_profile_from_data` through `TrajectoryInputs`; builder version is
`evidence-v1.4.0-play-trajectory`. Observations carry a new `source_class` value,
`measured`, reserved for provider-reported counts/durations; per-game refs use kind
`game_trajectory` and never reach the public projection. The profile page renders a
"How you play" section from those ids. No archetype is named dropped/bounced/abandoned.
Decision reasons and ranking do not consume any of this: `PilotFlags` still raise.
Real-library read and the rule changes it forced:
`docs/superpowers/execution/2026-10-19-play-trajectory/real-library-read.md`; rerun with
`backend/scripts/preview_trajectory.py --steam-id <id>` after any rule change.

## Completion unlocks (2026-10-23 handoff)

`profile/completion.py` turns provider unlock records into cited `CompletionSignal`s
(`hyperion.evidence`): an unlocked achievement or earned trophy whose own text says the
game, story or campaign was completed (`completion_unlock`), the earned PlayStation
platinum (`platinum`), or a complete unlock set of at least five (`all_unlocks`). The text
rule is a conservative regex over name + description; numbered chapters/missions,
prologues, tutorials, side/optional content, versus modes, single matches, DLC, a unit
right after the object ("Story Mode chapter"), quoted chapter names, partial percentages
and "credits" without end-credits context (in-game currency) reject the record. Nothing
is inferred from playtime, inactivity, HLTB or unlock ratios.
`recommendation_runs.inputs` loads them per catalog game through the connected history's
own joins (`RankingInputs.completions`); `recommender.policy.eligibility` emits
`observed_completed` only while the reported state is unknown (any reported state
outranks it), and `recommender.pipeline` cites the records as `completion_unlock`
evidence refs on the excluded trace, counted in `exclusions_summary`. Steam rows gain
`name`/`description` in migration 0021, filled by the next achievement sync (NULL means
unobserved), so Steam-side text detection starts after deploy + sync; PSN and Xbox
evidence already carries text. Policy version is `evidence-v1.5.1-completion-unlocks`
(1.5.1 added the currency/chapter/percentage negatives after the first synced read).
Real-library read (26 catalog games after the 2026-10-26 syncs; the owner's saved library
runs that day excluded 17 to 20 candidates as `observed_completed` with zero finished games
among the picks):
`docs/superpowers/execution/2026-10-23-completion-unlocks/real-library-read.md`; rerun with
`backend/scripts/preview_completions.py --steam-id <id>` after any rule change. No UI change:
excluded candidates are not issued, exactly like reported completions.

## Analysis loop (2026-11-02 handoff, branch claude/analysis-loop)

Iteration 1 wired the catalog IDF into ranking. `profile.service.get_profile_affinity`
(the `/profile` page) already projected affinity with `tag_idf`, but
`recommender.channels.retrieve_from_repository` did not, so the DNA card showed an
IDF-selected fingerprint while ranking and the eight interest anchors used the raw support
order, where sixteen ubiquitous tags outrank Fighting for an owner with 3,000+ fighting
hours. `retrieve_from_repository(..., tag_idf=)`, `retrieve_candidates_detailed`
(`get_tag_idf(session)`), `generate_ranked_run_from_repository(..., tag_idf=)` and
`FrozenInputs.tag_idf` now carry the same IDF; weights stay the observed support share.
Iteration 2: a reason named the shared tag with the most supporting titles, which was
"action" on 38 of 48 picks. `evidence_rules.resolve_reason_refs(..., tag_idf=)` (the IDF
rides on `RetrievalResult.tag_idf` through `build_generated_run`) now cites, among
properties shared with at least two titles, the most specific one: facets at the IDF
ceiling, tags by catalog IDF, and `_DESCRIPTOR_TAGS` (reception, presentation, content
rating, store meta) after everything else. Support rule, cited app IDs, audit and
ordering are unchanged; without an IDF the old rule applies.
Iteration 3: the explore channel is unowned-only, so in library scope its slots could
never return anything and every library run carried `explore_no_candidates`;
`retrieve_from_repository` now transfers that quota to backlog in library scope (to
familiar when the library is empty).
Iteration 4: the owner's four Civilization titles (1,100 h) carried 39 support points
against 303 for Fighting, so no anchor or candidate ever reached strategy; interest
anchors now fill up to four of their eight slots with observed subgenre facets first
(`profile.affinity._facet_anchor_selection`: at least two supporting titles, greedy by
uncovered titles, one anchor per distinct title set), then tags by support × IDF, never a
mode tag (`catalog/tag_classes.py` holds `MODE_TAGS`/`DESCRIPTOR_TAGS`). `TasteAnchor.facets`
drives familiar retrieval by centroid or facet predicate; anchors stay at most 10.
Civilization VI/IV now lead similar library/discovery; playstyle and mood are unchanged.
Iteration 5: the cited fact carries `facet_label` (the catalog's own casing of the shared
tag) and `facet_id` for a curated-subgenre claim; the audited `facet` key stays casefolded.
`frontend/src/lib/evidence-display.ts` prints the subgenre's display name from `FACETS`,
else the label, else the key, and phrases subgenre claims as a category ("JRPGs, like ...
you've played.") and tag claims as a property ("Shares 2D Fighter with ...").
Iteration 6: the familiar channel's nine anchor queries overlap heavily, so offset paging
refetched the same rows (431 of 540 duplicates in library scope), each spec gave up after
four pages and every run carried `familiar_retrieval_budget_exhausted` with 95 of 140 slots
filled; `collect` now keeps a per-channel `seen` set and every page omits it
(`RetrievalQuery.omit_app_ids`, honoured by every query kind in the SQL, frozen and test
repositories; offsets unused), so the channel fills 140 of 140 in 9 queries and a short
page means the pool ran out. Within a channel the first spec reaching a row cites it.
Iteration 7: a library candidate is usually also a retained source and counted toward its
own support and citation ("Mortal Kombat X, like Ultra Street Fighter IV and Mortal Kombat
X"); `pipeline.rank_candidates` drops the candidate from its own vector/overlap support
and `evidence_rules.resolve_reason_refs` never cites it, so the two-title rule counts
other titles only. Policy version is `evidence-v1.7.3-no-self-citation`, builder
`evidence-v1.5.1-facet-anchors` (profiles rebuild on the next request; saved runs
regenerate). `backend/scripts/preview_runs.py` is the rollback-only real-library read
used by every iteration (snapshot built in-session, runs generated, nothing saved). Real-library reads,
before/after per mode and scope, and the items left for later iterations (fingerprint
still ranks tags by per-title `log1p` support, casefolded facet text):
`docs/superpowers/execution/2026-11-02-analysis-loop/real-library-read.md`. A read of
branch code against live data runs in a throwaway container from the private api image
(`docker run --rm -i --read-only --entrypoint .venv/bin/python` with the branch `src`
mounted read-only, `.env` and the two erasure directories mounted as the api mounts them,
on the compose network); the snapshot is built in-session and rolled back.
Read-only probes of live data run by streaming a script into the api container
(`docker exec -i -w /opt/hyperion/backend ... .venv/bin/python - < script.py`; the rootfs
is read-only, so `docker cp` fails). Not deployed: the stack still runs `f91007c`.

## Quick check (2026-11-05 handoff)

Play patterns never move a score. `decision/quick_check.py` flags a game only to choose
which question to ask: merged `hours_total` in (0, 2] (larger of Steam and summed
consoles; unknown or zero never flags), last played at least 90 days ago, under half the
HLTB main length when known, no cited completion record and no uncertain join. The
snapshot half rides the `game_trajectory` refs (`last_played_at`, `has_completion_record`,
`uncertain_join`, set at profile build from ingestion; builder
`evidence-v1.5.3-trajectory-quick-check-facts`). The report read (`RunEnvelope.quick_check`,
up to three, hashed per account, skipped for saved-history reads) then drops games with any
`user_game_states` row, in the report's picks, with no catalog identity or a
beta/demo/server/tool/DLC name or software tag. It reads the newest `ProfileSnapshotRow`
whose builder, ingestion revision and catalog version match the current ones, whatever
its day (`profile.service.get_latest_profile_evidence`: profile JSON only, never builds, no
connected-history or completion loads, about 0.3 s), and nothing under `recommender/`
imports it. The "Quick check" card (`components/quick-check-card.tsx`, answers in
`lib/quick-check.ts`) saves through the existing `PATCH /library/games/{id}/state` at
revision 0 and refreshes through `onInputsChanged` (the free read), never a forced run.
Still-want and Skip store a `Quick check: ...` note; only Not for me also leaves the taste
anchors. Nothing user-visible may say dropped, bounced, abandoned, gave up or barely
started. `scripts/quick_check_tally.py --steam-id <id>` reports flagged, response rate,
answer mix and wrong-question share (played elsewhere, finished, not a game); there is no
promotion gate. Spec: `docs/superpowers/specs/2026-11-05-play-pattern-feedback-loop-design.md`.

## Console title metadata (2026-11-08 handoff)

77 of the owner's 79 native console titles carried no tags, so they counted for nothing.
`console_title_metadata` (migration 0023, shared-public, no owner columns, outside the privacy
export maps) holds an IGDB record per `(platform_family, title_key)`, written only by
`python -m hyperion.catalog console-metadata [--dry-run|--refresh|--platform|--limit]` (needs
`IGDB_CLIENT_ID/SECRET`; the only IGDB caller, never a profile or request path). Acceptance
is exact: whole-game `game_type` (0/4/8/9/10/11) and exactly one candidate whose name or
alternative name has the provider's key; ties are `ambiguous`, no fuzzy matching; a reviewed
alias (`profile/console_aliases.py`) is a hypothesis IGDB must confirm. Tags come from the
static `catalog/igdb_vocabulary.py` map (`igdb-tags-v1`). `profile/console_metadata.py` feeds
`project_xbox` (a record naming exactly one positive Steam id in the catalog joins that row as
`igdb_steam_release`; otherwise a native with the cited IGDB name, tags, facets, URL) and
`project_history` (PSN fallback after reviewed metadata; no new PSN join). Builder
`evidence-v1.5.4-console-title-metadata`; a run that changed rows bumps the catalog version
once. Xbox 360 titles weigh `log1p(1)`: Xbox reports no minutes. Never built against live IGDB:
credentials, deploy and `real-library-read.md` are the operator's. `docs/runbooks/console-title-metadata.md`.

## PlayStation catalog expansion (2026-11-09 handoff)

The PlayStation scope had 78 hand-reviewed rows. `python -m hyperion.catalog playstation-catalog
[--dry-run|--refresh|--part flags|native|all|--min-ratings N|--limit N]`
(`catalog/playstation_igdb.py`, needs `IGDB_CLIENT_ID/SECRET`, never a request or worker path) runs
the native pass then the flag pass in one transaction with one catalog-version bump. Flag pass: a
Steam row IGDB records as released on PS4 (48) or PS5 (167) gains `["PC", "PS4"...]` in `platforms`
only (no Store link, no PS release identity; every label the command added, `PC` included, is
in `added_platforms`, so unflagging restores the list exactly; one bulk UPDATE per 1000 rows); `version_parent`
editions use their parent's platforms (`release_parent`; an expanded game, `game_type` 10 with
`parent_game`, is a release of its own judged on its own cited platforms: only the native pass reads it
as an edition, `edition_parent`),
two Steam rows sharing one IGDB game (GTA V) are flagged on neither, a reviewed-registry native row
or registry name (the game's own or an edition parent's; registry rows carry no IGDB id)
blocks it (`native_owned`), and an existing different `igdb_game_id` leaves the row
`ambiguous`. A Steam row resolving (directly or through its parent) to the IGDB game of an
**IGDB-native** row proves that game is on Steam even when the Steam edition is PC-only: the Steam
row is decided as if no native row existed and the native row is withdrawn `now_on_steam` in the
same run; later native passes treat any game a `steam_flag` provenance row resolved to (flagged,
not_on_playstation, shared_release; `igdb_game_id` or `igdb_parent_game_id`) as `on_steam`, so it is
never republished. The flag pass withdraws on exactly those three resolutions (`ambiguous` and
registry `native_owned` prove nothing), so the passes cannot undo each other. Accepted IGDB `game_type` is 0/4/8/9/10/11 everywhere (4 standalone expansion, e.g. Miles
Morales, is a game of its own: `edition_parent` reads `parent_game` only on type 10); changing
the set needs `playstation-catalog --refresh` and `console-metadata --refresh`. Native pass: accepted PS4/PS5 games with no Steam release (name shared with any other
PS4/PS5 game counted over the unfloored walk, which also reads editions' and expanded games' Steam
externals so an unpopular edition on Steam keeps its base out, and their registry names so a base
next to a registry Director's Cut is `registry_owned`; an expanded game or `version_parent` edition
is skipped as `edition` only when its parent is itself in that unfloored PS4/PS5 walk, otherwise (Catherine:
Full Body, whose Catherine is a PS3 game) it is a game of its own under every other rule and never
withdrawn for being an edition (`defers_to_parent`);
at least 3 `igdb-tags-v1` tags, `--min-ratings` 10
for new rows only) become `playstation:igdb-<id>` rows with IGDB cover art and at most one
validated Store link; a row IGDB later invalidates is **withdrawn** (`metadata_status = 'withdrawn'`,
labels removed, row/key/vector/identities kept; retrieval and the history loader skip it).
`catalog_igdb_platforms` (migration 0024, shared-public) stores one provenance row per checked
catalog row (resolution, cited IGDB ids/URL/platforms, `added_platforms`, `withdrawn_reason`);
the registry publisher refuses a name an IGDB-native row holds until this command withdraws it.
PSN titles join a native row by their cited IGDB id (`igdb_release`/`igdb_game`, registry subset
platform rule, exact-name hits on native rows too) or the record's one catalog Steam release
(`igdb_steam_release`, never trophy-only); an Xbox title resolving to a native row only keeps it
out of discovery. In the PlayStation scope, retrieval interleaves native and Steam rows like the
all-platform scope. Builder `evidence-v1.5.5-playstation-igdb-catalog`; policy unchanged. Not done:
credentials, deploy, the live dry runs at three floors, the aggregate probe and
`docs/superpowers/execution/2026-11-09-playstation-catalog/real-library-read.md` are the
operator's. Runbook: `docs/runbooks/playstation-igdb-catalog.md`.

## Favourites (2026-11-11 handoff, branch claude/favourites-opener-5761bd)

Ticket 1 of three (spec `docs/superpowers/specs/2026-11-11-favourites-design.md`, plan beside it).
A person names up to five games (`top_five`) from guesses drawn from their own history or from a
catalog search. A declaration is testimony, never an observation: it never enters a profile snapshot
(builder unchanged). Migration 0025 adds four owner-scoped tables, `user_favourites`,
`user_favourite_passes`, `user_favourite_shelf_skips` and `user_favourite_duels` (the last two belong
to tickets 2 and 3), all in the privacy export and erasure maps. `routes/favourites.py` serves
`/favourites` (list, `/guesses`, `/search`, `PUT|DELETE /declared/{prompt_key}/{app_id}`,
`PUT|DELETE /passes/{app_id}`) under the usual captured incarnation and CSRF; a write moves
`state_revision` only when a favourite row is inserted or deleted and answers `{changed, consequence}`,
the consequence counted from the catalog (`favourites/consequence.py`), never from a run.
`favourites.service.resolve_favourite_game` is the one eligibility rule (a catalog row that is not
withdrawn, native rows included). Ranking: `load_inputs` fills `RankingInputs.favourites`;
`favourites/anchor.py` builds the single-title anchor behind one interest-channel query per favourite
(`recommender/channels.py`) and Similar's cosine input; `recommender/policy.py` alone owns
`declared_favourite` eligibility (a declared game is never suggested back, exact app, unless its
reported status is `playing` or `paused`, when it stays a resumable pick; Dennie, 2026-11-11), and the limited-or-supported rule lives only in `anchor.favourite_refs` (supported
when `FAVOURITE_SUPPORTED_MIN = 2` favourites share the property, otherwise limited). Reasons cite
`fav:` refs and `invalid_favourite_facts` audits them. Policy `evidence-v1.8.0-declared-favourites`;
saved runs regenerate on the next current read; frozen evaluation with no favourites is unchanged.
Frontend: `lib/favourites.ts` (all copy, scanned for banned words), `lib/favourites-api.ts`, and
`components/favourites-section.tsx` and `favourites-opener.tsx` on `/dna`. Not done: ticket 3 (this or
that), applying 0025 anywhere, deploy. The dated top-20 read is the
operator's: `backend/scripts/preview_runs.py --favourite PROMPT:APP_ID` (repeatable, in memory,
replaces the saved set, rolls back) with its template at
`docs/superpowers/execution/2026-11-11-favourites/real-library-read.md`. Spec §12 holds the questions
only Dennie can answer.

Ticket 2, the hall of fame (2026-11-11, branch claude/favourites-shelves-880055, cut from ticket 1;
no migration, policy or builder change). Ten shelf prompts (`SHELF_KEYS`, stored order; the wording
lives in `lib/favourites.ts` `PROMPTS`) each take one game, a catalog game like the top five and
shaping suggestions the same way (Dennie, 2026-11-11). `favourites/shelves.py` is pure: `shelf_dose`
returns the next three open shelves (not answered, not skipped, in order) and `shelf_suggestions` up
to three chips per shelf (duel nominations, then top-five favourites not already on a shelf, then
history guesses, with a shelf-specific preference for finished or played games). `GET
/favourites/shelves` answers `{answered, skipped, dose}`; `PUT|DELETE /favourites/shelf-skips/{key}`
write `user_favourite_shelf_skips` (`top_five` and unknown keys are 422) and never move
`state_revision`, which only a favourite insert or delete moves; declaring a shelf game deletes any
skip for that shelf and the shelf's previous game, so a shelf holds one game. Frontend:
`components/favourites-shelves.tsx` renders the dose on `/dna` once a favourite exists, each shelf
answered by a chip or its own catalog search or skipped, an answer printing the same consequence
sentence as the top five; a finished shelf can be changed (search only) or removed, and skipped
shelves sit behind a toggle with Ask again. The section reads `/favourites/shelves` with its other two
reads and reloads only through `/favourites`: no run, no quota. No count of remaining shelves appears
anywhere, and a skip or its undo announces nothing. Not done: applying 0025, deploy, any look at
`/dna` in a browser. Spec §7.8; plan Tasks 2.1 and 2.2.

Ticket 3, this or that (2026-11-11, branch claude/favourites-duels-338b35, cut from ticket 2; no
migration, policy or builder change). A duel answer is testimony about memory, never an observation,
and never reaches ranking: it only reorders the person's own favourites list and nominates a game for a
shelf. `favourites/duels.py` is pure (`shortlist`, `pair_order` in a per-account sha256 order, up to 12,
`favourite_order` by games chosen over then times passed over, `nominations` of an undeclared game
chosen over at least two others); `GET /favourites/duels` answers `{pairs, nominations}` and
`PUT /favourites/duels/{low}/{high}` (`low < high`, else 422 `duel_order`) takes `{choice: low|high|
neither}` into `user_favourite_duels` and returns `{changed, consequence: null}`. `GET /favourites` is
ordered by `favourite_order`. No duel answer moves `state_revision` or a saved trace. Frontend:
`components/favourites-duels.tsx` shows three pairs at a time after the shelves, with "Three more" only
when more were fetched, "Skip for now" sending nothing, an answer that moves a favourite up marking it
briefly (no number anywhere), a nominated game offering the next three open shelves, and "Kept" when an
answer changes neither list nor nominations; it reads only the free lists again (see the read sets
below), so no run starts and no quota is spent. Not done: applying 0025, deploy. Spec §7.9; plan Tasks
3.1 and 3.2.

Browser-check polish (2026-11-11, branch claude/zen-benz-a970e7; no migration, policy, builder or
`state_revision` change; findings and re-run in `docs/superpowers/execution/2026-11-11-favourites/
browser-check/findings.md`). `GET /favourites/guesses` `has_history` means the history pool the guesses
are drawn from is non-empty *before* declared and passed games are filtered out, so only an account with
no play history at all shows the no-history line. Focus rule (`lib/use-focus-handoff.ts`, the opener, the
hall of fame and the top five; the pairs have none): after an answer the pressed control usually leaves, so the
next read moves focus to a named stand-in (answered shelf: its Change; Skip: the next open shelf's first
control, else Show skipped shelves; shelf Remove: that shelf's search box; favourite Remove: the next
favourite's Remove), else the section heading (`tabIndex={-1}`), and never on a plain refetch or when focus was
outside the section. Pair layout: the two games are the louder,
equal-width buttons (long titles wrap inside), "or" sits between them, and Can't choose and Skip for now
are the quieter row below. Read sets (`lib/favourites-reads.ts`, one allowance of 120 reads a minute shared
by all four reads; it was 30 when built and measured, and the owner raised it on 2026-11-11 after the
browser check; writes and search stay at 60): a top-five favourite reads all four lists, a pass reads
guesses, shelves and duels, a shelf answer reads favourites, shelves and duels, a skip reads only the
shelves, and a pair answer reads favourites and duels, then the shelves only when the nominations
changed. Partial reads are used only when the lists on screen are known current (same account, no other
read on its way, last read not failed); otherwise all four are read.

## Rules that protect factual output

- Server session chooses identity. `/me.account_incarnation` projects internal
  `User.auth_generation`. Steam IDs are strings over HTTP. New private routes
  require captured `X-Account-Incarnation`; mutations also require CSRF. Supplied
  legacy assertions are validated. Headerless legacy compatibility is temporary,
  lacks account-intent fencing and must end before public exposure. Close/reload
  pre-upgrade tabs; never replay an old draft after bootstrap.
- Context mismatch is 409 `account_context_changed`; strict missing/malformed
  assertion is 400 `account_context_required`; typed strict CSRF failure is403
  `csrf_failed`. One exact same-scope retry is permitted only for that typed CSRF
  failure. Generic403,401 and account mismatch do not authorize replay.
- Default scope is `library`; `discovery` requires known absence; `either` labels
  unknown ownership. Empty restricted scope offers an explicit switch, never a
  shopping fallback or quota charge.
- Explicit exclusion, completed, played_elsewhere and not_for_me suppress
  actionable picks. Paused/playing/dropped can remain resumable. Rejected sources
  stop positive support without deleting observations or unrelated interests. A
  cited completion unlock suppresses a pick only while its reported state is
  unknown; any reported state outranks it.
- Similar uses supported anchor cosine, Playstyle supported tag/facet overlap,
  Mood fresh recent cosine with genuine lifetime fallback. The fingerprint and
  interest anchors behind them are selected with the catalog IDF the profile page
  uses; their weights stay observed support. Preferences apply
  before ordering; stable app IDs break ties. The one pipeline applies diversity;
  missing vectors add no diversity penalty. No per-pool normalization remains.
- Ordering scores are internal. Strength comes from cited facts and the distinct
  title/shared-facet evidence rule. Unsupported minutes/energy/difficulty/device,
  social-fit and purchase-value claims stay unknown. Completion is claimed only from
  a cited provider record (an unlock whose own text says the game was finished, the
  platinum, or a complete unlock set), never from playtime, inactivity or HLTB. No
  score-derived confidence, inactivity-as-dislike or half-HLTB-as-completion rule is
  supported.
- Candidate social-capability producer is absent; an exposed declaration does
  not establish verified social suitability. Frozen edition grouping is absent
  for the current corpus: semantic duplicates/full-study title counts remain
  nullable until all relevant IDs are annotated; basic app-ID counts remain separate.
- Pilots stay disabled. Never tune on held-out outcomes or count unknown follow-up
  as dislike. Three attributable unexpected played/bought titles are a discovery
  milestone, separate from overall usefulness, enjoyment, return or superiority.

## Security and data lifecycle

See `docs/SECURITY.md` for implemented defenses, test paths and stage blockers.
Opaque server-side Redis sessions have idle/absolute limits and generation/journal
checks; new login issues a new random session. Logout revokes server state but
intentionally does not clear a fixed-name cookie: a delayed A response must not
erase B's newer cookie. API/worker startup reconciles erasure; `/readyz` checks
SQL, Redis and both journal histories/flushability.

Owner export streams a stable complete REPEATABLE READ view with bounded memory,
admission and deadlines, including original legacy text and referenced public
features once. It does not truncate at 25 MiB. Erasure durably appends two protected
generation-only journal copies before SQL commit/acknowledgement. Restore remains
quarantined until latest journal provenance is established, verified repair is
complete and replay removes erased generations. Never initialize/reset/truncate a
lost journal to restore availability; offline backups expire separately. Use
`docs/runbooks/private-data-lifecycle.md`, never real-account deletion for a drill.

Secrets/private exports/library/activity/feedback/storage-state captures stay out
of Git and unnecessary reviewer context. Settings SecretStr covers selected secret
fields, not arbitrary database/Redis URL strings. Accepted Q2 logging recursively masks sensitive keys/query fields and credential
URLs through one bounded structured/standard-library boundary, omits exception text
and uses allowlisted operation fields/keyed owner references. This is not complete
DLP. The catalog command line logs plain text outside that boundary: it quiets `httpx`, and
the IGDB client sends its Twitch credentials in the token request's form body, never a URL
(2026-11-10, after the secret was printed in operator output; see `docs/SECURITY.md`). Historical Q2 logging/rotation/network/cookie proof retains its exact image
scope; final common-source runtime still needs applicable evidence. Source does not implement SafeText,
OG sanitizer, CSP/HSTS middleware or a dangerous-HTML ESLint ban; do not claim them.
The current UI uses React text rendering/numeric Steam links with hostile fixtures.
CSP/HSTS and public exposure remain public blockers.

## Commands and verification

Use locked dependencies in the selected checkout. From `backend`: `python -m
pytest`, `python -m ruff check`, `python -m ruff format --check` and configured
`python -m mypy`. From `frontend`: `pnpm test`, `pnpm typecheck`, `pnpm lint`,
`pnpm format:check`, `pnpm build`. Full common source verification belongs to Q1;
focused task checks never certify another loaded source/image.

Use strict D0 disposable SQL targets only; infrastructure/setup errors fail, never
skip or fall back to live SQL. On Windows explicitly invoke native Git Bash at
`C:/Program Files/Git/bin/bash.exe`; bare bash can select WSL. Preserve random run
IDs/env pointers before teardown. Guard Compose labels, generated credentials,
loopback nondefault port, sentinel and connected database identity. Never prune
shared resources. See `docs/runbooks/disposable-test-data.md`.

Trusted operator preview uses the canonical save/read service with an authorized
identity and incarnation. Reuse `--request-id` for an identical creation retry;
`--run-id` only reads issued history and cannot combine creation-only options.
Example with synthetic identity (never discover/rebind a replacement incarnation):

```powershell
python scripts/preview_decision_report.py --steam-id 101 `
  --account-incarnation 00000000-0000-0000-0000-000000000001 `
  --mode playstyle --scope library --limit 3
```

The original baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`, user changes and
protected capture are immutable. Historical `evaluation/export_baseline.py`
deliberately imports that source for compatibility; it is not a new wrapper entry
point. Historical May/June/July test/data/product narratives remain in prior Git
versions and dated evidence, not current acceptance claims. Ranking changes need a
dated top-20 factual inspection from an authorized snapshot with safe redaction;
that qualitative read is not calibration or efficacy.

## Release gates

The report schema/evaluator in `docs/releases/report-schema.json` and
`scripts/release-report.py` assess supplied evidence as of its explicit timestamp.
Q3's deterministic prefix supplies no final-ready report. Accepted producer heads,
final common checks, actual package/perimeter proof, useful current Steam data and
genuine login→sync→correction→decision→intent→logout proof are required for M2.
M3/R6c owns prospective human observations/day-14 analysis; M4 follows M2/M3 with
3–5 invite-only different-taste users, their own sync/preferences/privacy paths and
support contact. Templates authorize no reminders/invitations/messages.

Public readiness also requires every SECURITY.md §7 gate, including three
attributable unexpected acted-on titles. It is informational, never permission to
deploy/bill/invite. Node 22.23.3 private-loopback qualification has an announced
21 October HIGH-fix refresh boundary; unresolved OS advisory reachability is not
vulnerability-free. Q2 owns exact installed tuple/advisory qualification; recheck
primary release evidence if execution reaches that date. Keep public closed.
Stripe/paid entitlements and B2B consent/provenance/aggregation/customer validation
are separately scoped after their gates. Do not create automation, push or publish
merely because an older roadmap listed them.
