# PlayStation catalog expansion (design, 2026-11-09)

Status: draft for Dennie's approval. Author: coordinator session (design tier).
Base: `codex/playstation-ingestion` at `df17106` (PR #29, console title metadata, merged).

## 1. Where this starts

The PlayStation scope (`context.platform == "playstation"`) keeps only catalog rows whose
`platforms` contain `PS4` or `PS5` (`recommender/retrieval.py`, `platform_matches`). On the
live stack on 2026-11-09 that is **78 of 19,274 rows**: exactly the hand-reviewed
`catalog/playstation_registry.py` entries published by `catalog/playstation.py`. Nothing
else ever sets a PlayStation platform. Steam rows carry no platform list at all, so the
thousands of Steam games that also shipped on PS4/PS5 are invisible to the PlayStation
scope, and no PlayStation game without a Steam release exists unless someone curates it.

PR #29 gave the stack an IGDB client, the `igdb-tags-v1` vocabulary map (IGDB genres,
themes, perspectives, modes, keywords to Steam tag keys) and `console_title_metadata`,
which resolves each PSN/Xbox history title to one IGDB game by exact key.

## 2. Intent

Dennie plays heavily on PlayStation and the PlayStation scope recommends from 78 games.
He wants that pool large and honest, urgently. "Honest" here means the project's usual
rules: every platform label and tag comes from a cited source, nothing is guessed, and a
game he already played on any connected platform is never offered as a discovery.

## 3. Goals, non-goals, anti-goals

Goals
- G1. Steam catalog rows that IGDB records as released on PS4 or PS5 carry those labels,
  so the PlayStation scope sees them. Expected: thousands of rows (measured by dry run).
- G2. PlayStation games with no Steam release enter the catalog as native rows with
  IGDB-cited tags, artwork and, where IGDB has one, a PlayStation Store link.
- G3. PSN history titles that resolve to a native row, or to a flagged Steam row by
  IGDB's Steam link, join it, so membership, exclusion of played games, completions and
  Quick check work as they do for name joins. Xbox titles that resolve to a native PS row
  keep it out of discovery without making it library.

Non-goals
- No change to ranking, policy, reasons or the UI; the only retrieval change is the
  withdrawn-row predicate in 5.1.
- No PS3/Vita/PSP labels (`hyperion_releases` allows only PC/PS4/PS5; backwards
  compatibility is not a native release).
- No prices, availability, PS Plus membership, regional stock or exclusivity claims.
- The hand-reviewed registry stays as it is and keeps precedence everywhere.
- No GOG/Epic/Microsoft Store PC labels for non-Steam games.

Anti-goals (failure even if it works)
- A PlayStation pick he already played on PS or Xbox.
- Two rows for one game in the PlayStation scope (a Steam row flagged PS and a native row,
  or two Steam editions both flagged).
- A platform label or tag with no stored IGDB citation.
- Any tie broken by "lowest IGDB id" or similar guess.
- Dropping lineage or deleting rows to tidy up.

## 4. Constraints

- IGDB facts (verified against api-docs.igdb.com on 2026-11-08): 4 requests/s, 8 open;
  `/external_games` filters by `external_game_source` (Steam = 1, PlayStation Store US = 36)
  and `uid`; `/games` filters `platforms = (48,167)` (any-of: PS4 48, PS5 167) and
  `game_type` (accepted set from PR #29 plus 4 standalone expansion, see amendment 20:
  0 main, 4 standalone expansion, 8 remake, 9 remaster, 10 expanded, 11 port). Licence: Twitch Developer Services Agreement; fine for the private stack,
  a public-release blocker already recorded in `docs/SECURITY.md`.
- Same credentials as PR #29: `IGDB_CLIENT_ID`/`IGDB_CLIENT_SECRET` in the protected runtime
  env file, added by Dennie. No other human dependency.
- No runtime DDL; migrations explicit (next is 0024). Catalog writes go through the
  existing publish helpers, one catalog-version bump per run that changed rows.
- Native keys come from `catalog.playstation.native_catalog_key` (negative, hashed from
  `playstation:<slug>`); existing identities are never moved.
- Model roles: design and builder check on the design tier (this document, an Opus
  builder check); implementation on Sonnet once approved; review by the coordinator with
  `/code-review high`; deploy by a Sonnet operator session after the current deploy/grow
  session finishes.

## 5. Design

### 5.1 Provenance table (migration 0024)

