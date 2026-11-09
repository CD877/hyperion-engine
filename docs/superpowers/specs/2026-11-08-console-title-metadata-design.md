# Console titles count: IGDB-cited tags for Xbox and PlayStation history

Status: design v1.1, 2026-11-08, written on Fable 5.1 for Dennie's approval. An Opus builder
check read v1 against the code the same day; its questions are settled in §5 and listed in
§9 as the author's calls. Nothing built.
Direction chosen by Dennie on 2026-11-08: console history must count toward the profile
first ("the former, we need to get this fixed asap"); console-only picks are a later project.

## 1. Where this starts

The profile already accepts connected console history in two shapes
(`profile/connected.py`, `profile/xbox_history.py`):

- a **joined** game: the provider title matched exactly one Steam catalog row by normalised
  name, so its minutes and last-played date ride that row's Steam tags, facets and vector
  (`ConnectedGame`);
- a **native** game: no safe join, so it enters the profile as an `ExternalGameSource`
  carrying its own `tags`/`facets`, weighted `log1p(max(1, minutes))`, and embedded from
  name + tags by `enrich_external_sources`. `project_affinity(external_sources=...)` counts
  those tags in the fingerprint and anchors. PlayStation natives get tags from the reviewed
  registry (`profile/playstation_metadata.py`); Xbox natives get `tags=()`.

Live read of the owner's projection on 2026-11-08 (`load_connected_projection`, read-only):

| | Count |
|---|---|
| Joined games (any platform) | 124 (40 with Xbox play, 85 with PlayStation play) |
| Native games | 79 |
| Native with no tags at all | 77, every one of them Xbox |
| Native PlayStation (both tagged from the registry) | 2 |

So 77 console titles sit in the profile today and contribute nothing: an entry with no tags
adds no fingerprint support, no anchor, no facet, and its vector is the name alone. Nearly
all are Xbox 360 titles (the 360 history has 104 titles; 74 of them stay native). Examples:
Halo 3, Gears of War 2, Fable II, Mass Effect 2, DARK SOULS, Viva Piñata, TEKKEN 6, KOF
XIII, Persona 4 Arena, Marvel vs. Capcom 2.

