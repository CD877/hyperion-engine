# PlayStation Catalog Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Grow the PlayStation scope from 78 rows to thousands by labelling Steam rows IGDB records as released on PS4/PS5, publishing IGDB-cited PlayStation-native rows, and joining PSN/Xbox history to them.

**Architecture:** One operator command, `python -m hyperion.catalog playstation-catalog`, runs a native pass then a flag pass in one transaction, writing a provenance row per catalog row into a new public table `catalog_igdb_platforms` (migration 0024). The PSN and Xbox projections gain IGDB-id joins through `console_title_metadata`. Retrieval only learns to skip withdrawn rows.

**Tech Stack:** Python 3.12, SQLAlchemy async, Alembic, PostgreSQL 16, httpx (existing `IGDBClient`), pytest with the `db_factory` disposable-SQL fixture.

**Spec:** `docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md` (read it first; section numbers below refer to it).

## Global Constraints

- Base branch `codex/playstation-ingestion` at `df17106`; work on a feature branch, open a PR into it, never push the base.
- IGDB platform ids: PS4 `48`, PS5 `167`. Accepted `game_type`: `0, 8, 9, 10, 11` (`catalog.console_titles.ACCEPTED_GAME_TYPES`).
- Steam external source `1`, PlayStation Store US `36`; new queries filter `external_game_source`, not the deprecated `category`.
- Steam uid batches of 250 (`igdb._MAX_BATCH`); IGDB result cap 500.
- Native catalog id `playstation:igdb-<igdb id>`; key `catalog.playstation.native_catalog_key(catalog_id)`.
- Tag map `igdb-tags-v1` (`igdb_vocabulary.IGDB_TAG_MAP_VERSION`); native rows need at least 3 mapped tags.
- Default `--min-ratings` 10; re-ask after 30 days; `--refresh` forces.
- `BUILDER_VERSION = "evidence-v1.5.5-playstation-igdb-catalog"`; policy version unchanged.
- One catalog-version bump per run that changed rows; `publish_catalog_changes(..., bump=False)` inside the run.
- No IGDB summary text stored; no PS Store link or PS release identity on flagged Steam rows; native rows carry only `PS4`/`PS5` labels.
- Nothing is deleted. Withdrawn rows keep key, vector, identities and joins.
- No live network in tests. Backend checks: `python -m pytest`, `python -m ruff check`, `python -m ruff format --check`, `python -m mypy` from `backend`.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; the PR body ends with the Claude Code line.

## Review Focus

1. A second run with nothing due changes no row and does not bump the catalog version (Task 5 test `test_rerun_with_nothing_due_is_a_no_op`).
2. A client error halfway through a run leaves no rows, no labels and no bump (Task 5 test `test_failure_mid_run_rolls_back_everything`).
3. An IGDB name whose `title_key` is empty (only symbols) is skipped as `unnamed`, never published and never counted as a shared key (Task 4 test `test_unnamed_record_is_skipped`).
4. A PS Store URL that fails `StoreLink` (http, other host) is ignored, not raised (Task 4 test `test_invalid_store_url_is_ignored`).
5. A `native_catalog_key` colliding with an existing catalog key skips that game as `key_collision`, and the run continues (Task 4 test `test_key_collision_skips_only_that_game`).

---

### Task 1: Migration 0024, model, withdrawn status in retrieval

**Files:**
- Create: `backend/migrations/versions/0024_catalog_igdb_platforms.py`
- Create: `backend/src/hyperion/models/catalog_igdb_platform.py`
- Modify: `backend/src/hyperion/models/__init__.py`, `backend/src/hyperion/models/catalog_game.py` (status comment), `backend/src/hyperion/recommender/retrieval.py` (`fetch`)
- Test: `backend/tests/data/test_catalog_igdb_platform_model.py`, `backend/tests/data/test_schema_contract.py`, `backend/tests/recommender/test_retrieval_withdrawn.py`