Shared public table `catalog_igdb_platforms`, one row per catalog row this command has
checked. Part B games that are skipped have no catalog row and are only reported by the
run, never stored:

| column | meaning |
|---|---|
| `app_id` PK, FK `catalog_games.app_id` | the catalog row (positive Steam or negative native) |
| `origin` | `steam_flag` (G1) or `igdb_native` (G2) |
| `resolution` | `flagged`, `not_on_playstation`, `no_match`, `ambiguous`, `shared_release`, `registry_owned`, `native_owned`, `published`, `withdrawn` |
| `igdb_game_id`, `igdb_url`, `igdb_game_type`, `igdb_platforms int[]` | the cited record (for an edition, the record the Steam uid points at) |
| `igdb_parent_game_id` | the `version_parent` whose platforms were used, or NULL |
| `withdrawn_reason` | for `withdrawn` native rows: `now_on_steam`, `registry_owned`, `ambiguous`, `no_longer_on_playstation` |
| `added_platforms text[]` | labels this command added (only these may later be removed by it) |
| `playstation_store_url` | chosen PS Store URL or NULL |
| `tag_map_version` | `igdb-tags-v1` for native rows |
| `checked_at` | last check; re-ask after 30 days, `--refresh` forces |

CHECK constraints on `origin` and `resolution`, like `console_title_metadata`. The same
migration widens `ck_catalog_metadata_status` (migration 0010: `minimal`, `ready`) to
admit `withdrawn`. Retrieval gains one predicate, `metadata_status <> 'withdrawn'`, in
every scope, and the metadata-enrichment worker never selects a withdrawn row (it asks
only for `minimal` rows today; a test pins that).

### 5.2 Command

`python -m hyperion.catalog playstation-catalog [--dry-run] [--refresh] [--part flags|native|all] [--min-ratings N] [--limit N]`

Default `--part all` runs native (with its withdrawals) then flags, in one transaction
with one catalog-version bump when anything changed, so a native row withdrawn as
`now_on_steam` lets its Steam row be flagged in the same run. Rows recorded
`native_owned` are due on every run. `--dry-run` prints per-resolution counts and
the first 25 names per resolution, writes nothing. The operator dry-runs at
`--min-ratings` 5, 10 and 20 and reports the counts before the real run.

### 5.3 Part A: flag Steam rows (G1)

1. Candidates: catalog rows with `app_id > 0`, no `playstation_catalog_id`, and a name
   key (`profile.connected.title_key`) that matches no registry entry name, alias or
   `steam_names` (`registry_owned` otherwise; untouched). Due rows only (30 days).
2. Look up their Steam app IDs on `/external_games` (`external_game_source = 1`, batches
   of 250 uids, the existing client's size, so IGDB's 500-row cap never truncates a batch)
   with the fields `uid, game.id, game.name, game.url, game.game_type, game.platforms,
   game.version_parent`.
3. Per app ID: the distinct IGDB games claiming that uid with an accepted `game_type`.
   None: `no_match`. Two or more: `ambiguous`. Never pick one.
4. Edition records: when the claimed game has a `version_parent` (GOTY, Director's Cut,
   Complete Edition), its platforms are the union of its own and the parent's (one hop,
   fetched by id, cited in `igdb_parent_game_id`). The group key for steps 5 and 6 is the
   parent id. Remasters and remakes (`game_type` 8/9) are their own games, never merged
   with the original, matching the registry's edition boundaries.
5. Per group key: if two or more catalog Steam rows resolve to it (the GTA V Legacy /
   Enhanced case), none of them is flagged: `shared_release`. If a native catalog row
   (registry or Part B) carries that IGDB id, the Steam row is not flagged: `native_owned`.
6. Otherwise `ps = {48: "PS4", 167: "PS5"}` ∩ platforms. Empty: `not_on_playstation`.
   Non-empty: `flagged`; the row's `platforms` becomes `["PC", *sorted(ps)]` merged with
   existing labels; `igdb_game_id` is set when NULL. An existing different
   `igdb_game_id` (from `canonical-ids`, which breaks ties by lowest id) is left alone and
   the row is recorded `ambiguous`.
7. Steam rows get no PlayStation Store link and no PS4/PS5 release identity in this part
   (`playstation_catalog_id` stays NULL; `identities.planned_releases` is unchanged). The
   label is a scope filter with a stored citation; the card keeps its Steam link.
8. A later check that no longer supports a label removes only labels in
   `added_platforms`.

### 5.4 Part B: native PlayStation rows (G2)