Why names fail: the Xbox 360 dashboard stores abbreviated names ("TC's GRAW", "COD: Black
Ops II", "DB: Raging Blast 2", "U. MARVEL VS. CAPCOM 3", "SuperStreetFighter2THD"), Steam
names carry editions or years ("Mass Effect (2007)", "Mortal Kombat Komplete Edition",
"Grand Theft Auto IV: The Complete Edition"), and about half the titles were never on
Steam at all (Halo, Gears, Fable, Forza, PGR, Viva Piñata, Trials HD, Hexic).

The catalog's `igdb_game_id` column is NULL on all 19,274 rows: the `canonical-ids` backfill
never ran because the live stack has no IGDB credentials.

## 2. Intent

Every console title in a connected history that IGDB can identify should carry the catalog's
own tag vocabulary into the profile, cited to the IGDB record, so the owner's console play
shapes the fingerprint, the interest anchors and the three modes the same way reviewed
PlayStation titles already do. Where IGDB also names the title's Steam release and the
catalog holds that row, the title joins the Steam row instead, as the hand-written
`_ALIASES` already do for thirteen PlayStation editions.

Success, measured on the owner's library the day it ships: the native-without-tags count
falls from 77 to the handful IGDB cannot identify, and `backend/scripts/preview_runs.py`
before/after shows anchors or picks that only console play can explain (Halo/Gears-style
shooters, the Xbox 360 fighting-game run, Fable/Mass Effect RPGs) without displacing the
Steam-supported anchors.

## 3. Goals, non-goals, anti-goals

Goals

1. Xbox native titles get IGDB-cited tags in the catalog vocabulary and facets from the
   existing facet rules; PlayStation natives that the reviewed registry does not cover get
   the same fallback.
2. An Xbox title whose IGDB record names a Steam release that exists in the catalog joins
   that Steam row (minutes and dates merge as `merge_history` already does).
3. Resolution is a shared, public, cited table written by an operator command, so a profile
   build stays free of provider I/O and the result is reviewable before it is committed.
4. Every acceptance rule is exact and auditable. A title IGDB cannot identify to the rule
   stays exactly as it is today: native, tagless, counted in the Xbox totals.

Non-goals (this project)

- Console-only recommendations, Xbox in `RunContext.platform`, new catalog rows for
  console-exclusive games, catalog cross-platform columns. These are the "console picks"
  project Dennie deferred.
- Backfilling `catalog_games.igdb_game_id` for the Steam catalog. Useful later; not needed
  here (the join uses the IGDB game's own `external_games`).
- GOG history. `connected.py` does not load GOG today; unchanged.
- Running resolution inside the sync worker. The first version is an operator command;
  a worker hook after an Xbox/PSN stage is the natural second step and is listed in §10.
- Any new PlayStation join rule. The PSN edition logic (`project_history`) stays as it is;
  PSN only gains the tag fallback for natives.

Anti-goals (would make this a failure even if it works)

- Guessed identity. No fuzzy or similarity-score acceptance; IGDB's search ranking is only
  a candidate list, never a decision.
- Invented metadata: tags not traceable to a named IGDB field on the cited record, or
  console hours or engagement inferred from unlock counts, gamerscore or achievement ratios.
  Xbox reports no minutes for Xbox 360 titles; those titles count at the floor weight
  (`log1p(1)`), honestly, as "played, duration unknown".
- A profile build or request path that calls IGDB.
- Per-account data in the shared table. It holds title names and public game metadata only.

## 4. Constraints

- Keep the stack and locks: FastAPI/SQLAlchemy async, PostgreSQL 16, explicit migrations
  (next is 0023), no runtime DDL, no new broker. The IGDB client (`catalog/igdb.py`) and the
  `IGDB_CLIENT_ID`/`IGDB_CLIENT_SECRET` settings exist; the client only knows
  `/external_games` and must grow a `/games` query.
- IGDB facts verified against api-docs.igdb.com on 2026-11-08: 4 requests/second, 8 open
  requests; `search "..."` on `/games` ranks by name similarity and combines with `where`
  and `limit`; expander dot notation works (`genres.name`); on Game, `category` is
  deprecated in favour of `game_type` (enum values unchanged: 0 main_game, 1 dlc_addon,
  2 expansion, 3 bundle, 4 standalone_expansion, 5 mod, 6 episode, 7 season, 8 remake,
  9 remaster, 10 expanded_game, 11 port, 12 fork, 13 pack, 14 update); on External Game,
  `category` is deprecated in favour of `external_game_source` (Steam = 1, GOG = 5,
  Microsoft = 11, Xbox Marketplace = 31, PlayStation Store US = 36). Request both the new
  and deprecated field where cheap, read the new one first.
- IGDB terms: free for non-commercial use under the Twitch Developer Services Agreement;
  commercial use needs Twitch's agreement. Fine for the private stack; a public-release
  blocker to record in `docs/SECURITY.md`'s gate list, not solved here.
- Human dependency, on the critical path: Dennie registers a Twitch application
  (dev.twitch.tv/console/apps, category "Application Integration", any OAuth redirect such as
  `http://localhost`), generates a client secret, and puts `IGDB_CLIENT_ID` and
  `IGDB_CLIENT_SECRET` into the private stack's environment file. Until then everything is
  proven with a fake transport, exactly as the Xbox lane was before its live exchange.
- The coordinator never builds, deploys or operates the private stack; a dedicated build
  session does (migration 0023, image rebuild, the one-off command, Sync is not needed).
- Model roles, per Dennie's standing rule: this design and the builder check on the
  judgement tier (Fable/Opus); the implementation session on Sonnet to the fixed design; the
  code review on Opus; the deploy and the real-library read in a Sonnet operator session.

## 5. Design

### 5.1 The shared table (migration 0023)

`console_title_metadata`, shared-public like `game_achievement_pcts` (no `steam_id`, no
`auth_generation`). `privacy/tables.py` classifies shared tables by absence from its owner
export maps; the table stays absent and a test asserts it has no owner column and no export
entry, so export and erasure are unaffected.

| Column | Meaning |
|---|---|
| `platform_family` text | `xbox` or `playstation`; part of the primary key |
| `title_key` text | the projection's own key: `xbox_title_key(name)` for Xbox rows, `title_key(name)` for PSN rows; part of the primary key |
| `provider_name` text | the provider's spelling, first seen |
| `resolution` text | `matched`, `aliased`, `ambiguous`, `no_match` |
| `match_basis` text | which rule accepted it: `igdb_name`, `igdb_alternative_name`, `reviewed_alias` |
| `igdb_game_id` bigint, `igdb_name` text, `igdb_url` text, `igdb_game_type` smallint, `igdb_platforms` jsonb, `first_release_year` int | the cited record; NULL unless `matched`/`aliased` |
| `steam_app_ids` jsonb (array of int) | every Steam `uid` on the record's `external_games` (source 1) that parses as a positive integer, in IGDB order; empty when none. Presence in `catalog_games` is checked at projection time, never stored |
| `provider_platform_ids` jsonb (array of int) | the union of IGDB platform ids the provider rows for this key implied (§5.2 step 2) |
| `tags` jsonb (array) | catalog-vocabulary tags in mapping order; empty for non-matches |
| `raw_attributes` jsonb | the IGDB field values the tags were derived from: `genres`, `themes`, `player_perspectives`, `game_modes`, `keywords` (names) |
| `mapping_version` text | the vocabulary map version that produced `tags` |
| `resolved_at`, `checked_at` timestamptz | when the record was decided; when IGDB was last asked |

Re-ask policy: `matched`/`aliased` rows are stable until `--refresh`; `ambiguous`/`no_match`
rows are re-asked after 30 days or when the alias file changes (the alias file's hash is part
of the row's `checked_at` decision; builder's call how to store it).

### 5.2 The operator command

`python -m hyperion.catalog console-metadata [--dry-run] [--refresh] [--platform xbox|playstation] [--limit N]`

1. Collect distinct `(platform_family, title_key, provider_name, provider_platform_ids)` from
   `xbox_evidence` title rows with `title_type` in {Game, DGame} and `psn_evidence` game rows
   in `GAME_CATEGORIES` or trophy-only titles, across all accounts. Names only; the command
   never reads minutes, dates or unlocks. Skip keys that already join by the existing
   exact-name rule or by the PlayStation registry: only titles that would stay native are
   asked.
2. For each key not resolved (or due): query IGDB `/games` with
   `search "<name>"; fields name,alternative_names.name,alternative_names.comment,game_type,category,platforms,first_release_date,url,genres.name,themes.name,player_perspectives.name,game_modes.name,keywords.name,external_games.external_game_source,external_games.category,external_games.uid; where platforms = (<provider platform ids>); limit 20;`
   where provider platform ids map from the row: Xbox360 → 12, XboxOne/Durango → 49,
   Scarlett → 169, WindowsOneCore → 6; PSN ps4_game/CUSA → 48, ps5_native_game/PPSA → 167,
   trophy platforms PS3 → 9, PSVITA → 46, PSP → 38. A key seen on several provider platforms
   uses the union of their ids. A row whose platform value is unmapped (PC/Win32, mobile,
   missing, `pspc_game`, an unknown PSN category) uses the whole family set instead: Xbox
   {11, 12, 49, 169, 6}, PlayStation {7, 8, 9, 38, 46, 48, 167}. The `where platforms` clause
   is never dropped: the family set is the loosest filter allowed.
3. Accept a candidate only when every rule holds:
   - `game_type` (else `category`) in {0 main_game, 4 standalone_expansion (added 2026-11-09),
     8 remake, 9 remaster, 10 expanded_game, 11 port};
   - the candidate's `name` or one of its `alternative_names.name`, passed through the same
     key function as the provider name, equals the provider key exactly
     (`match_basis` `igdb_name` or `igdb_alternative_name`);
   - exactly one candidate satisfies the two rules above. Two or more → `ambiguous` with the
     candidate ids in `raw_attributes`; none → try the reviewed alias (next step). Nothing
     breaks an IGDB-side tie, not even a Steam uid: choosing between two IGDB games would be
     a guess about which game was played.
4. Reviewed aliases (`profile/console_aliases.py`): a versioned tuple of
   `(platform_family, provider name, full title)` for abbreviated dashboard names, e.g.
   `("xbox", "TC's GRAW", "Tom Clancy's Ghost Recon Advanced Warfighter")`,
   `("xbox", "COD: Black Ops II", "Call of Duty: Black Ops II")`,
   `("xbox", "U. MARVEL VS. CAPCOM 3", "Ultimate Marvel vs. Capcom 3")`. An alias is a
   hypothesis, not a decision: the command searches IGDB for the full title and applies rule 3
   to it; a hit records `aliased`/`reviewed_alias`, a miss records `no_match`. The builder
   writes the initial alias list from the owner's current no-match report (about 25 of the
   77); every alias must name a real title and the file carries the same no-fuzzy comment as
   `_ALIASES`.
5. Map the accepted record's attributes to tags (§5.3), store the row, print one line per
   title: provider name → resolution, basis, IGDB name, URL, tags. `--dry-run` prints without
   writing. Pace at IGDB's limit (the existing 0.3 s delay is fine), retry 429/5xx as the
   client already does, stop after 20 consecutive failures (the `grow` default).
6. A run that wrote or changed at least one row ends with one `bump_catalog_version` in the
   same transaction. The profile snapshot identity is day + builder version + ingestion
   revision + catalog version, so this is the existing lever that makes the next profile read
   rebuild and saved runs regenerate; without it a snapshot built between the deploy and the
   first run would stay tagless until the next day, and a later `--refresh` would never
   reach anyone. Public metadata the profile reads changed, which is what the catalog
   version records. Row writes themselves do not bump; one bump per run.

### 5.3 Vocabulary mapping (`catalog/igdb_vocabulary.py`, `IGDB_TAG_MAP_VERSION = "igdb-tags-v1"`)

Static, hand-reviewed, from IGDB attribute names to catalog tag keys. Only the target
spellings below exist in the live vocabulary (451 keys on 2026-11-08); a unit test checks every
target against a checked-in snapshot of the vocabulary (`tests/catalog/fixtures/catalog_tag_vocabulary.json`, public tag names only), and the command drops any target absent from the live
vocabulary with a warning rather than writing it.

Genres: Point-and-click → Point & Click, Adventure · Fighting → Fighting · Shooter → Shooter ·
Music → Music, Rhythm · Platform → Platformer · Puzzle → Puzzle · Racing → Racing · Real Time
Strategy (RTS) → RTS, Strategy · Role-playing (RPG) → RPG · Simulator → Simulation · Sport →
Sports · Strategy → Strategy · Turn-based strategy (TBS) → Turn-Based Strategy, Strategy ·
Tactical → Tactical · Hack and slash/Beat 'em up → Hack and Slash, Beat 'em up · Quiz/Trivia →
Trivia · Pinball → Pinball · Adventure → Adventure · Indie → Indie · Arcade → Arcade · Visual
Novel → Visual Novel · Card & Board Game → Card Game, Board Game · MOBA → MOBA.

Themes: Action → Action · Fantasy → Fantasy · Science fiction → Sci-fi · Horror → Horror ·
Thriller → Thriller · Survival → Survival · Historical → Historical · Stealth → Stealth ·
Comedy → Comedy · Business → Economy · Drama → Drama · Sandbox → Sandbox · Educational →
Education · Kids → Family Friendly · Open world → Open World · Warfare → War · Party → Party
Game · 4X (explore, expand, exploit, and exterminate) → 4X · Erotic → Sexual Content · Mystery →
Mystery · Romance → Romance · Non-fiction → (nothing).

Player perspectives: First person → First-Person · Third person → Third Person · Bird view /
Isometric → Isometric, Top-Down · Side view → Side Scroller, 2D · Text → Text-Based · Virtual
Reality → VR · Auditory → (nothing).

Game modes: Single player → Singleplayer · Multiplayer → Multiplayer · Co-operative → Co-op ·
Split screen → Split Screen, Local Multiplayer · Massively Multiplayer Online (MMO) →
Massively Multiplayer · Battle Royale → Battle Royale.

Keywords: a keyword maps only when its casefolded name equals a casefolded catalog tag key
after collapsing spaces and hyphens ("martial arts", "zombies", "mechs", "ninja", "pirates",
"superhero", "vampire", "dinosaurs"); at most eight, in IGDB order. Nothing else from
keywords.

Dedupe preserving first occurrence. Weights are uniform (the native source's `base_weight`),
exactly as the reviewed PlayStation tags are today; the catalog IDF already discounts
Singleplayer/Action in the fingerprint and anchors. Facets come from the existing
`extract_facets(dict.fromkeys(tags, 1), name)`, so a name rule can still fire (Street
Fighter → 2D Fighter) even though IGDB has no subgenre tags.

### 5.4 Projection changes

`load_connected_projection` loads every `console_title_metadata` row (small; one query, no
provider I/O) into a mapping `(platform_family, title_key) → ConsoleTitleMetadata` and passes
it to `project_xbox` and `project_connected` (both pure functions gain a keyword argument
defaulting to an empty mapping, so existing tests and `psn/identities.py` callers are
unchanged).

`project_xbox`, per title, in this order:

1. existing rule: exactly one Steam name hit → join (unchanged);
2. new: a `matched`/`aliased` record of which **exactly one** `steam_app_ids` entry is a
   positive id present in the catalog index → join that row with basis `igdb_steam_release`.
   Zero or several catalog rows among the record's Steam ids → no join (rule 3). Several
   name hits do not change this: when the record's single catalog Steam id is one of them it
   joins that row and the others lose their uncertain marks; when the record has none or
   several, the name hits stay uncertain as today and the title goes to rule 3;
3. new: a `matched`/`aliased` record without a join → native with `name=record.igdb_name`,
   `tags=record.tags`, `facets=extract_facets(dict.fromkeys(tags, 1), igdb_name)`,
   `metadata_source_urls=(record.igdb_url,)`; `source_id` stays `xbox:<provider key>` so the
   identity is stable whatever the resolution later becomes;
4. otherwise exactly today's behaviour (native, tagless, provider name; several name hits stay
   uncertain).

An `igdb_steam_release` join is a full join, identical to an exact-name join: the app is in
`connected.app_ids`, so it counts as known for discovery scope and edition suppression, Xbox
completion records can suppress the Steam candidate as `observed_completed` while its reported
state is unknown, and Quick check facts carry no `uncertain_join`. A store's own id for the
same game is a stronger identity claim than the name equality those joins already rest on;
giving it a weaker basis would make the Steam row both played and unplayed at once.

`project_history` (PSN) uses the console record in both places it looks up reviewed metadata
for a native game: the identity lookup (`lookup_playstation_metadata(name) or entry`) and the
`native_games` loop that sets name, tags, facets and URLs. The fallback order is reviewed
metadata, reviewed catalog entry, console record; the native identity keeps its existing
`:ps4-original` and `:trophy:<platform>` suffix rules, so the table key (`title_key(name)`)
and the native identity may differ, as they already do for reviewed entries. The name
follows the same convention as Xbox: the cited record's name replaces the provider's, which
is what reviewed PlayStation metadata already does. No new PSN join.

Per-basis counts (`matched_by_name`, `matched_by_igdb`, `tagged_native`, `untagged_native`)
travel on `ConnectedHistory` (new fields with zero defaults), because `merge_history` folds
`XboxProjection` away before the builder sees anything. The builder's `xbox_catalog_matches`
evidence ref gains a `console_metadata` field with those counts, and its limitation text
("Titles join only on an exact name match to one catalog game") is rewritten to name both
join bases. `ConnectedGame`/`ExternalGameSource` shapes are unchanged
(`metadata_source_urls` already exists and `citation()` already prints it).

### 5.5 Versions and invalidation

`BUILDER_VERSION` → `evidence-v1.5.4-console-title-metadata`. Native `feature_hash` includes
tags and URLs, so snapshots differ; profiles rebuild on the next request as they did for
every builder bump. The policy version is unchanged (no ranking rule changes; membership
inputs change, as they do after any sync). The catalog version moves once per command run
that wrote rows (§5.2 step 6), never per row and never from the profile path. Saved runs
regenerate because their inputs' profile reference moves, which is the existing behaviour.

### 5.6 What the user sees

Nothing new is designed here. The `/dna` Xbox and PlayStation cards already list titles; the
"How you play" and anchors sections change only because the data behind them does. A joined
title's reason text can now cite an Xbox 360 game by name through the existing evidence
rules; a native title can appear as a cited external source the way reviewed PlayStation
titles do. Wording rules stand: nothing says dropped/bounced/abandoned.

## 6. Acceptance

1. Unit tests: mapping targets ⊆ vocabulary snapshot; acceptance rule (exact key on name or
   alternative name, game_type filter, ambiguity, alias-as-hypothesis) against a fake
   transport with realistic IGDB shapes for at least Halo 3 (matched, no Steam id → tagged
   native), DARK SOULS (platforms 9, 12, 6, one Steam uid in the catalog → joined), "TC's
   GRAW" (alias verified), "Grand Theft Auto V" (two catalog rows by name, two Steam uids on
   the record both in the catalog → no join, tagged native, name hits stay uncertain), a
   fixture where the single catalog Steam id is one of two name hits (joins it, the other
   loses its uncertain mark), "Halo Waypoint" (no game-type candidate → no_match), two IGDB
   candidates with the same key (ambiguous); `project_xbox` for each outcome in §5.4 and the
   merge with PSN; PSN fallback in both lookups; the privacy classification test; the
   command's version bump happens once and only when rows changed; migration up/down on a D0
   disposable target.