**Interfaces:**
- Produces: model `CatalogIgdbPlatform` (table `catalog_igdb_platforms`) with columns from spec 5.1: `app_id` (BigInteger PK, FK `catalog_games.app_id`), `origin` Text, `resolution` Text, `igdb_game_id` BigInteger NULL, `igdb_parent_game_id` BigInteger NULL, `igdb_url` Text NULL, `igdb_game_type` SmallInteger NULL, `igdb_platforms` int[] default `{}`, `added_platforms` text[] default `{}`, `playstation_store_url` Text NULL, `tag_map_version` Text NULL, `withdrawn_reason` Text NULL, `checked_at` timestamptz NOT NULL. Constants in the model module: `ORIGINS = ("steam_flag", "igdb_native")`, `RESOLUTIONS = ("flagged","not_on_playstation","no_match","ambiguous","shared_release","registry_owned","native_owned","published","withdrawn")`, `WITHDRAWN_REASONS = ("now_on_steam","registry_owned","ambiguous","no_longer_on_playstation")`.
- Produces: `catalog_games.metadata_status` admits `withdrawn` (CHECK `ck_catalog_metadata_status` becomes `IN ('minimal','ready','withdrawn')`).

- [ ] **Step 1: Write failing tests.** `test_catalog_igdb_platform_model.py`: inserting a row with `origin="other"` raises `IntegrityError` (`ck_catalog_igdb_origin`); `resolution="guess"` raises (`ck_catalog_igdb_resolution`); `withdrawn_reason="x"` raises (`ck_catalog_igdb_withdrawn_reason`, NULL allowed); a `catalog_games` row with `metadata_status="withdrawn"` inserts. `test_schema_contract.py`: head revision `"0024"`. `test_retrieval_withdrawn.py`: with three catalog rows (ready, minimal, withdrawn) all matching a query, `SQLCandidateRepository.fetch` returns only the first two in each of `platform` `all`, `pc`, `playstation` (withdrawn row labelled PS4).
- [ ] **Step 2: Run them; expect failures** (`python -m pytest tests/data/test_catalog_igdb_platform_model.py tests/data/test_schema_contract.py tests/recommender/test_retrieval_withdrawn.py -v`).
- [ ] **Step 3: Implement.** Migration 0024 `down_revision = "0023"`, mirroring 0023's structure (CHECK names above, index `idx_catalog_igdb_platforms_game` on `igdb_game_id`, downgrade restores the two-value CHECK after setting any `withdrawn` row back to `ready`). Register the model wherever 0023 registered `ConsoleTitleMetadata` (models `__init__`, any table inventory tests). In `fetch`, add `CatalogGame.metadata_status != "withdrawn"` to the base statement for every scope.
- [ ] **Step 4: Run the three test files and `tests/data` + `tests/recommender`; expect PASS.**
- [ ] **Step 5: Commit** `feat(catalog): catalog_igdb_platforms provenance table and withdrawn rows (0024)`.

### Task 2: IGDB client reads for the PlayStation catalog

**Files:**
- Modify: `backend/src/hyperion/catalog/igdb.py`
- Test: `backend/tests/catalog/test_igdb.py`