1. Walk `/games` with `where platforms = (48,167) & game_type = (0,4,8,9,10,11) &
   total_rating_count >= N; sort id asc;` using keyset paging on `id` (500 per page),
   fields: `name, alternative_names.name, url, game_type, version_parent, platforms,
   first_release_date, total_rating_count, cover.image_id, genres.name, themes.name,
   player_perspectives.name, game_modes.name, keywords.name,
   external_games.external_game_source, external_games.uid, external_games.url,
   external_games.platform` (names, because `map_attributes` maps names).
2. Skip, reported per reason and not stored:
   - any record with a `version_parent`: an edition of a game the walk already sees;
   - any Steam external (`source = 1`) on the game or its editions: the Steam catalog owns
     it (`on_steam`; Part A or `grow` covers it);
   - name or alternative-name key equal to a registry entry or an existing catalog row's
     name key: `registry_owned`;
   - a name key shared with any other PS4/PS5 game in IGDB, checked over the full
     unfloored PS4/PS5 walk (names only, a second cheap pass), not just the games above
     the floor: `ambiguous` for all of them;
   - fewer than 3 mapped tags under `igdb-tags-v1` (mirrors `grow`'s floor):
     `too_few_tags`.
3. Publish: `catalog_id = "playstation:igdb-<igdb id>"`, `app_id =
   native_catalog_key(catalog_id)`, `playstation_catalog_id = catalog_id`, IGDB `name`,
   `tags = dict.fromkeys(mapped, 1)`, `platforms = sorted(PS4/PS5 from IGDB platforms)`,
   `igdb_game_id`, `cover_url =
   https://images.igdb.com/igdb/image/upload/t_cover_big/<image_id>.jpg` when present,
   `metadata_status = "ready"`, embedding from name + tags with the verified encoder,
   identities through `assign_catalog_identities`. No description (no IGDB summary text is
   stored or shown).
4. Store link: PlayStation Store URLs from the game's own `external_games` with
   `source = 36` whose host passes `StoreLink("playstation", …)`; prefer the PS5 entry,
   else PS4; if more than one remains for the chosen platform, no link (a provenance link
   is never guessed). The IGDB URL is the row's cited source either way.
5. Withdrawal: a published native row is `withdrawn` when a later run finds its record
   gained a Steam external (`now_on_steam`), the registry gained an entry with its name key
   (`registry_owned`), its name became shared (`ambiguous`) or IGDB no longer lists PS4/PS5.
   Withdrawal removes the labels in `added_platforms` (so it leaves the PlayStation scope)
   and sets `metadata_status = "withdrawn"`, which retrieval treats as ineligible in every
   scope; the row, its key, vector, identities and any history joins stay for lineage.
   Nothing is deleted or moved. Dropping below a later `--min-ratings` does not withdraw a
   published row; the floor applies to new publications only.
6. The registry publisher (`publish_playstation_catalog`) keeps its validation, and gains
   one check: an entry whose name key equals a published Part B row's name fails for
   operator review, like its existing native-identity conflict (the operator runs Part B
   first, which withdraws the IGDB row, then publishes the registry). Part B uses its own
   publish function sharing the embedding/identity helpers.

### 5.5 Part C: history joins to native rows (G3)

PSN (`profile/connected.py`), after the existing name and registry joins fail, for a title
whose `console_title_metadata` record is `matched` or `aliased`:

1. **Native row.** The one native catalog row whose `igdb_game_id` equals the record's
   joins (basis `igdb_release` when one platform is positively evidenced, else
   `igdb_game`, mirroring `reviewed_release`/`reviewed_game`; both get `psn/identities.py`
   `_JOINED` entries).
2. **Steam row.** Otherwise, exactly one of the record's `steam_app_ids` that is a
   positive catalog id joins (basis `igdb_steam_release`), as Xbox does since PR #29.
   This covers a PS-played game whose PSN name differs from its Steam name, which would
   otherwise surface as a PlayStation discovery once Part A flags it.
3. Platform discipline on native rows is the registry's subset rule, not intersection: a
   `ps4_game` or `ps5_native_game` category must be among the row's platforms; a
   trophy-only title joins only when its listed trophy platforms are a subset of them. The
   same check now also applies to exact-name joins that land on an IGDB-native row;
   failing it makes the title uncertain, not joined. The Steam-release join in step 2
   follows Xbox's rule (the record's own Steam uid, no platform label needed, since Part A
   may not have checked that row yet), except that trophy-only titles never take it.
