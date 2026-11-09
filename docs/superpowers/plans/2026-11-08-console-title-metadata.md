# Console Title Metadata Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every IGDB-identifiable Xbox and PlayStation title in a connected history catalog-vocabulary tags (or a Steam-row join) so console play counts toward the profile.

**Architecture:** A shared public table `console_title_metadata` is filled by an operator command that asks IGDB `/games` per native title, accepts a record only on an exact normalised-name match (reviewed aliases are hypotheses IGDB must confirm), and maps IGDB attributes into the catalog's Steam tag vocabulary. `load_connected_projection` loads the table once and passes it to the pure projections, which join an Xbox title to the single catalog Steam release IGDB names or otherwise emit a tagged native source; PSN natives get the same tag fallback. No provider I/O on any profile or request path.

**Tech Stack:** Python 3.12, FastAPI/SQLAlchemy async, Alembic (migration 0023), PostgreSQL 16 (JSONB), httpx + tenacity (`catalog/igdb.py`), pytest with `db_factory` D0 fixtures.

**Spec:** `docs/superpowers/specs/2026-11-08-console-title-metadata-design.md` (same branch, commit `81fa661`). Read it first; this plan argues from it.

## Global Constraints

- Work in a worktree branched from `codex/playstation-ingestion` at or after `81fa661`; never redirect tests to another checkout. From `backend`: `python -m pytest`, `python -m ruff check`, `python -m ruff format --check`, `python -m mypy` must pass before each commit. DB tests use the D0 disposable fixtures (`tests/db_fixtures.py`, `db_factory`); on Windows set `HYPERION_TEST_BASH="C:/Program Files/Git/bin/bash.exe"`. Two pre-existing Windows-only failures are not yours: `tests/evaluation/test_export_baseline.py::test_modified_current_product_source_is_refused`, `tests/test_d0_metadata.py::test_generated_identity_is_persisted_and_reported_before_compose`.
- Migration `0023`, `down_revision = "0022"`, linear head; no runtime DDL; nothing runs at startup. `tests/data/test_schema_contract.py::test_linear_migration_head_is_0022` becomes `..._is_0023`.
- No profile, request or worker path may call IGDB. Only `python -m hyperion.catalog console-metadata` does.
- Acceptance is exact: a candidate is accepted only when `game_type` (else `category`) ∈ {0, 8, 9, 10, 11} and the normalised key of its `name` or one `alternative_names.name` equals the provider key; exactly one such candidate; ties are `ambiguous`; nothing breaks a tie.
- Tag targets must exist in the catalog vocabulary; `IGDB_TAG_MAP_VERSION = "igdb-tags-v1"`; weights are uniform (the native source's `base_weight`).
- Xbox native `source_id` stays `xbox:<xbox_title_key(provider name)>`; an identified native's `name` becomes the IGDB name; `metadata_source_urls = (igdb_url,)`.
- An `igdb_steam_release` join is a full join: same `ConnectedGame`, same membership, completion and Quick check behaviour as an exact-name join. It happens only when exactly one of the record's `steam_app_ids` is a positive catalog app id.
- The command bumps the catalog version once per run that wrote or changed rows, in the same transaction; never per row; never in `--dry-run`.
- `BUILDER_VERSION = "evidence-v1.5.4-console-title-metadata"`; policy version unchanged.
- Shared table: no `steam_id`/`auth_generation`; absent from `privacy/tables.py` maps; title names and public metadata only.
- Nothing user-visible may say dropped, bounced, abandoned, gave up or barely started.
- Commit messages: conventional prefix (`feat(catalog): ...`), end with `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`.

## Review Focus

1. A provider title whose IGDB record carries a Steam uid for a *different edition* that is in the catalog (e.g. a remaster's uid on the original's record) joins the wrong row. Expectation: a record's `steam_app_ids` come only from that record's own `external_games`; test in Task 3 pins that a candidate's uids never include a parent/remaster's.
2. Alias file drift: an alias whose full title IGDB no longer confirms must not keep an old `aliased` row alive forever. Expectation: `--refresh` re-asks identified rows and writes `no_match` when the alias fails; test in Task 8.
3. Names with quotes or non-Latin characters in the IGDB search body break the APICalypse query. Expectation: `"` is escaped, the query stays a valid string; test in Task 3.
4. A title seen on two Xbox identities and two platforms (360 and One) collects one key with the union of platform ids; a record resolved under one is reused by both rows. Test in Task 8 (collection) and Task 5 (projection uses the key, not the row).
5. Catalog rows with negative app ids (PlayStation-native) must never satisfy the Steam join. Test in Task 5.

---

### Task 1: Shared table, model, migration 0023

**Files:**
- Create: `backend/src/hyperion/models/console_title_metadata.py`
- Create: `backend/migrations/versions/0023_console_title_metadata.py`
- Modify: `backend/src/hyperion/models/__init__.py` (import and export the model)
- Modify: `backend/tests/data/test_schema_contract.py:51-57` (head is 0023)
- Test: `backend/tests/data/test_console_title_metadata_model.py`

**Interfaces:**
- Produces: `class ConsoleTitleMetadata(Base)`, `__tablename__ = "console_title_metadata"`, columns exactly: `platform_family: Mapped[str]` (Text, PK), `title_key: Mapped[str]` (Text, PK), `provider_name: Mapped[str]` (Text, not null), `resolution: Mapped[str]` (Text, not null, CHECK in `('matched','aliased','ambiguous','no_match')`, name `ck_console_title_resolution`), `match_basis: Mapped[str | None]` (Text), `igdb_game_id: Mapped[int | None]` (BigInteger), `igdb_name: Mapped[str | None]`, `igdb_url: Mapped[str | None]`, `igdb_game_type: Mapped[int | None]` (SmallInteger), `igdb_platforms: Mapped[list[int]]` (JSONB, server_default `'[]'`), `first_release_year: Mapped[int | None]` (Integer), `steam_app_ids: Mapped[list[int]]` (JSONB, `'[]'`), `provider_platform_ids: Mapped[list[int]]` (JSONB, `'[]'`), `tags: Mapped[list[str]]` (JSONB, `'[]'`), `raw_attributes: Mapped[dict[str, Any]]` (JSONB, `'{}'`), `mapping_version: Mapped[str | None]`, `alias_version: Mapped[str | None]`, `resolved_at: Mapped[datetime | None]` (timestamptz), `checked_at: Mapped[datetime]` (timestamptz, not null). CHECK `platform_family IN ('xbox','playstation')` named `ck_console_title_family`. Index `idx_console_title_igdb_game` on `igdb_game_id`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/data/test_console_title_metadata_model.py
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS

def test_shared_table_has_no_owner_and_is_outside_the_export_maps():
    columns = set(ConsoleTitleMetadata.__table__.columns.keys())
    assert "steam_id" not in columns and "auth_generation" not in columns
    assert "console_title_metadata" not in EXPORT_COLUMNS
    assert "console_title_metadata" not in LEGACY_OWNERS

@pytest.mark.asyncio
async def test_row_roundtrip_defaults_and_resolution_check(db_factory):
    async with db_factory() as db:
        db.add(ConsoleTitleMetadata(platform_family="xbox", title_key="halo3", provider_name="Halo 3", resolution="matched", checked_at=NOW))
        await db.commit()
        row = await db.get(ConsoleTitleMetadata, ("xbox", "halo3"))
        assert row.tags == [] and row.steam_app_ids == [] and row.raw_attributes == {}
        db.add(ConsoleTitleMetadata(platform_family="xbox", title_key="x", provider_name="X", resolution="guessed", checked_at=NOW))
        with pytest.raises(IntegrityError):
            await db.commit()
```

Also change the schema-contract test name and assertions to `0023`/`down_revision == "0022"`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/data/test_console_title_metadata_model.py tests/data/test_schema_contract.py -v`
Expected: FAIL (import error; head still 0022)

- [ ] **Step 3: Implement the model and migration**

Model as in Interfaces (pattern: `models/game_achievement_pct.py`). Migration docstring states the table is shared-public, holds title names and public game metadata only, and why `checked_at` and `resolved_at` differ. `downgrade` drops the table.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/data/test_console_title_metadata_model.py tests/data/test_schema_contract.py tests/data/test_migrations.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/models/console_title_metadata.py backend/src/hyperion/models/__init__.py backend/migrations/versions/0023_console_title_metadata.py backend/tests/data/test_console_title_metadata_model.py backend/tests/data/test_schema_contract.py
git commit -m "feat(catalog): console_title_metadata shared table (migration 0023)"
```

---

### Task 2: IGDB → catalog tag vocabulary map

**Files:**
- Create: `backend/src/hyperion/catalog/igdb_vocabulary.py`
- Fixture (already present, 451 live keys on 2026-11-08): `backend/tests/catalog/fixtures/catalog_tag_vocabulary.json`
- Test: `backend/tests/catalog/test_igdb_vocabulary.py`

**Interfaces:**
- Produces: `IGDB_TAG_MAP_VERSION: str = "igdb-tags-v1"`; `GENRES: Mapping[str, tuple[str, ...]]`, `THEMES`, `PLAYER_PERSPECTIVES`, `GAME_MODES` (IGDB attribute name → catalog tags, exactly the spec §5.3 tables; an IGDB name mapped to nothing is simply absent); `MAX_KEYWORD_TAGS = 8`; `def keyword_tags(keywords: Sequence[str], vocabulary: Mapping[str, str]) -> tuple[str, ...]` where `vocabulary` maps a folded key (casefold, spaces and hyphens removed) to the catalog spelling; `def fold(value: str) -> str`; `def map_attributes(*, genres: Sequence[str], themes: Sequence[str], player_perspectives: Sequence[str], game_modes: Sequence[str], keywords: Sequence[str], vocabulary: frozenset[str]) -> tuple[str, ...]` returning deduped tags in order genres, themes, perspectives, modes, keywords, dropping any target not in `vocabulary`.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_mapped_target_exists_in_the_catalog_vocabulary(vocabulary):
    targets = {t for table in (GENRES, THEMES, PLAYER_PERSPECTIVES, GAME_MODES) for tags in table.values() for t in tags}
    assert targets <= vocabulary

def test_spec_examples_map_exactly(vocabulary):
    tags = map_attributes(genres=["Shooter", "Role-playing (RPG)"], themes=["Science fiction", "Non-fiction"], player_perspectives=["First person"], game_modes=["Single player", "Co-operative"], keywords=["zombies", "martial-arts", "not a tag"], vocabulary=vocabulary)
    assert tags == ("Shooter", "RPG", "Sci-fi", "First-Person", "Singleplayer", "Co-op", "Zombies", "Martial Arts")

def test_keywords_cap_at_eight_and_unknown_targets_are_dropped(vocabulary):
    assert len(keyword_tags(["zombies"] * 20 + ["ninja", "pirates", "mechs", "vampire", "dinosaurs", "superhero", "cats", "dog", "horses"], folded(vocabulary))) == 8
    assert map_attributes(genres=["Fighting"], themes=[], player_perspectives=[], game_modes=[], keywords=[], vocabulary=frozenset({"RPG"})) == ()
```

`vocabulary` is a fixture loading the JSON into a `frozenset[str]`.

- [ ] **Step 2: Run to verify failure** — `python -m pytest tests/catalog/test_igdb_vocabulary.py -v` → FAIL (module missing)

- [ ] **Step 3: Implement `igdb_vocabulary.py`** with the four tables copied from spec §5.3 verbatim (including "4X (explore, expand, exploit, and exterminate)" and "Hack and slash/Beat 'em up"), `fold`, `keyword_tags`, `map_attributes`.

- [ ] **Step 4: Run to verify pass** — same command → PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/catalog/igdb_vocabulary.py backend/tests/catalog/test_igdb_vocabulary.py backend/tests/catalog/fixtures/catalog_tag_vocabulary.json
git commit -m "feat(catalog): IGDB attribute to catalog tag map (igdb-tags-v1)"
```

---

### Task 3: IGDB game search on the existing client

**Files:**
- Modify: `backend/src/hyperion/catalog/igdb.py`
- Test: `backend/tests/catalog/test_igdb.py` (append)

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class IGDBGameRecord:
      game_id: int
      name: str
      url: str
      alternative_names: tuple[str, ...]
      game_type: int | None          # game_type id, else deprecated category, else None
      platforms: tuple[int, ...]
      first_release_year: int | None
      genres: tuple[str, ...]
      themes: tuple[str, ...]
      player_perspectives: tuple[str, ...]
      game_modes: tuple[str, ...]
      keywords: tuple[str, ...]
      steam_uids: tuple[str, ...]    # external_games with external_game_source == 1 (else category == 1)

  GAME_SEARCH_FIELDS = "name,url,alternative_names.name,game_type,category,platforms,first_release_date,genres.name,themes.name,player_perspectives.name,game_modes.name,keywords.name,external_games.external_game_source,external_games.category,external_games.uid"

  def build_game_search_query(name: str, platform_ids: Sequence[int], *, limit: int) -> str
  async def IGDBClient.search_games(self, name: str, *, platform_ids: Sequence[int], limit: int = 20) -> list[IGDBGameRecord]
  ```
- Internals: generalise `_post_external_games(body)` into `_post(endpoint: str, body: str)` and `_post_with_token(endpoint, body, token)`; the external-games path calls `_post("external_games", body)`. Retry/refresh behaviour unchanged. `search_games` sleeps `self._delay` after each call like `lookup_external_games`.

- [ ] **Step 1: Write the failing tests** (append to `tests/catalog/test_igdb.py`, reuse `_make_handler`)

```python
def test_build_game_search_query_escapes_quotes_and_filters_platforms():
    body = build_game_search_query('Tom Clancy\'s "GRAW"', [12, 49], limit=20)
    assert body.startswith('search "Tom Clancy\'s \\"GRAW\\"";')
    assert "where platforms = (12,49);" in body and "limit 20;" in body and "game_type" in body

@pytest.mark.asyncio
async def test_search_games_parses_records_and_only_own_steam_uids():
    payload = [{"id": 1, "name": "Dark Souls", "url": "https://www.igdb.com/games/dark-souls", "alternative_names": [{"name": "DARK SOULS"}], "game_type": 0, "platforms": [9, 12, 6], "first_release_date": 1316649600, "genres": [{"name": "Role-playing (RPG)"}], "themes": [{"name": "Fantasy"}], "player_perspectives": [{"name": "Third person"}], "game_modes": [{"name": "Single player"}], "keywords": [{"name": "dark fantasy"}], "external_games": [{"external_game_source": 1, "uid": "211420"}, {"external_game_source": 36, "uid": "UP0700-NPUB30910_00"}]},
               {"id": 2, "name": "Dark Souls: Remastered", "url": "u", "category": 9, "platforms": [48], "external_games": [{"category": 1, "uid": "570940"}]}]
    client = IGDBClient(FAKE_ID, FAKE_SECRET, request_delay_s=0, _transport=httpx.MockTransport(_make_handler(igdb_handler=lambda r: httpx.Response(200, json=payload))))
    records = await client.search_games("Dark Souls", platform_ids=[12])
    assert records[0].steam_uids == ("211420",) and records[0].game_type == 0 and records[0].first_release_year == 2011
    assert records[0].alternative_names == ("DARK SOULS",) and records[0].keywords == ("dark fantasy",)
    assert records[1].steam_uids == ("570940",) and records[1].game_type == 9  # deprecated category read as fallback
```

Also one test that the request URL path is `/v4/games` and that a 401 still refreshes the token once (mirror the existing external-games 401 test).

- [ ] **Step 2: Run to verify failure** — `python -m pytest tests/catalog/test_igdb.py -v` → FAIL

- [ ] **Step 3: Implement** `IGDBGameRecord`, `build_game_search_query`, `_post` generalisation, `search_games`. `first_release_year` = UTC year of the Unix timestamp when present. Non-dict rows and rows without an int `id` or str `name` are skipped.

- [ ] **Step 4: Run to verify pass** — `python -m pytest tests/catalog/test_igdb.py -v` → PASS (all existing tests too)

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/catalog/igdb.py backend/tests/catalog/test_igdb.py
git commit -m "feat(catalog): IGDB game search with genres, themes, modes and Steam uids"
```

---

### Task 4: Pure resolver and the reviewed alias file

**Files:**
- Create: `backend/src/hyperion/catalog/console_titles.py`
- Create: `backend/src/hyperion/profile/console_aliases.py`
- Test: `backend/tests/catalog/test_console_titles.py`

**Interfaces:**
- Consumes: `IGDBGameRecord` (Task 3); `title_key` (`profile/connected.py`), `xbox_title_key` (`profile/xbox_history.py`).
- Produces (`console_titles.py`):
  ```python
  ACCEPTED_GAME_TYPES = frozenset({0, 8, 9, 10, 11})
  XBOX_FAMILY_PLATFORMS = (6, 11, 12, 49, 169)
  PLAYSTATION_FAMILY_PLATFORMS = (7, 8, 9, 38, 46, 48, 167)
  XBOX_PLATFORM_IDS = {"Xbox360": 12, "XboxOne": 49, "Durango": 49, "Scarlett": 169, "WindowsOneCore": 6}
  PSN_PLATFORM_IDS = {"ps4_game": 48, "ps5_native_game": 167, "PS3": 9, "PSVITA": 46, "PSP": 38, "PS4": 48, "PS5": 167}
  def key_for(platform_family: str) -> Callable[[str], str]   # "xbox" → xbox_title_key, "playstation" → title_key
  def platform_ids_for(platform_family: str, values: Iterable[str]) -> tuple[int, ...]   # union of mapped values; the family set when any value is unmapped or none map
  @dataclass(frozen=True)
  class Resolution:
      resolution: str                 # matched | aliased | ambiguous | no_match
      match_basis: str | None         # igdb_name | igdb_alternative_name | reviewed_alias
      record: IGDBGameRecord | None
      candidate_ids: tuple[int, ...]  # all IGDB ids that passed both rules (for ambiguous)
  def choose_record(provider_key: str, candidates: Sequence[IGDBGameRecord], key_fn: Callable[[str], str]) -> Resolution
  ```
  `choose_record` returns `matched` with basis `igdb_name` when the name key equals, `igdb_alternative_name` when only an alternative name does; `ambiguous` when two or more distinct `game_id`s qualify; `no_match` otherwise. The caller turns a hit obtained through an alias into `aliased`/`reviewed_alias` (Task 8).
- Produces (`console_aliases.py`): `CONSOLE_ALIASES: Mapping[tuple[str, str], str]` keyed `(platform_family, provider name as the dashboard spells it)` → full title; `def alias_for(platform_family: str, provider_name: str) -> str | None`; `CONSOLE_ALIASES_VERSION: str` = first 12 hex chars of the SHA-256 of the sorted `"family\tname\ttitle"` lines. Initial entries (every one a real title; the command verifies each against IGDB): TC's GRAW → Tom Clancy's Ghost Recon Advanced Warfighter; COD: Black Ops II → Call of Duty: Black Ops II; Call of Duty: WaW → Call of Duty: World at War; Modern Warfare® 2 → Call of Duty: Modern Warfare 2; DB: Raging Blast 2 → Dragon Ball: Raging Blast 2; DBZ Budokai HD → Dragon Ball Z: Budokai HD Collection; U. MARVEL VS. CAPCOM 3 → Ultimate Marvel vs. Capcom 3; MARVEL VS. CAPCOM 3 → Marvel vs. Capcom 3: Fate of Two Worlds; SUPER STREETFIGHTER IV → Super Street Fighter IV; SuperStreetFighter2THD → Super Street Fighter II Turbo HD Remix; SF3: Online Edition → Street Fighter III: 3rd Strike Online Edition; KOF XIII → The King of Fighters XIII; TEKKEN TAG 2 → Tekken Tag Tournament 2; BLAZBLUE CS EXTEND → BlazBlue: Continuum Shift Extend; GUILTY GEAR XX AC PLUS → Guilty Gear XX Accent Core Plus; Resident Evil: ORC → Resident Evil: Operation Raccoon City; DEADRISING2:CASE WEST → Dead Rising 2: Case West; DMC HD Collection → Devil May Cry HD Collection; Transformers: WFC → Transformers: War for Cybertron; TRANSFORMERS: FoC → Transformers: Fall of Cybertron; Transformers 2 → Transformers: Revenge of the Fallen; XMen Origins Wolverine → X-Men Origins: Wolverine; PGR 4 → Project Gotham Racing 4; PES 2009 → Pro Evolution Soccer 2009; GTA IV → Grand Theft Auto IV; The Force Unleashed → Star Wars: The Force Unleashed; Halo: CE Anniversary → Halo: Combat Evolved Anniversary; PAC-MAN CE DX → Pac-Man Championship Edition DX; Sonic 4 Episode I → Sonic the Hedgehog 4: Episode I; Star Trek Legacy → Star Trek: Legacy; Yu-Gi-Oh! 5D's → Yu-Gi-Oh! 5D's Decade Duels; NBA STREET Homecourt → NBA Street Homecourt; Gears of War: Ultimate Edition for Windows 10 → Gears of War: Ultimate Edition. The module docstring carries the same "no fuzzy, sequel or remake matching; an alias is verified by IGDB, never trusted" note as `_ALIASES`.

- [ ] **Step 1: Write the failing tests**

```python
def rec(game_id, name, *, alt=(), game_type=0, platforms=(12,), steam=()):
    return IGDBGameRecord(game_id, name, f"https://www.igdb.com/games/{game_id}", tuple(alt), game_type, tuple(platforms), 2007, (), (), (), (), (), tuple(steam))

def test_exact_name_key_matches_and_dlc_is_ignored():
    r = choose_record(xbox_title_key("Halo 3"), [rec(1, "Halo 3"), rec(2, "Halo 3: Mythic Map Pack", game_type=1)], xbox_title_key)
    assert (r.resolution, r.match_basis, r.record.game_id) == ("matched", "igdb_name", 1)

def test_alternative_name_matches_with_its_own_basis():
    r = choose_record(xbox_title_key("GRAW"), [rec(3, "Tom Clancy's Ghost Recon Advanced Warfighter", alt=["GRAW"])], xbox_title_key)
    assert (r.resolution, r.match_basis) == ("matched", "igdb_alternative_name")

def test_two_qualifying_games_are_ambiguous_and_nothing_breaks_the_tie():
    r = choose_record(title_key("Prey"), [rec(4, "Prey", platforms=(12,), steam=["3970"]), rec(5, "Prey", game_type=0, platforms=(49,))], title_key)
    assert r.resolution == "ambiguous" and r.record is None and r.candidate_ids == (4, 5)

def test_similar_but_unequal_names_never_match():
    assert choose_record(xbox_title_key("Mass Effect 2"), [rec(6, "Mass Effect 2: Lair of the Shadow Broker", game_type=1), rec(7, "Mass Effect")], xbox_title_key).resolution == "no_match"

def test_platform_ids_union_and_family_fallback():
    assert platform_ids_for("xbox", ["Xbox360", "Durango"]) == (12, 49)
    assert platform_ids_for("xbox", ["Xbox360", "Win32"]) == XBOX_FAMILY_PLATFORMS
    assert platform_ids_for("playstation", []) == PLAYSTATION_FAMILY_PLATFORMS

def test_alias_file_entries_are_real_titles_and_versioned():
    assert alias_for("xbox", "TC's GRAW") == "Tom Clancy's Ghost Recon Advanced Warfighter"
    assert alias_for("xbox", "Halo 3") is None
    assert len(CONSOLE_ALIASES_VERSION) == 12
```

- [ ] **Step 2: Run to verify failure** — `python -m pytest tests/catalog/test_console_titles.py -v` → FAIL

- [ ] **Step 3: Implement** both modules as specified.

- [ ] **Step 4: Run to verify pass** → PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/catalog/console_titles.py backend/src/hyperion/profile/console_aliases.py backend/tests/catalog/test_console_titles.py
git commit -m "feat(catalog): exact-key IGDB resolution and reviewed console title aliases"
```

---

### Task 5: Xbox projection uses console records

**Files:**
- Create: `backend/src/hyperion/profile/console_metadata.py`
- Modify: `backend/src/hyperion/profile/xbox_history.py` (`XboxProjection`, `project_xbox`, `merge_history`)
- Modify: `backend/src/hyperion/profile/connected.py` (`ConnectedHistory` counters)
- Test: `backend/tests/profile/test_xbox_history.py` (append), `backend/tests/profile/test_console_metadata.py`

**Interfaces:**
- Consumes: `ConsoleTitleMetadata` (Task 1), `extract_facets(tags: dict[str,int] | None, name: str) -> list[str]` (`decision/facets.py`).
- Produces (`console_metadata.py`):
  ```python
  @dataclass(frozen=True)
  class ConsoleTitleRecord:
      platform_family: str
      title_key: str
      resolution: str
      igdb_name: str | None = None
      igdb_url: str | None = None
      igdb_game_id: int | None = None
      steam_app_ids: tuple[int, ...] = ()
      tags: tuple[str, ...] = ()
      @property
      def identified(self) -> bool            # resolution in {"matched", "aliased"}
      @property
      def name(self) -> str                   # igdb_name (duck-types PlaystationMetadata.name)
      @property
      def source_urls(self) -> tuple[str, ...] # (igdb_url,) or ()
  ConsoleMetadataMap = Mapping[tuple[str, str], ConsoleTitleRecord]
  def record_from_row(row: ConsoleTitleMetadata) -> ConsoleTitleRecord
  def identified_record(metadata: ConsoleMetadataMap | None, platform_family: str, title_key: str) -> ConsoleTitleRecord | None
  def steam_join(record: ConsoleTitleRecord, catalog_app_ids: Collection[int]) -> int | None   # the single positive id in both, else None
  async def load_console_metadata(session: AsyncSession) -> dict[tuple[str, str], ConsoleTitleRecord]
  ```
- Produces (`xbox_history.py`): `project_xbox(titles, stats, catalog, *, unlocks=(), console_metadata: ConsoleMetadataMap | None = None)`; `XboxProjection` gains `matched_by_igdb: int = 0`, `tagged_native: int = 0` (`matched_records` keeps counting name joins only). `JOIN_BASIS_IGDB = "igdb_steam_release"`.
- Produces (`connected.py`): `ConnectedHistory` gains `xbox_matched_by_name: int = 0`, `xbox_matched_by_igdb: int = 0`, `xbox_tagged_native: int = 0`, `xbox_untagged_native: int = 0`; `merge_history` fills them from the projection (`untagged = len(native_games) - tagged_native`).

- [ ] **Step 1: Write the failing tests** (append to `test_xbox_history.py`; CATALOG gains `(211420, "DARK SOULS: Prepare To Die Edition")`, `(271590, "Grand Theft Auto V")`, `(3240220, "Grand Theft Auto V")` — two catalog rows sharing the exact name, as the live Legacy/Enhanced pair does by key)

```python
def record(key, *, resolution="matched", name=None, steam=(), tags=("RPG", "Fantasy")):
    return ConsoleTitleRecord("xbox", xbox_title_key(key), resolution, igdb_name=name or key, igdb_url="https://www.igdb.com/games/x", igdb_game_id=1, steam_app_ids=tuple(steam), tags=tags)

def test_record_with_one_catalog_steam_release_joins_that_row():
    projected = project_xbox([title("1", "DARK SOULS")], [stat("1", 90)], CATALOG, console_metadata={("xbox", xbox_title_key("DARK SOULS")): record("DARK SOULS", steam=(211420, 570940))})
    assert [g.app_id for g in projected.games] == [211420] and projected.matched_by_igdb == 1 and projected.native_games == ()

def test_record_without_a_catalog_release_becomes_a_tagged_native_with_the_igdb_name():
    projected = project_xbox([title("2", "Halo 3")], [], CATALOG, console_metadata={("xbox", xbox_title_key("Halo 3")): record("Halo 3", name="Halo 3", tags=("Shooter", "Sci-fi", "First-Person"))})
    native = projected.native_games[0]
    assert native.name == "Halo 3" and native.tags == ("Shooter", "Sci-fi", "First-Person")
    assert native.source_id == "xbox:" + xbox_title_key("Halo 3") and native.metadata_source_urls == ("https://www.igdb.com/games/x",)
    assert projected.tagged_native == 1

def test_several_catalog_releases_never_join_and_name_hits_stay_uncertain():
    projected = project_xbox([title("3", "Grand Theft Auto V")], [], CATALOG, console_metadata={("xbox", xbox_title_key("Grand Theft Auto V")): record("Grand Theft Auto V", steam=(271590, 3240220))})
    assert projected.games == () and projected.uncertain_app_ids == frozenset({271590, 3240220}) and projected.native_games[0].tags == ("RPG", "Fantasy")

def test_single_catalog_release_among_name_hits_joins_it_and_clears_the_other():
    projected = project_xbox([title("4", "Duplicate Name")], [], CATALOG, console_metadata={("xbox", xbox_title_key("Duplicate Name")): record("Duplicate Name", steam=(10,))})
    assert [g.app_id for g in projected.games] == [10] and projected.uncertain_app_ids == frozenset()

def test_negative_catalog_ids_and_unidentified_records_change_nothing():
    projected = project_xbox([title("5", "Gears 5"), title("6", "Hexic HD")], [], CATALOG, console_metadata={("xbox", xbox_title_key("Gears 5")): record("Gears 5", steam=(-5,)), ("xbox", xbox_title_key("Hexic HD")): record("Hexic HD", resolution="no_match", tags=())})
    assert projected.games == () and [n.tags for n in projected.native_games] == [(), ()]

def test_merge_history_carries_the_console_counts():
    merged = merge_history(ConnectedHistory(), project_xbox([title("2", "Halo 3"), title("6", "Hexic HD")], [], CATALOG, console_metadata={("xbox", xbox_title_key("Halo 3")): record("Halo 3")}))
    assert (merged.xbox_matched_by_name, merged.xbox_matched_by_igdb, merged.xbox_tagged_native, merged.xbox_untagged_native) == (0, 0, 1, 1)
```

`test_console_metadata.py`: `record_from_row` maps every column (ints from JSONB lists), `identified_record` returns None for `ambiguous`/`no_match`/missing, `steam_join` returns None for zero or several and for negative ids; `load_console_metadata` against `db_factory` returns a dict keyed by the PK after inserting two rows.

- [ ] **Step 2: Run to verify failure** — `python -m pytest tests/profile/test_xbox_history.py tests/profile/test_console_metadata.py -v` → FAIL

- [ ] **Step 3: Implement** per spec §5.4 rules 1–4. Order inside the loop: compute `hits`; if `len(hits) == 1` join (existing); else `app = steam_join(record, positive ids in index)` when `identified_record(...)`; if `app` join with basis counter `matched_by_igdb` (do not add `hits` to `uncertain`); else if `len(hits) > 1` add to uncertain; then native: identified → IGDB name, tags, `extract_facets(dict.fromkeys(tags, 1), igdb_name)`, URL, `tagged_native += 1`; else today's native.

- [ ] **Step 4: Run to verify pass** — same plus `tests/profile -q` → PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/console_metadata.py backend/src/hyperion/profile/xbox_history.py backend/src/hyperion/profile/connected.py backend/tests/profile/test_xbox_history.py backend/tests/profile/test_console_metadata.py
git commit -m "feat(profile): Xbox titles join Steam releases or carry IGDB-cited tags"
```

---

### Task 6: PSN fallback and the loader in `load_connected_projection`

**Files:**
- Modify: `backend/src/hyperion/profile/connected.py` (`project_history`, `project_connected`, `load_connected_projection`)
- Test: `backend/tests/profile/test_connected.py` (append), `backend/tests/profile/test_builder_sql.py` or a new `tests/profile/test_connected_loader.py` for the DB path

**Interfaces:**
- Consumes: `identified_record`, `load_console_metadata`, `ConsoleMetadataMap` (Task 5).
- Produces: `project_history(rows, catalog, *, playstation_ids=None, decisions=None, console_metadata: ConsoleMetadataMap | None = None)`; `project_connected(rows, catalog, *, console_metadata: ConsoleMetadataMap | None = None)`; `load_connected_projection` calls `load_console_metadata(session)` once (after the catalog names query) and passes the map to both `project_connected` and `project_xbox`.

- [ ] **Step 1: Write the failing tests**

```python
def test_psn_native_without_reviewed_metadata_takes_the_console_record():
    from hyperion.profile.connected import project_history
    rec = ConsoleTitleRecord("playstation", title_key("Dragon Age: Inquisition"), "matched", igdb_name="Dragon Age: Inquisition", igdb_url="https://www.igdb.com/games/dragon-age-inquisition", igdb_game_id=2, tags=("RPG", "Fantasy"))
    history = project_history([row("a", "Dragon Age: Inquisition", category="ps4_game")], [(1, "Other")], console_metadata={(rec.platform_family, rec.title_key): rec})
    native = history.native_games[0]
    assert native.tags == ("RPG", "Fantasy") and native.metadata_source_urls == (rec.igdb_url,) and native.name == "Dragon Age: Inquisition"
    assert history.games == ()   # no new PSN join

def test_reviewed_metadata_outranks_the_console_record():
    rec = ConsoleTitleRecord("playstation", title_key("Bloodborne"), "matched", igdb_name="Bloodborne", igdb_url="u", igdb_game_id=3, tags=("Action",))
    history = project_history([row("b", "Bloodborne", category="ps4_game")], [], console_metadata={(rec.platform_family, rec.title_key): rec})
    assert history.native_games[0].tags == ("Action RPG", "RPG", "Souls-like", "Horror")

@pytest.mark.asyncio
async def test_loader_passes_console_records_to_both_projections(db_factory):
    # seed a user, one xbox title row "Halo 3" and one psn game row "Dragon Age: Inquisition" for the account, two console_title_metadata rows, no catalog rows
    projection = await load_connected_projection(db, steam_id, generation)
    assert {n.name: n.tags for n in projection.history.native_games} == {"Halo 3": ("Shooter",), "Dragon Age: Inquisition": ("RPG",)}
```

(Seed helpers for Xbox/PSN connections exist in `tests/xbox/test_models.py` and `tests/psn/`; reuse their row construction.)

- [ ] **Step 2: Run to verify failure** → FAIL (unexpected keyword)

- [ ] **Step 3: Implement.** In `project_history`, both lookups (`metadata = lookup_playstation_metadata(name) or entry` and the `native_games` loop) gain `or identified_record(console_metadata, "playstation", title_key(name))`; keep the `:ps4-original`/`:trophy:` suffix rules untouched. `project_connected` threads the map through both `project_history` calls. `load_connected_projection` loads the map once.

- [ ] **Step 4: Run to verify pass** — `python -m pytest tests/profile tests/psn -q` → PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/connected.py backend/tests/profile/test_connected.py backend/tests/profile/test_connected_loader.py
git commit -m "feat(profile): PlayStation natives fall back to console records; projection loads them once"
```

---

### Task 7: Builder version and Xbox evidence refs

**Files:**
- Modify: `backend/src/hyperion/profile/builder.py:67` (`BUILDER_VERSION`), `:630-650` (`xbox_catalog_matches` limitation text and two new observations)
- Test: `backend/tests/profile/test_evidence.py` or `test_builder_sql.py` (whichever already asserts `xbox_catalog_matches`; grep first)

**Interfaces:**
- Produces: `BUILDER_VERSION = "evidence-v1.5.4-console-title-metadata"`. The `xbox_catalog_matches` limitation line becomes `"Titles join on an exact name match to one catalog game, or on the Steam release named by a cited IGDB record."`. Two new refs, emitted in the same `if` block, both `source="xbox_history"`, `unit="games"`, `sample_size=len(connected.xbox_app_ids) + xbox_native`: `observation("xbox_igdb_catalog_matches", "Xbox games joined through a cited IGDB Steam release", connected.xbox_matched_by_igdb, ...)` and `observation("xbox_tagged_native_titles", "Xbox titles carrying IGDB-cited tags without a catalog row", connected.xbox_tagged_native, ..., limitations=("Tags are IGDB genres, themes, perspectives and modes mapped to the catalog vocabulary; Xbox reports no minutes for Xbox 360 titles, which count at the minimum weight.",))`.

- [ ] **Step 1: Write the failing test**: build a profile with a `ConnectedHistory` whose counters are `(1, 2, 3, 0)` (use the existing builder test harness that feeds `build_profile_from_data` or the SQL builder test) and assert the two new identifiers appear with values 2 and 3, the limitation text contains "cited IGDB record", and `profile.builder_version == "evidence-v1.5.4-console-title-metadata"`.

- [ ] **Step 2: Run to verify failure** → FAIL

- [ ] **Step 3: Implement** the three edits.

- [ ] **Step 4: Run** `python -m pytest tests/profile -q` → PASS (snapshot/version tests updated where they pin the old version string)

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/builder.py backend/tests/profile
git commit -m "feat(profile): builder evidence-v1.5.4 cites IGDB joins and tagged natives"
```

---

### Task 8: The `console-metadata` operator command

**Files:**
- Create: `backend/src/hyperion/catalog/console_metadata.py`
- Modify: `backend/src/hyperion/catalog/__main__.py` (subparser + `_run_console_metadata`)
- Test: `backend/tests/catalog/test_console_metadata_command.py`

**Interfaces:**
- Consumes: Tasks 1–4; `bump_catalog_version(session)` (`data_versions.py`); `GAME_CATEGORIES`, `title_key`, `lookup_playstation_metadata`, `lookup_playstation_catalog`; `xbox_title_key`, `GAME_TITLE_TYPES`.
- Produces:
  ```python
  class GameSearcher(Protocol):
      async def search_games(self, name: str, *, platform_ids: Sequence[int], limit: int = 20) -> list[IGDBGameRecord]: ...

  @dataclass(frozen=True)
  class NativeTitle:
      platform_family: str
      title_key: str
      provider_name: str
      platform_values: tuple[str, ...]      # raw provider platform strings/categories, deduped

  async def collect_native_titles(session: AsyncSession, *, platform_family: str | None = None) -> list[NativeTitle]
  def is_due(row: ConsoleTitleMetadata | None, *, now: datetime, alias_version: str, refresh: bool) -> bool
  async def load_tag_vocabulary(session: AsyncSession) -> frozenset[str]

  @dataclass(frozen=True)
  class ConsoleMetadataResult:
      considered: int; asked: int; matched: int; aliased: int; ambiguous: int; no_match: int; changed: int; version_bumped: bool; dry_run: bool; elapsed_s: float
      lines: tuple[str, ...]              # one report line per title asked

  async def refresh_console_metadata(sessionmaker, searcher: GameSearcher, *, dry_run: bool, refresh: bool, platform_family: str | None, limit: int | None, now: datetime | None = None) -> ConsoleMetadataResult
  ```
- Collection rules: Xbox rows `kind == "title"`, `title_type` casefolded in `GAME_TITLE_TYPES`, name from `data["name"]`, platform value `data["platform"]`; PSN rows `kind == "game"` with `category` in `GAME_CATEGORIES` (name `data["name"]`, value the category) and `kind == "title"` rows (name `data["trophyTitleName"]`, values split from `trophyTitlePlatform`). Skip a key when the current catalog index (positive app ids, `title_key(name)`) has exactly one hit for it, or (PSN) when `lookup_playstation_metadata(name) or lookup_playstation_catalog(name)` is not None. Group by `(platform_family, key)`; `provider_name` is the first name seen in a stable sort; `platform_values` the union.
- Due: no row → due; `refresh` → due; `identified` → not due; otherwise `checked_at` older than 30 days or `alias_version != CONSOLE_ALIASES_VERSION` → due.
- Per asked title: `candidates = await searcher.search_games(provider_name, platform_ids=platform_ids_for(...))`; `choose_record(key, candidates, key_fn)`; if `no_match` and `alias_for(...)`: search the alias title, `choose_record(key_fn(alias_title), ...)`; a hit is recorded `aliased`/`reviewed_alias`. Write/upsert the row: `resolved_at = now` only when `resolution` or `igdb_game_id` changed, `checked_at = now` always, `tags = map_attributes(...)`, `steam_app_ids` = ints parsed from `steam_uids`, `mapping_version = IGDB_TAG_MAP_VERSION`, `alias_version = CONSOLE_ALIASES_VERSION`, `raw_attributes = {"genres": [...], "themes": [...], "player_perspectives": [...], "game_modes": [...], "keywords": [...], "candidate_ids": [...]}`. Count `changed` when any stored field differs from before. After the loop, if `changed and not dry_run`: `await bump_catalog_version(session)` then commit; `dry_run` rolls back. Stop after 20 consecutive searcher exceptions (log, mark result aborted via `lines`).
- Report line: `f"{family}\t{provider_name}\t{resolution}\t{basis or '-'}\t{igdb_name or '-'}\t{igdb_url or '-'}\t{', '.join(tags)}"`.
- CLI: `console-metadata` subparser with `--dry-run`, `--refresh`, `--platform {xbox,playstation}`, `--limit N`; `_run_console_metadata(args)` mirrors `_run_canonical_ids` (same credential check and exit code 2), prints every line, then the JSON summary of the result (as `grow` does).

- [ ] **Step 1: Write the failing tests** (`db_factory`; a `FakeSearcher` with a dict `name → list[IGDBGameRecord]` and a call log)

```python
async def test_collects_only_titles_that_stay_native_with_union_platforms(db_factory): ...
    # seed: catalog (211420 "DARK SOULS: Prepare To Die Edition"), (1245620 "ELDEN RING"); xbox titles "ELDEN RING"(Xbox360), "Halo 3"(Xbox360), "Halo 3"(Durango, other identity), "Bloodborne" psn ps4_game, "Dragon Age: Inquisition" psn ps4_game
    # expect NativeTitle for ("xbox", halo3) with platform_values ("Durango","Xbox360") and ("playstation", dragonage...); ELDEN RING (exact join) and Bloodborne (reviewed) absent

async def test_run_writes_rows_bumps_version_once_and_reports(db_factory): ...
    # Halo 3 → matched (no steam); DARK SOULS → matched with steam uid 211420; "TC's GRAW" → no_match on the dashboard name, alias title hit → aliased/reviewed_alias; "Halo Waypoint" → candidates only game_type 1 → no_match; "Prey" → two qualifying → ambiguous
    # assert row fields, result counts (matched=2, aliased=1, ambiguous=1, no_match=1, changed=5, version_bumped=True), catalog version generation incremented by exactly 1, five report lines in the tab format

async def test_dry_run_writes_nothing_and_bumps_nothing(db_factory): ...

async def test_second_run_asks_only_due_rows_and_refresh_reasks_identified(db_factory): ...
    # after the first run: second run asks 0; after setting checked_at 31 days back on the no_match row it asks 1; --refresh asks all; an alias that now fails turns aliased → no_match with a new resolved_at

async def test_alias_version_change_makes_unresolved_rows_due(db_factory): ...  # monkeypatch CONSOLE_ALIASES_VERSION
```

- [ ] **Step 2: Run to verify failure** → FAIL

- [ ] **Step 3: Implement** `catalog/console_metadata.py` and the CLI wiring.

- [ ] **Step 4: Run** `python -m pytest tests/catalog -q` and the full suite → PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/catalog/console_metadata.py backend/src/hyperion/catalog/__main__.py backend/tests/catalog/test_console_metadata_command.py
git commit -m "feat(catalog): console-metadata command resolves native console titles through IGDB"
```

---

### Task 9: Runbook, handoff and gate notes

**Files:**
- Create: `docs/runbooks/console-title-metadata.md`
- Modify: `CLAUDE.md` (new handoff section after "Quick check (2026-11-05 handoff)")
- Modify: `docs/SECURITY.md` (§7 gate list: IGDB commercial terms before public exposure)
- Create: `docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md` (template with the headings the operator fills: command report, before/after `preview_runs.py` per mode and scope, reading, wrong identities found)

- [ ] **Step 1: Write the runbook**: what the table is, the command and its flags, the acceptance rules in one paragraph, how to add an alias (edit `profile/console_aliases.py`, rerun, the version change re-asks unresolved rows), what a `no_match` means for the profile (unchanged), the IGDB credential requirement (`IGDB_CLIENT_ID`/`IGDB_CLIENT_SECRET` in the protected runtime env file), the deploy order (backup, migration 0023, rebuild, run the command once, check `native_tagless` with the probe in the spec §1), and the rollback (restore the pre-migration backup; the table is additive).
- [ ] **Step 2: CLAUDE.md paragraph** (≤ 15 lines) in the house style: files, versions, rules, the honest limit on Xbox 360 minutes, the rerun command.
- [ ] **Step 3: SECURITY.md** one line under the public-readiness gates.
- [ ] **Step 4: Run** `python -m ruff format --check` (docs untouched by it) and `git diff --stat`.
- [ ] **Step 5: Commit**

```bash
git add docs/runbooks/console-title-metadata.md CLAUDE.md docs/SECURITY.md docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md
git commit -m "docs: console title metadata runbook, handoff and public-release gate note"
```

---

## After the branch: operator steps (not implementation tasks)

Run by a dedicated build session, never by the coordinator:

1. Code review on Opus of the whole branch against the spec; merge into `codex/playstation-ingestion`.
2. Credentials: Dennie's Twitch application → `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` added to the protected runtime env file mounted at `/opt/hyperion/backend/.env`.
3. Deploy: backup, `private-migrate` to 0023, rebuild both images, `private-up`, `private-smoke`.
4. `python -m hyperion.catalog console-metadata --dry-run` inside the api container; read every line; fix any wrong identity in the alias file before the real run.
5. Real run (bumps the catalog version once), then the spec §1 probe: `native_tagless` on the owner's projection.
6. Fill `docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md` with the report and `preview_runs.py` before/after per mode and scope (rollback-only, throwaway container recipe in CLAUDE.md "Analysis loop").