**Interfaces:**
- Produces on `IGDBGameRecord` (new fields with defaults so existing constructors keep working): `version_parent: int | None = None`, `total_rating_count: int | None = None`, `cover_image_id: str | None = None`, `playstation_store_urls: tuple[tuple[int | None, str], ...] = ()` (from the record's own `external_games` with source 36, as `(platform id or None, url)`).
- Produces constants: `PLAYSTATION_PLATFORM_IDS = (48, 167)`; `PLAYSTATION_WALK_FIELDS = GAME_SEARCH_FIELDS + ",version_parent,total_rating_count,cover.image_id,external_games.url,external_games.platform"`; `PLAYSTATION_NAME_FIELDS = "name,alternative_names.name,version_parent"`; `STEAM_CLAIM_FIELDS = "uid,game.id,game.name,game.url,game.game_type,game.category,game.platforms,game.version_parent"`.
- Produces: `build_playstation_walk_query(*, after_id: int, min_ratings: int | None, fields: str, limit: int = 500) -> str`, e.g. for `after_id=0, min_ratings=10`: `fields <fields>; where platforms = (48,167) & game_type = (0,8,9,10,11) & id > 0 & total_rating_count >= 10; sort id asc; limit 500;` (no rating clause when `min_ratings is None`).
- Produces on `IGDBClient`:
  - `async def lookup_steam_games(self, app_ids: Sequence[int]) -> dict[int, tuple[IGDBGameRecord, ...]]`: `/external_games`, `where external_game_source = 1 & uid = (...)`, batches of `_MAX_BATCH`, every distinct claimed game per app id sorted by game id (no tie-break); app ids IGDB does not know are absent.
  - `async def games_by_ids(self, ids: Sequence[int], *, fields: str = PLAYSTATION_WALK_FIELDS) -> dict[int, IGDBGameRecord]`: `/games where id = (...)`, batches of `_MAX_BATCH`.
  - `async def walk_playstation_games(self, *, min_ratings: int | None, fields: str = PLAYSTATION_WALK_FIELDS) -> AsyncIterator[IGDBGameRecord]`: keyset pages on `id` until a page shorter than the limit.

- [ ] **Step 1: Write failing tests** (fake transport as the existing `test_igdb.py` does): the walk query string above exactly; `lookup_steam_games([620, 730])` with a payload where uid `"620"` is claimed by games 5 and 9 returns `{620: (rec5, rec9)}` and the body contains `external_game_source = 1` and `uid = ("620","730")`; 300 app ids make two requests (250 + 50); `walk_playstation_games` sends `id > 0` then `id > <last id of page 1>` and stops after a short page; `_record` reads `version_parent`, `total_rating_count`, `cover.image_id`, and `playstation_store_urls == ((167, "https://store.playstation.com/en-us/product/X"),)` from a source-36 entry, ignoring source-1 entries there.
- [ ] **Step 2: Run `python -m pytest tests/catalog/test_igdb.py -v`; expect the new tests to fail.**
- [ ] **Step 3: Implement** in `igdb.py`; for `lookup_steam_games` parse each row's nested `game` object with `_record`.
- [ ] **Step 4: Run `tests/catalog/test_igdb.py`; expect PASS.**
- [ ] **Step 5: Commit** `feat(catalog): IGDB Steam claims, id lookups and the PlayStation walk`.

### Task 3: Flag pass (spec 5.3)

**Files:**
- Create: `backend/src/hyperion/catalog/playstation_igdb.py`
- Modify: `backend/src/hyperion/catalog/playstation_registry.py` (add `registry_title_keys`)
- Test: `backend/tests/catalog/test_playstation_igdb_flags.py`

**Interfaces:**
- Consumes: Task 1 model, Task 2 client methods.
- Produces in `playstation_registry.py`: `def registry_title_keys() -> frozenset[str]`: `title_key` of every entry's name, aliases and `steam_names`.
- Produces in `playstation_igdb.py`:
  - `PS_LABELS: Mapping[int, str] = {48: "PS4", 167: "PS5"}`; `REASK_AFTER = timedelta(days=30)`; `MIN_NATIVE_TAGS = 3`; `DEFAULT_MIN_RATINGS = 10`.
  - `class PlaystationIGDB(Protocol)` with the three Task 2 methods.
  - `@dataclass(frozen=True) class PartResult: counts: dict[str, int]; examples: dict[str, list[str]]; changed: int` (examples hold at most 25 names per resolution).
  - `@dataclass(frozen=True) class SteamFlagDecision: app_id: int; resolution: str; record: IGDBGameRecord | None = None; parent: IGDBGameRecord | None = None; labels: tuple[str, ...] = ()`.
  - `def decide_steam_flags(app_ids: Sequence[int], claims: Mapping[int, tuple[IGDBGameRecord, ...]], parents: Mapping[int, IGDBGameRecord], *, native_igdb_ids: frozenset[int], existing_igdb: Mapping[int, int | None]) -> list[SteamFlagDecision]` (pure; steps 3-6 of spec 5.3; group key is `record.version_parent or record.game_id`; labels from the union of record and parent platforms).
  - `async def run_flag_pass(session: AsyncSession, client: PlaystationIGDB, *, now: datetime, refresh: bool, limit: int | None) -> PartResult`: selects due candidates (spec 5.3 step 1; `registry_owned` recorded without a lookup; prior `native_owned` always due), fetches claims then parents (`games_by_ids` with `PLAYSTATION_WALK_FIELDS` for the distinct `version_parent` ids), applies decisions: `flagged` merges labels into `platforms` (keeping `"PC"` first) and sets `igdb_game_id` when NULL; any resolution other than `flagged` removes labels previously in `added_platforms`; upserts one provenance row per checked app id. `native_igdb_ids` = `igdb_game_id` of non-withdrawn rows with `app_id < 0`.

- [ ] **Step 1: Write failing tests** for `decide_steam_flags` (pure): no claim → `no_match`; claims by games 5 and 9 → `ambiguous`; claimed game of `game_type` 1 only → `no_match`; Steam rows 271590 and 3240220 both resolving to game 1020 → both `shared_release`; game whose id is in `native_igdb_ids` → `native_owned`; platforms `(6, 48)` → `flagged` with labels `("PS4",)`; platforms `(6,)` → `not_on_playstation`; GOTY record (platforms `(6,)`, `version_parent=77`) with parent platforms `(6, 48, 167)` → `flagged`, labels `("PS4","PS5")`, `parent.game_id == 77`; `existing_igdb={620: 999}` while the claim is game 5 → `ambiguous`.
- [ ] **Step 2: Write failing DB tests** (`db_factory`, fake client): a flagged row ends with `platforms == ["PC","PS4"]`, `igdb_game_id` set, provenance `added_platforms == ["PS4"]`; a row whose name matches a registry name is recorded `registry_owned` and the client is never asked about it; a later run where IGDB drops PS4 leaves `platforms == ["PC"]` and resolution `not_on_playstation`; a row with an existing different `igdb_game_id` keeps it; a provenance row checked 10 days ago is not re-asked, 31 days ago is, and `refresh=True` re-asks it.
- [ ] **Step 3: Run `python -m pytest tests/catalog/test_playstation_igdb_flags.py -v`; expect failures.**
- [ ] **Step 4: Implement `registry_title_keys`, `decide_steam_flags`, `run_flag_pass`.** Write catalog rows with `publish_catalog_changes(session, app_id, {...}, bump=False)`.
- [ ] **Step 5: Run the test file; expect PASS. Commit** `feat(catalog): flag Steam rows IGDB records as released on PS4/PS5`.

### Task 4: Native pass with withdrawal (spec 5.4)

**Files:**
- Modify: `backend/src/hyperion/catalog/playstation_igdb.py`, `backend/src/hyperion/catalog/playstation.py`
- Test: `backend/tests/catalog/test_playstation_igdb_native.py`, `backend/tests/catalog/test_cross_platform_catalog.py` (existing registry publisher tests; add one)

**Interfaces:**
- Produces in `playstation.py` (extracted, behaviour unchanged, registry publisher calls them): `async def embed_catalog_rows(session: AsyncSession, games: Sequence[CatalogGame], version: str) -> set[int]` (re-embeds stale rows, returns changed app ids, raises as today on encoder change/invalid output).
- Produces in `playstation_igdb.py`:
  - `def native_catalog_id(igdb_game_id: int) -> str` → `f"playstation:igdb-{igdb_game_id}"`.
  - `def cover_url_for(image_id: str | None) -> str` → `f"https://images.igdb.com/igdb/image/upload/t_cover_big/{image_id}.jpg"` or `""`.
  - `def choose_store_url(record: IGDBGameRecord) -> str | None`: candidates with platform 167, else 48, else platform `None`; drop any URL `StoreLink("playstation", url)` rejects (catch `ValueError`); exactly one left → it, else `None`.
  - `@dataclass(frozen=True) class NativeDecision: record: IGDBGameRecord; resolution: str; tags: tuple[str, ...] = (); labels: tuple[str, ...] = ()` with resolutions `published`, `edition`, `on_steam`, `registry_owned`, `ambiguous`, `too_few_tags`, `unnamed`, `key_collision`.
  - `def decide_native_rows(records: Sequence[IGDBGameRecord], *, name_counts: Mapping[str, int], reserved_keys: frozenset[str], taken_app_ids: frozenset[int], own_app_ids: frozenset[int], vocabulary: frozenset[str], keyword_vocab: Mapping[str, str]) -> list[NativeDecision]` (pure; skip order: `edition` if `version_parent`, `unnamed`, `on_steam` if `steam_uids`, `registry_owned` if any name/alias key in `reserved_keys`, `ambiguous` if `name_counts[key] > 1`, `too_few_tags`, `key_collision` if the key is in `taken_app_ids` and not in `own_app_ids`).
  - `async def run_native_pass(session: AsyncSession, client: PlaystationIGDB, *, now: datetime, min_ratings: int, limit: int | None) -> PartResult`: name pass over the unfloored walk with `PLAYSTATION_NAME_FIELDS` (counts distinct non-edition games per key over name and alternative names), floored walk with `PLAYSTATION_WALK_FIELDS`, publishes or updates native rows per spec 5.4 step 3 (`limit` caps new publications), then fetches by id every published row the floored walk did not return and withdraws per spec 5.4 step 5 (setting `metadata_status="withdrawn"`, removing `added_platforms`, `resolution="withdrawn"`, `withdrawn_reason`). Embeds via `embed_catalog_rows`, assigns identities via `assign_catalog_identities`, ensures public features as the registry publisher does. `reserved_keys` = `registry_title_keys()` ∪ name keys of catalog rows that are not this command's own native rows.
- Produces in `publish_playstation_catalog`: raises `ValueError("registry entry name is held by an IGDB-native row; run playstation-catalog first")` when an entry's name key equals a non-withdrawn row whose `playstation_catalog_id` starts with `playstation:igdb-`.

- [ ] **Step 1: Write failing pure tests**: `test_unnamed_record_is_skipped` (name `"™"`), `test_invalid_store_url_is_ignored` (`http://store.playstation.com/...` and `https://example.com/...` alone → `None`), two PS5 URLs → `None`, one PS5 and one PS4 → the PS5 URL; edition (`version_parent=3`) → `edition`; record with `steam_uids=("620",)` → `on_steam`; alias key in `reserved_keys` → `registry_owned`; `name_counts={"bloodborne": 2}` → `ambiguous`; two mapped tags → `too_few_tags`; `test_key_collision_skips_only_that_game`; platforms `(48, 167, 6)` → labels `("PS4","PS5")`.
- [ ] **Step 2: Write failing DB tests**: a published row has `app_id == native_catalog_key("playstation:igdb-1234")`, `playstation_catalog_id == "playstation:igdb-1234"`, `igdb_game_id == 1234`, `tags` all value 1, an embedding with the verified encoder version, a release identity per label, provenance `published` with `tag_map_version == "igdb-tags-v1"`; a game below the floor on the name pass still makes a same-named floored game `ambiguous`; a published row whose record later lists Steam uid `"620"` becomes `metadata_status == "withdrawn"`, `platforms == []`, reason `now_on_steam`, and its row, key and vector still exist; a published row missing from a later walk with a higher floor stays published; `publish_playstation_catalog` with an entry named like a published IGDB row raises the message above.
- [ ] **Step 3: Run `python -m pytest tests/catalog/test_playstation_igdb_native.py tests/catalog/test_cross_platform_catalog.py -v`; expect failures.**
- [ ] **Step 4: Implement**, extracting `embed_catalog_rows` first and re-running the existing registry tests unchanged.
- [ ] **Step 5: Run both files; expect PASS. Commit** `feat(catalog): publish IGDB-cited PlayStation-native rows and withdraw invalid ones`.

### Task 5: Command and CLI

**Files:**
- Modify: `backend/src/hyperion/catalog/playstation_igdb.py`, `backend/src/hyperion/catalog/__main__.py`
- Test: `backend/tests/catalog/test_playstation_igdb_command.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class PlaystationCatalogResult: native: PartResult | None; flags: PartResult | None; changed: int; bumped: bool; dry_run: bool` with `to_json() -> dict[str, object]`.
- Produces: `async def refresh_playstation_catalog(sessionmaker: async_sessionmaker[AsyncSession], client: PlaystationIGDB, *, part: Literal["flags","native","all"] = "all", min_ratings: int = DEFAULT_MIN_RATINGS, refresh: bool = False, limit: int | None = None, dry_run: bool = False, now: datetime | None = None) -> PlaystationCatalogResult`: one transaction; native then flags; `bump_catalog_version` once when `changed > 0` and not dry run; dry run rolls back.
- Produces: CLI subparser `playstation-catalog` with `--dry-run`, `--refresh`, `--part {flags,native,all}`, `--min-ratings` (default 10), `--limit`; prints per-resolution counts and examples, then the JSON result; credentials read as the `console-metadata` subcommand does.

- [ ] **Step 1: Write failing tests**: a full run changes rows and bumps the catalog version exactly once; `dry_run=True` writes nothing and leaves the version; `test_rerun_with_nothing_due_is_a_no_op`; `test_failure_mid_run_rolls_back_everything` (fake client raises on the third flag batch: no native rows, no labels, no provenance, version unchanged); a native row withdrawn as `now_on_steam` lets its Steam row be `flagged` in the same run; `part="flags"` never calls the walk.
- [ ] **Step 2: Run `python -m pytest tests/catalog/test_playstation_igdb_command.py -v`; expect failures.**
- [ ] **Step 3: Implement `refresh_playstation_catalog` and the subparser** (mirror the `console-metadata` subparser for client construction and output).
- [ ] **Step 4: Run the file plus `python -m hyperion.catalog playstation-catalog --help`; expect PASS and the five options listed.**
- [ ] **Step 5: Commit** `feat(catalog): playstation-catalog operator command`.

### Task 6: PSN joins to native and Steam rows (spec 5.5)

**Files:**
- Modify: `backend/src/hyperion/profile/connected.py`, `backend/src/hyperion/psn/identities.py`
- Test: `backend/tests/profile/test_connected.py`, `backend/tests/profile/test_connected_loader.py`, `backend/tests/psn/test_identity_classification.py`

**Interfaces:**
- Produces: `project_history(..., native_igdb: Mapping[int, tuple[int, ...]] | None = None, catalog_platforms: Mapping[int, frozenset[str]] | None = None)` and the same two keyword arguments on `project_connected`, passed through. `native_igdb` maps an IGDB id to the non-withdrawn native app ids carrying it; `catalog_platforms` maps app id to its labels.
- Produces: `def psn_platform_ok(category: object, trophy_only: bool, listed: set[str], row_platforms: frozenset[str]) -> bool` in `connected.py`: `ps4_game` → `"PS4"` in row; `ps5_native_game` → `"PS5"` in row; trophy-only → `listed` non-empty and a subset of row; anything else → `False`.
- Produces: new bases `igdb_release`, `igdb_game`, `igdb_steam_release`; `_JOINED` gains `"igdb_release": "release"`, `"igdb_game": "game"`, `"igdb_steam_release": "game"`.
- Produces: `load_connected_projection` loads `app_id, name, playstation_catalog_id, igdb_game_id, platforms` for rows with `metadata_status != 'withdrawn'` and passes both maps.

Order inside `project_history`, after the registry join and before the native fallback, for a title with `record = identified_record(console_metadata, "playstation", key)`:
1. one native app in `native_igdb[record.igdb_game_id]` and `psn_platform_ok(...)` → join, basis `igdb_release` with the single evidenced platform (category, or a trophy set listing exactly one), else `igdb_game`; platform check fails → `uncertain.add(app)`, decision `native`/`platform_conflict`;
2. else, not trophy-only, `steam_join(record, positive catalog ids)` → join, basis `igdb_steam_release`; when it is not among the name hits, those hits stay uncertain (as in `project_xbox`);
3. two or more native apps → all uncertain, decision `native`/`ambiguous_igdb`.
An exact-name hit on an app in `native_igdb`'s values that fails `psn_platform_ok` becomes uncertain, not joined.

- [ ] **Step 1: Write failing tests** in `test_connected.py`: `ps4_game` "Bloodborne" with a record for game 1234 and native row -900 labelled PS4 joins -900 with basis `igdb_release`, platform `PS4`; the same with the row labelled PS5 only → uncertain -900, no join; trophy-only "PS3,PS4" against a PS4-only row → uncertain; trophy-only "PS4" → joins; a PSN title "GTA Five" with a record whose `steam_app_ids == (271590,)` joins 271590 with basis `igdb_steam_release`; a trophy-only title with that record does not take the Steam join; two native rows for game 1234 → both uncertain; exact-name "Bloodborne" (no record) on a PS5-only IGDB-native row for a `ps4_game` → uncertain. In `test_identity_classification.py`: the three bases classify as `release` (with platform), `game`, `game`. In `test_connected_loader.py`: a withdrawn native row neither joins by name nor appears in `native_igdb`.
- [ ] **Step 2: Run `python -m pytest tests/profile/test_connected.py tests/profile/test_connected_loader.py tests/psn/test_identity_classification.py -v`; expect failures.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run those files and `tests/profile tests/psn`; expect PASS.**
- [ ] **Step 5: Commit** `feat(profile): join PSN history to IGDB-native and IGDB-linked Steam rows`.

### Task 7: Xbox uncertain mark and builder version

**Files:**
- Modify: `backend/src/hyperion/profile/xbox_history.py`, `backend/src/hyperion/profile/connected.py` (loader passes `native_igdb` to `project_xbox`), `backend/src/hyperion/profile/builder.py`
- Test: `backend/tests/profile/test_xbox_history.py`, `backend/tests/profile/test_builder_sql.py`

**Interfaces:**
- Produces: `project_xbox(..., native_igdb: Mapping[int, tuple[int, ...]] | None = None)`. When no Steam row joins and the identified record's `igdb_game_id` has native apps, those apps join `uncertain`; nothing else changes (no membership, no completions). The module docstring and the `:106-107` comment stay true.
- Produces: `BUILDER_VERSION = "evidence-v1.5.5-playstation-igdb-catalog"`.

- [ ] **Step 1: Write failing tests**: an Xbox title resolving to game 1234 with native row -900 leaves -900 in `uncertain_app_ids`, absent from `xbox_app_ids` and from library membership after `merge_history`; a builder SQL test asserts the new version string on a built snapshot.
- [ ] **Step 2: Run `python -m pytest tests/profile/test_xbox_history.py tests/profile/test_builder_sql.py -v`; expect failures.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `tests/profile`; expect PASS.**
- [ ] **Step 5: Commit** `feat(profile): Xbox play keeps PS-native rows out of discovery; builder 1.5.5`.

### Task 8: Docs, handoff and full checks

**Files:**
- Create: `docs/runbooks/playstation-igdb-catalog.md`, `docs/superpowers/execution/2026-11-09-playstation-catalog/real-library-read.md` (template)
- Modify: `docs/runbooks/playstation-catalog.md` (one paragraph pointing to the new runbook and the registry-first rule), `CLAUDE.md` (new section "PlayStation catalog expansion (2026-11-09 handoff)"), `docs/SECURITY.md` (the IGDB licence line covers artwork URLs too)
- Also commit the spec and this plan if they are not on the branch yet.

- [ ] **Step 1: Write the runbook**: prerequisites (migration 0024, IGDB credentials as for `console-metadata`, run after any `grow` batch), backup with `just backup` as in `catalog-growth.md`, dry runs at `--min-ratings 5`, `10`, `20` with counts recorded, the real run, rollback by restoring the backup, what each resolution means, the registry-first order (run the command before publishing a registry entry an IGDB row holds), and the aggregate probe (PlayStation-scope row count, flagged, native, newly joined PSN titles).
- [ ] **Step 2: Write the real-library-read template** with before/after tables for PlayStation-scope library and discovery runs from `backend/scripts/preview_runs.py` and a dated top-20 factual inspection section.
- [ ] **Step 3: Add the CLAUDE.md handoff** (about 15 lines: command, table, joins, withdrawn status, builder version, what is not done).
- [ ] **Step 4: Run all backend checks from `backend`**: `python -m pytest`, `python -m ruff check`, `python -m ruff format --check`, `python -m mypy`; expect all green.
- [ ] **Step 5: Commit** `docs: PlayStation catalog expansion runbook and handoff`; push the branch and open a PR into `codex/playstation-ingestion`.

## After the branch: operator steps (not this build)

Review with `/code-review high` by the coordinator; merge on Dennie's word; a Sonnet operator session deploys (backup, migration 0024, rebuild, smoke), then, with IGDB credentials present and after the Steam grow finishes: `console-metadata` (PR #29), `playstation-catalog --dry-run` at three floors, the real run, the aggregate probe and the real-library read.