4. Two candidate rows: no join, uncertain, as for same-named rows.

These are full joins like name joins (membership, played-game exclusion, completions,
Quick check).

Xbox (`profile/xbox_history.py`) keeps its rule that negative rows are never Xbox play
(module docstring, `:106-107`). A matched Xbox record whose IGDB id equals a native PS
row's adds that row to the uncertain set only: kept out of discovery
(`retrieval.py:138`), not library, no completions. `BUILDER_VERSION` becomes
`evidence-v1.5.5-playstation-igdb-catalog`; the policy version is unchanged.

### 5.6 UI

Unchanged. Native covers already accept any public HTTPS host except Steam assets
(`frontend/src/lib/catalog-display.ts`), and "View on PlayStation" appears only with a
validated store link.

## 6. Acceptance

- Unit tests with fixture IGDB payloads for every resolution in 5.3 and 5.4, including:
  GTA V shared release; a GOTY edition on Steam whose parent lists PS4 (flagged, parent
  cited); a PS4 original with no Steam external next to its PS5/PC remaster on Steam (both
  stay, as distinct games); a PS-only game with two store URLs (no link); a native row
  that gains a Steam external (withdrawn, Steam row then flagged on the next run, never
  both in the scope); a registry entry added for a published name (registry publish
  fails until Part B withdraws).
- Joins in 5.5: a PSN title joining a native row (excluded from discovery); a PSN title
  joining a flagged Steam row by `steam_app_ids` with a different name; a trophy set
  "PS3,PS4" failing the subset rule against a PS4-only row; an Xbox title making a native
  row uncertain, not library. No live network in tests.
- Dry run on the live stack reviewed line by line before the real run.
- After the real run: aggregate counts of PlayStation-scope rows (before 78), flagged
  Steam rows, native rows, and the owner's PSN/Xbox titles newly joined.
- Dated top-20 factual inspection of PlayStation-scope library and discovery runs
  before/after with `backend/scripts/preview_runs.py` (rollback-only), as CLAUDE.md requires
  for ranking-visible changes, in
  `docs/superpowers/execution/2026-11-09-playstation-catalog/real-library-read.md`.
- Full backend checks (pytest, ruff, format, mypy) green.

## 7. Risks

- IGDB platform lists describe the game, not a specific Steam edition; a Steam-only
  edition of a game released on PS4 gets the PS label. Accepted; the label claims "this
  game was released on PS4/PS5 per IGDB", which the stored citation supports.
- IGDB-mapped tags are fewer and unweighted compared with Steam's voted tags, so native
  rows may rank on thinner evidence. Reasons still need two supporting titles.
- Catalog IDF shifts with a few thousand new rows; profiles rebuild on the next request.
- Rating-count floor trades breadth for noise; measured, not guessed.

## 8. Left to the builder

File layout inside `catalog/`, query batching details, how the dry-run report is
formatted, test fixture shapes, and refactoring the shared embed/identity steps out of
`catalog/playstation.py` without changing its behaviour.

## 9. Calls the author made

1. Shared-release Steam rows are flagged none, not all or one.
2. No PS Store link on flagged Steam rows.
3. No IGDB summary text stored.
4. Native rows from IGDB carry only PS4/PS5 labels even when IGDB lists PC/Xbox.
5. Rating floor chosen from a three-level dry run, default 10.
6. `canonical-ids` is left alone; Part A never overwrites its values.

After the builder check (Opus, 2026-11-09):

7. PSN gains the `igdb_steam_release` join Xbox already has (5.5 step 2).
8. Editions use their `version_parent`'s platforms in Part A (an expanded game is a release of
   its own there, item 21) and are skipped in Part B (version editions and expanded games
   alike, items 17 and 19);
   remasters and remakes stay distinct games, as the registry treats them.
9. Invalidated native rows are withdrawn (labels removed, ineligible everywhere), never
   deleted; the registry publisher refuses a name a Part B row holds.
10. Xbox play of a PS-native game only makes the row uncertain; the Xbox rule that
    negative rows are not Xbox play stands.
11. Part B skips are reported, not stored.
12. PSN platform checks use the registry's subset rule, also on exact-name joins to
    IGDB-native rows.
13. Flagged Steam rows get labels only, no PS release identities.
14. Name uniqueness is checked over all PS4/PS5 games in IGDB, not just those above the
    floor.
15. Steam uid batches are 250; Part B asks for attribute names.
16. (Plan) Native runs before flags in one transaction; withdrawn rows are left out of the
    history loader's catalog so their joins fall to the Steam row.