2. Existing suites green: `python -m pytest`, ruff, ruff format, mypy; frontend untouched.
3. Dated real-library read, committed as
   `docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md`:
   the command's full report for the owner (77 titles: how many matched by name, by alias,
   joined to Steam, ambiguous, no match, with the IGDB URLs), and `preview_runs.py` before and
   after per mode and scope (rollback-only, snapshot built in session), with a plain reading of
   which anchors and picks console play explains. That read is the gate for keeping the alias
   list; a wrong identity found there is fixed before deploy.
4. Deploy (build session): backup, migration 0023, rebuild, run the command once with the
   live credentials, check `native_tagless` on the owner's projection, no Sync needed.

## 7. Risks and the honest limits

- Xbox 360 minutes are unknown to the API; those titles weigh `log1p(1)` each. Taste-wise
  that is right (genre presence), hour-wise the profile will still under-represent the 360
  era relative to Steam. Any stronger weight would be inference; not here.
- IGDB alternative names include acronyms but not every dashboard abbreviation; the alias
  list carries the rest and must be kept per owner library as more identities link (Dennie's
  two other gamertags are still unlinked).
- A Steam join through IGDB is still an edition judgement by IGDB: a 360 original joining a
  Steam row that is a later port of the same IGDB game is intended (same game); a remaster is
  a separate IGDB game and never joins the original. If the read shows a wrong join, the rule
  tightens, not the data.