Amendment after the first live run (2026-11-09; four duplicates found in review). It refines
5.3 step 5 and 5.4 steps 2 and 5; nothing else in this design changes.

17. An expanded game (`game_type` 10 with `parent_game`, IGDB's Director's Cut) is an edition
    exactly like a `version_parent` edition in Part B (`edition` skip, `on_steam` and
    `registry_owned` parents and withdrawal in 5.4; item 21 keeps it out of 5.3). One helper,
    `edition_parent`, decides both links. A base whose edition or expanded
    game has a name key in the reviewed registry is `registry_owned`.
18. A Steam row resolving (directly or through its edition parent) to the IGDB game of an
    IGDB-native row proves that game is on Steam, even when the Steam edition is PC-only and so
    never in the PS4/PS5 walk. In 5.3 step 5 only a reviewed-registry native row now makes a Steam
    row `native_owned`; an IGDB-native row is withdrawn `now_on_steam` in the same flag pass and
    the Steam row is decided as if it did not exist. Later native passes treat any game a
    `steam_flag` provenance row resolved to (`flagged`, `not_on_playstation`, `shared_release`)
    as `on_steam`, so the withdrawn row is never republished. The flag pass withdraws on exactly
    those three resolutions, not on `ambiguous` or a registry `native_owned`, so the two passes
    can never undo each other.

Amendment after the duplicate rules' live dry run (2026-11-09; eight editions left the scope). It
refines 17 and 5.4 step 2; nothing else changes.

19. An edition (item 17) defers to its parent only when that parent is itself an accepted PS4/PS5
    game in the unfloored name pass (`defers_to_parent`), so the parent's row can represent it.
    An edition whose parent is no PS4/PS5 game (Catherine: Full Body, an edition of the PS3 game
    Catherine) is decided as a game of its own by every other 5.4 rule, unchanged: `on_steam`,
    `registry_owned`, `ambiguous` (it counts as a game for its name), `too_few_tags`,
    `key_collision`. A published row of that kind is never withdrawn as `ambiguous` for being an
    edition, and one a run already withdrew for it is published again. What an edition says
    about its parent (a Steam uid, a registry name) still applies to the parent, and the flag pass
    grouping is unchanged.

Amendment after the second live dry run (2026-11-09; standalone expansions invisible). It refines
the accepted game types in section 4 and 5.3 step 3; nothing else changes.

20. IGDB `game_type` 4 (standalone expansion: Marvel's Spider-Man: Miles Morales, Uncharted: The
    Lost Legacy, inFAMOUS First Light, Dishonored: Death of the Outsider) is accepted: the accepted
    set is 0, 4, 8, 9, 10, 11 in `console_titles.ACCEPTED_GAME_TYPES` and
    `igdb.PLAYSTATION_GAME_TYPES` (still pinned equal by a test). A standalone expansion is a
    game of its own: `edition_parent` reads `parent_game` only on type 10, so the flag pass groups
    a type-4 claim by its own id and uses its own platforms, and an edition of it defers to it.
    Without 4 the walk and the Steam claims never saw these games, so Miles Morales' Launch
    Edition was published as a game of its own and Steam rows for them were `no_match`.
    Changing the accepted set needs `playstation-catalog --refresh` and `console-metadata
    --refresh` (the 30-day re-ask does not revisit answered rows). The reviewed registry keeps
    what it owns: Miles Morales and inFAMOUS First Light are registry names.

Amendment after the third live dry run (2026-11-09; 44 Steam rows lost their label). It narrows 17 to
the native pass and refines 5.3 step 4; nothing else changes.

21. In the flag pass (Part A) an expanded game is a release of its own: the group key, the platform
    union, the parent fetch and `igdb_parent_game_id` use `version_parent` only
    (`release_parent`); `edition_parent` (both links) stays the native pass's rule. The flag pass
    asks whether a Steam product is on PS4/PS5, and an expanded game has its own platforms:
    grouping Dark Souls II with Scholar of the First Sin made both `shared_release` and labelled
    neither, and the parent's platforms invented a PS4 label for Bully: Scholarship Edition. The
    native pass asks whether a PS-only base should be published beside its expanded game or a
    registry row, where reading the link is right. A flag decision for an expanded game withdraws
    no native row (it cites the cut, not its parent); a native base whose expanded game is on Steam
    and PS4/PS5 is still `on_steam` through the native pass's `edition_on_steam`.