- Commercial IGDB terms before any public exposure.

## 8. Left to the builder

- Exact storage of the alias-file hash for re-ask decisions; exact JSON shapes for
  `raw_attributes`; the per-basis counter names; test fixture layout.
- Whether to extend `IGDBClient` with a generic `query(endpoint, body)` or a dedicated
  `search_games`; keep the retry/token code shared.
- The command's progress logging and the `--limit` semantics (titles asked this run).
- Where in `catalog/__main__.py` the subcommand sits and how it opens the session (the `grow`
  and `canonical-ids` commands are the pattern).

## 9. Calls the author made after the builder check (for Dennie to check while reading)

1. An IGDB Steam join behaves exactly like an exact-name join for membership, completions and
   Quick check (§5.4). The visible effect: a Steam game you played on Xbox 360 stops being
   offered as a discovery and, if an Xbox record says you finished it, is excluded while its
   state is unknown, exactly as a PlayStation edition alias does today.
2. A record with zero or several Steam releases in the catalog never joins; it becomes a
   tagged native. Nothing breaks an IGDB-side tie.
3. Tagged natives take the IGDB name on both platforms (embedding, facet name rules, edition
   suppression and franchise stems all read the name); the Xbox identity stays the provider
   key.
4. The command bumps the catalog version once per run that changed rows, so snapshots and
   saved runs pick the change up the same day.
5. Unmapped provider platform values fall back to the platform family set, never to an
   unfiltered search.

## 10. Later, not now

- Worker hook: ask IGDB for new native titles at the end of an Xbox/PSN stream, with the
  same table and rules, so a newly connected account is enriched without an operator.
- Console-only picks: new catalog rows for console exclusives from these same records,
  `RunContext.platform` gaining `xbox`, retrieval filter and catalog cross-platform columns.
- `canonical-ids` backfill for the Steam catalog once credentials exist (cheap, <1 minute).
- GOG history into `connected.py`.
