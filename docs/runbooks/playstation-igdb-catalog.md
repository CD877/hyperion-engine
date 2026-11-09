# PlayStation catalog expansion from IGDB

The PlayStation scope (`context.platform == "playstation"`) keeps only catalog rows whose
`platforms` contain `PS4` or `PS5`. Before this work that was the 78 hand-reviewed registry rows
([playstation-catalog.md](playstation-catalog.md)). `python -m hyperion.catalog
playstation-catalog` grows it from IGDB without guessing: every label and every tag has a stored
IGDB citation. Design: `docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md`;
plan: `docs/superpowers/plans/2026-11-09-playstation-catalog-expansion.md`.

## What it does

- **Flag pass (Part A).** A Steam catalog row whose IGDB record (found through the Steam uid on
  `/external_games`) lists PS4 (48) or PS5 (167) gains the label(s) in `platforms`, with `PC`
  first when the row lacked it (`PC` is recorded in `added_platforms` too, so flag then unflag
  restores the original list exactly). A game the reviewed registry covers (the claimed game's
  name, or an edition's parent name, equals a registry name, alias or Steam name) is never
  flagged: the registry row owns it. Changed rows are written with one bulk UPDATE per 1000 rows. The row keeps its Steam link and gets no PlayStation Store link and no PS4/PS5 release
  identity: the label is a scope filter with a citation, not a release claim. An edition (GOTY,
  Complete) uses its `version_parent`'s platforms and is the same release as its game. An
  **expanded game** (IGDB's Director's Cut: `game_type` 10 linked by `parent_game`, not
  `version_parent`) is a different product, judged on its own platforms: see
  [Editions](#editions-and-expanded-games). A remaster or remake is its own game.
- **Native pass (Part B).** An accepted PS4/PS5 game with no Steam release becomes a native row
  `playstation:igdb-<igdb id>` (negative key from `native_catalog_key`), tags from the
  `igdb-tags-v1` map (at least 3 mapped tags), IGDB cover art, at most one validated PlayStation
  Store link, and PS4/PS5 labels. No IGDB summary text is stored.
- **Withdrawal.** A published native row IGDB later invalidates (its record gained a Steam
  external, or an edition or expanded game of it did, or a Steam catalog row resolved to it, or a
  reviewed registry row now names one of its editions, or it became an edition of another game,
  withdrawn as `ambiguous`) is kept but set
  `metadata_status = 'withdrawn'` with its labels removed. Retrieval skips withdrawn rows in every
  scope; the PSN/Xbox history loader leaves them out, so their joins fall to the Steam row. The
  row, key, vector, identities and provider references stay for lineage. Nothing is ever deleted.
- **History joins.** A PSN title whose cited IGDB record names a native row joins it
  (`igdb_release` with one positive platform, else `igdb_game`); otherwise the record's one
  catalog Steam release joins (`igdb_steam_release`; never for a trophy-only title). The
  registry's subset platform rule applies: a `ps4_game` needs `PS4` on the row, a trophy set must
  list only platforms the row carries, and an exact-name hit on an IGDB-native row that fails the
  rule is *uncertain*, not joined. An Xbox title that resolves to a native row only keeps that row
  out of discovery (uncertain); it is never Xbox play, library, minutes or a completion.

## Provenance: `catalog_igdb_platforms` (migration 0024)

Shared and public (no `steam_id`/`auth_generation`; outside the privacy export maps), one row per
catalog row the command has checked.

| `resolution` | Meaning |
| --- | --- |
| `flagged` | Steam row, IGDB lists PS4/PS5: labels added (`added_platforms` says which, `PC` included when the row lacked it) |
| `not_on_playstation` | Steam row, IGDB lists neither: any label this command added is removed |
| `no_match` | no accepted IGDB game claims the Steam app (or only DLC/bundles do) |
| `ambiguous` | two games claim the Steam app, or the row's own `igdb_game_id` (canonical-ids) names a different game: left alone, never overwritten |
| `shared_release` | two or more Steam rows resolve to one IGDB game (GTA V Legacy/Enhanced): none flagged |
| `registry_owned` | the row's name key is a reviewed registry name, alias or Steam name: untouched, no lookup |
| `native_owned` | a **reviewed-registry** native row carries the IGDB game, or the registry covers it (registry rows have no IGDB id, so the game's or the edition parent's name key is matched): the Steam row is not flagged (due on every run). An IGDB-native row (`playstation:igdb-<id>`) is *not* an owner: it is withdrawn instead, see [Native rows a Steam row duplicates](#native-rows-a-steam-row-duplicates) |
| `published` | native row published or refreshed from IGDB |
| `withdrawn` | native row invalidated; `withdrawn_reason` is `now_on_steam`, `registry_owned`, `ambiguous` or `no_longer_on_playstation` |

`igdb_parent_game_id` is the `version_parent` whose platforms were used. An expanded game's
`parent_game` is never recorded or fetched by the flag pass.

Skipped IGDB games with no catalog row are only reported by the run, never stored: `edition`
(a `version_parent` edition or an expanded game **whose parent is itself a PS4/PS5 game** in the
unfloored name pass; any other edition is decided as a game of its own, see
[Editions](#editions-and-expanded-games)), `on_steam` (the game or any of its editions or
expanded games, read from the unfloored name pass, lists a Steam external, **or a Steam catalog row
resolved to it**: a `steam_flag` provenance row with resolution `flagged`, `not_on_playstation` or
`shared_release` whose `igdb_game_id` or `igdb_parent_game_id` is the game), `registry_owned` (the
game's own name or alias, **or the name of one of its editions or expanded games**, is a reviewed
registry name), `ambiguous` (name shared with another PS4/PS5 game, counted over the *unfloored*
PS4/PS5 walk; an edition that defers to its PS4/PS5 parent never counts), `too_few_tags`, `unnamed` (name is only
symbols), `key_collision`.

## Editions and expanded games

IGDB links an edition to its game in two ways, and the two passes ask different questions of
them (`catalog/playstation_igdb.py`): `version_parent` (GOTY, Complete, Deluxe) and `parent_game` on
a record whose `game_type` is 10 (expanded game: a Director's Cut). `parent_game` on any other game
type is a DLC, bundle or standalone-expansion link and is ignored; `version_parent` wins if both
are set.

- **Flag pass** (`release_parent`: `version_parent` only). Is this Steam product on PS4/PS5? A
  GOTY or Complete edition is the same release as its game: the group key is the parent, so two
  Steam rows of one game (GTA V) are `shared_release`, the parent's platforms are used and cited in
  `igdb_parent_game_id`, and parents are fetched by id. An expanded game is a **release of its
  own**: its own group key, its own cited platforms, no parent fetched or recorded. Dark Souls II is
  not on PS4 (`not_on_playstation`) and Scholar of the First Sin is (`flagged` PS4); grouping them
  made both `shared_release`, labelled neither, and a parent's platforms invented labels (Bully:
  Scholarship Edition was never on PS4, whatever Bully's re-release did). Devil May Cry 4 and its
  Special Edition, Strike Suit Zero and its Director's Cut, Observer and System Redux are the same
  case. A Steam row IGDB claims for an expanded game proves nothing about its original's native
  row (no `now_on_steam` withdrawal from the flag pass); the native pass below still does that
  when the expanded game is on PS4/PS5 and on Steam.
- **Native pass** (`edition_parent`: both links). Is a PS-only base to be published beside its
  expanded game or a registry row? An expanded game is skipped as `edition` and never counts a name. A parent whose
  expanded game or edition has a Steam uid is `on_steam`. A parent whose expanded game or edition
  has a name key in the reviewed registry is `registry_owned`: Ghost of Tsushima is the live case,
  where the registry owns "Ghost of Tsushima Director's Cut", so the base game must not be a
  second PlayStation row beside it. A published row that is now one of these is withdrawn
  (`registry_owned`, `now_on_steam`, or `ambiguous` when it became an edition itself), whether
  or not the walk returned it above the rating floor (the facts come from the unfloored name pass).

The name pass now also reads `game_type` (an expanded game is an edition only with its
`parent_game`), `category` as its deprecated fallback, and `parent_game`.

**An edition defers to its parent only when the parent is a PS4/PS5 game.** The name pass walks
exactly the accepted PS4/PS5 games, so a parent in it can be the row that represents the edition.
Catherine: Full Body (PS4) is an edition of Catherine, a PS3 game: Catherine is not in the walk, so
nothing else would publish the line and the edition is decided as a game of its own, by every
other rule unchanged (`on_steam`, `registry_owned`, `ambiguous`, `too_few_tags`, `key_collision`).
It counts as a game for the name it carries (`ambiguous` against a same-named game), and a
published row of this kind is never withdrawn for being an edition (a withdrawn one, a row the
first duplicate rules withdrew as `ambiguous`, is published again: `metadata_status` back to
`ready`, provenance `published`). What an edition says about its parent is unchanged: a Steam uid
or a registry name on it still makes the parent `on_steam` or `registry_owned`. The flag pass is
unchanged: its grouping and the parent's platforms use the parent whatever its platforms are.

## Native rows a Steam row duplicates

Some IGDB games are on Steam only as a PC-only edition (The Last Door - Collector's Edition,
Disney Infinity 3.0: Gold Edition, Godfall Ultimate Edition). That edition is not on PS4/PS5, so the
PlayStation walk never sees its Steam uid and the native pass publishes the base game, while the flag
pass labels the Steam row from the base game's platforms. The flag pass settles it:

1. A Steam row that resolves, **directly or through its edition parent**, to the IGDB game of an
   IGDB-native row proves that game is on Steam. It is decided as if no native row existed:
   normally `flagged`, still subject to `shared_release`, a registry owner, and an `ambiguous`
   canonical id.
2. In the same run the native row is withdrawn with reason `now_on_steam`: the labels it added come
   off, `metadata_status = 'withdrawn'`, its provenance row says `withdrawn`. Nothing is deleted. The
   flags part of the run reports it under `withdrawn` (the native row's name), next to the Steam
   row's own resolution, so a dry run shows both sides.
3. Only the resolutions the native pass trusts on the next run prove it: `flagged`,
   `not_on_playstation` and `shared_release` (so a `shared_release` pair of Steam rows withdraws it
   too, and Steam owns the game). `ambiguous` (two IGDB games claim the app, or the row's own
   canonical `igdb_game_id` disagrees) and `native_owned` (a registry row owns the game) prove
   nothing and withdraw nothing: the native pass would republish the row at its next run and the
   Steam row's re-ask would withdraw it again, so the two passes share one set of resolutions.
4. Later runs do not republish it. The native pass treats every IGDB game a `steam_flag` provenance
   row resolved to (resolution `flagged`, `not_on_playstation` or `shared_release`, either id column)
   as `on_steam`, and a withdrawn row is not re-withdrawn or rewritten, so a quiet re-run changes no
   catalog row and does not bump the version. If IGDB's Steam claim goes away (the Steam row becomes
   `no_match`) the reason clears and the game may be published again.
5. Registry native rows are unchanged: they carry no IGDB id, own their game by name or IGDB id, and
   leave the Steam row `native_owned`.

Because the withdrawal lives in the flag pass, `--part native` alone never performs it: use the
default `--part all` (or `--part flags`).

## Accepted game types

The walk, the Steam-claim flagging and console-title matching accept IGDB `game_type` 0 main
game, 4 standalone expansion, 8 remake, 9 remaster, 10 expanded game and 11 port
(`console_titles.ACCEPTED_GAME_TYPES`, the same set as `igdb.PLAYSTATION_GAME_TYPES`, pinned
equal by a test). A standalone expansion (Marvel's Spider-Man: Miles Morales, Uncharted: The Lost
Legacy, inFAMOUS First Light, Dishonored: Death of the Outsider) is a game of its own, never an
edition: only type 10 reads `parent_game`, so a type-4 record's `parent_game` is ignored by
`edition_parent` and by the flag pass's grouping, and an edition of it (`version_parent`, Miles
Morales - Launch Edition) defers to it like to any PS4/PS5 parent. **A change to this set needs
`playstation-catalog --refresh` (re-asks every Steam row, about 29k rows at 250 per call) and
`console-metadata --refresh`**: the 30-day re-ask never revisits a row IGDB answered `no_match`
under the old set.

The reviewed registry still owns what it reviewed: Miles Morales and inFAMOUS First Light are
registry names, so they stay with the registry rows (`on_steam` first when IGDB lists a Steam
release, else `registry_owned`) and their Steam rows are `registry_owned`/`native_owned`, never
flagged.

## Prerequisites

1. Migration 0024 applied (additive; downgrade restores the two-value status check after setting
   withdrawn rows to `ready`). Never inferred from the repository: check the live schema.
2. `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` in the protected runtime env file, exactly as for
   `console-metadata` (see [console-title-metadata.md](console-title-metadata.md)); without them
   the command exits 2 before doing anything.
3. The verified local encoder in the image (native rows are embedded in the run).
4. Run after any `grow` batch has finished: the catalog vocabulary and the Steam rows it checks
   must be settled, and the run holds the identity advisory lock and catalog row locks until it
   commits, so do not run it while the worker is syncing or `grow`/`embed` is running.
5. Registry-first order: **run this command before publishing a reviewed registry entry whose
   title an IGDB native row already holds.** `publish-playstation` refuses such an entry
   (`registry entry name is held by an IGDB-native row; run playstation-catalog first`); this
   command then withdraws the IGDB row as `registry_owned` and the registry publishes.

## Run it

From the selected checkout root, in the api container (container name and `docker exec` pattern as
in [catalog-growth.md](catalog-growth.md); never against a disposable test database by accident):

```bash
just backup --project hyperion-private-e09811888780 --container hyperion-private-e09811888780-postgres --database EXACT_DB --user EXACT_ROLE --file hyperion-pre-playstation-catalog.sql.gz
```

Dry runs write nothing and bump nothing. Run all three floors and record the counts in
`docs/superpowers/execution/2026-11-09-playstation-catalog/real-library-read.md`:

```bash
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog playstation-catalog --dry-run --min-ratings 5
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog playstation-catalog --dry-run --min-ratings 10
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog playstation-catalog --dry-run --min-ratings 20
```

Each prints, per pass, the count per resolution and the first 25 public game names, then one JSON
line. Read the lines before the real run (the default `--min-ratings` is 10; the floor applies to
*new* native rows only, so a published row never drops out because a later floor is higher). Then:

```bash
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog playstation-catalog --min-ratings 10
```

Options: `--part flags|native|all` (default `all`: native first, then flags, in **one**
transaction with **one** catalog-version bump when any catalog row changed, so a native row
withdrawn as `now_on_steam` lets its Steam row be flagged in the same run), `--refresh` (ask
every Steam row again, including ones checked in the last 30 days; the native walk always runs),
`--limit N` (caps Steam rows asked and new native rows published), `--dry-run`. Any error part-way
rolls the whole run back: no rows, no labels, no provenance, no bump. A re-run with nothing
changed in IGDB changes no catalog row and does not bump the version.

Pacing follows the IGDB client (4 requests/s, 250 Steam uids per batch, 500 rows per page). A
Steam claim batch whose answer fills a 500-row page is split in half and asked again, down to
one uid (one uid that still fills a page aborts the run): a claim past the cut would otherwise
read as `no_match` for 30 days.
After the real run, the first profile read rebuilds (builder `evidence-v1.5.5-playstation-igdb-catalog`)
and recomputes the tag IDF once; `refresh-index` does that ahead of time. Then
`assign-identities --check` as in `catalog-growth.md`.

## Re-run after the duplicate rules (live stack, 2026-11-09)

The first live run (before these rules) left four IGDB-native rows that duplicate a game the catalog
already has. After redeploying the image with the rules, back up, run both dry-run and real run with
the default `--part all` at the floor the first run used (`--min-ratings 10`), and read the dry-run
lines first. Expected, all in one transaction and one version bump:

| Game | Why it duplicated | Where the fix shows |
| --- | --- | --- |
| The Last Door, Disney Infinity 3.0, Godfall | a PC-only Steam edition (`version_parent` = the native game) was `native_owned` and unlabelled | flags part: `withdrawn` +3 (the native rows' names) and those three Steam rows `flagged` instead of `native_owned` |
| Ghost of Tsushima | the registry owns "Ghost of Tsushima Director's Cut"; IGDB models the cut as an expanded game with `parent_game`, so the base looked like a separate game | native part: `registry_owned` and `withdrawn` +1; the cut itself is counted under `edition` |
| Catherine: Full Body, Ninja Gaiden Sigma, Mobile Suit Gundam Extreme Vs. Maxiboost ON, Naruto Shippuden: Ultimate Ninja Storm 4 Road to Boruto, Virtua Fighter 5 Ultimate Showdown, Resident Evil Code: Veronica X, Absolute Drift Zen Edition, Unmechanical Extended Edition (and possibly Sonic the Hedgehog) | PS4/PS5 editions of PS3, Xbox 360 or PC-era games outside the PS4/PS5 walk; the first duplicate rules skipped them as `edition` (and withdrew a published one as `ambiguous`), so the line left the PlayStation scope | native part: `published` +N instead of `edition`, and no `withdrawn` for them; a row already withdrawn for this is published again |
| Marvel's Spider-Man: Miles Morales - Launch Edition | IGDB classes Miles Morales as a standalone expansion (`game_type` 4), which the walk did not accept, so the edition's parent was absent and the edition was published as a game of its own | native part: `on_steam` for Miles Morales, `edition` and `withdrawn` +1 for the Launch Edition (reason `ambiguous`); other standalone expansions without a Steam release or a registry name (Uncharted: The Lost Legacy, Dishonored: Death of the Outsider) are `published` +N, and Steam rows IGDB claims for a standalone expansion are `flagged` instead of `no_match` (needs `--refresh`, see [Accepted game types](#accepted-game-types)) |
| Dark Souls II + Scholar of the First Sin, Devil May Cry 4 + Special Edition, KOF XIII Steam Edition + Global Match, Strike Suit Zero + Director's Cut, Atelier Firis + DX, Dragon Quest XI + XI S, Dead Rising 2 + Off the Record, Observer + System Redux, Granblue Fantasy Versus + Rising, Divinity: Original Sin Classic + Enhanced Edition (44 rows in the held dry run on `3fc7a65`) | the flag pass grouped a Steam expanded game with its original, so both were `shared_release` and real PS4 games lost their label; a parent's platforms also invented labels (Bully: Scholarship Edition, never on PS4) | flags part: the expanded game is `flagged` on its own platforms, the original `not_on_playstation` (or `flagged` when it is on PS4/PS5 itself); no `shared_release` for them, and no native row withdrawn for Bully |

The dry run can list more than these. Any published native row that is an expanded game of
another game (`game_type` 10 with `parent_game`) whose parent is a PS4/PS5 game is withdrawn as
`ambiguous`, as a `version_parent` edition already was, and any other published native row whose
edition or expanded game carries a registry name or a Steam uid is withdrawn too. Review each
name in the `withdrawn` examples (the first 25 per resolution) and the count before the real run;
stop and ask if the count is far above the dozen or so listed.

Provenance written by code that grouped an expanded game with its original (`igdb_parent_game_id`
holding a `parent_game`) is rewritten by `--refresh`; the real run needs it, as the accepted-types
change above does.

A second real run immediately afterwards must report no change: every `withdrawn` row stays
withdrawn, the native part counts those games under `on_steam` (Steam rows) or `registry_owned`, and
`changed` is 0 with no version bump. Read-only counts for the record (no names, no accounts):

```python
import asyncio

from sqlalchemy import func, select

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform


async def main() -> None:
    async with get_sessionmaker()() as session:
        rows = (
            await session.execute(
                select(CatalogIgdbPlatform.withdrawn_reason, func.count())
                .where(CatalogIgdbPlatform.resolution == "withdrawn")
                .group_by(CatalogIgdbPlatform.withdrawn_reason)
                .order_by(CatalogIgdbPlatform.withdrawn_reason)
            )
        ).all()
    for reason, count in rows:
        print(reason, count)
    await dispose_engine()


asyncio.run(main())
```

## Aggregate probe (read-only)

Counts only, no names or accounts; stream into the api container as in CLAUDE.md "Analysis loop":

```python
import asyncio

from sqlalchemy import func, select, text

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform


async def main() -> None:
    async with get_sessionmaker()() as session:
        in_scope = await session.scalar(
            text(
                "SELECT count(*) FROM catalog_games WHERE metadata_status <> 'withdrawn' "
                "AND (platforms ? 'PS4' OR platforms ? 'PS5')"
            )
        )
        by_resolution = (
            await session.execute(
                select(CatalogIgdbPlatform.origin, CatalogIgdbPlatform.resolution, func.count())
                .group_by(CatalogIgdbPlatform.origin, CatalogIgdbPlatform.resolution)
                .order_by(CatalogIgdbPlatform.origin, CatalogIgdbPlatform.resolution)
            )
        ).all()
        native = await session.scalar(
            select(func.count()).where(
                CatalogGame.app_id < 0,
                CatalogGame.playstation_catalog_id.like("playstation:igdb-%"),
                CatalogGame.metadata_status != "withdrawn",
            )
        )
    print({"playstation_scope_rows": in_scope, "igdb_native_rows": native})
    for origin, resolution, count in by_resolution:
        print(origin, resolution, count)
    await dispose_engine()


asyncio.run(main())
```

Also record the owner's PSN/Xbox titles newly joined (the probe in `console-title-metadata.md`
before and after) and the PlayStation-scope library and discovery runs from
`backend/scripts/preview_runs.py` (rollback-only), with the dated top-20 factual inspection
CLAUDE.md requires for ranking-visible changes.

## Rollback

Restore the pre-run backup. The table is additive; reverting the image leaves it unread, and the
new `withdrawn` status is only ever written by this command. `alembic downgrade 0023` sets any
withdrawn row to `ready` first and drops the table (labels this command added stay on catalog
rows until the next run of the old code, which never reads them: remove them from the provenance
`added_platforms` before downgrading if they must go).

## Honest limits

- IGDB's platform list describes the game, not a specific Steam edition: a Steam-only edition of
  a game released on PS4 gets the label. The stored citation supports "this game was released on
  PS4/PS5 per IGDB", nothing about availability, price, PS Plus or exclusivity.
- IGDB-mapped tags are fewer and unweighted compared with Steam's voted tags, so native rows rank
  on thinner evidence; reasons still need two supporting titles.
- Retrieval: in the PlayStation scope, attribute pages interleave native and Steam rows (the
  all-platform rule, no popularity bonus), because native rows have no Steam reviews and would
  otherwise never reach a page once thousands of Steam rows carry PS labels.
- An edition (a `version_parent` edition or an expanded game) is never published as its own row
  while its parent is a PS4/PS5 game in the unfloored name pass: the parent's row represents it.
  When the parent is skipped for another reason (`too_few_tags`, below the rating floor for a
  first publication, `ambiguous`, `key_collision`) the line is absent from the PlayStation catalog.
- No PS3/Vita/PSP labels (`hyperion_releases` allows only PC/PS4/PS5), no GOG/Epic PC labels.
- IGDB's data terms (Twitch Developer Services Agreement) cover artwork URLs too; fine for the
  private stack, a public-release gate in `docs/SECURITY.md` section 7.
- Never run against live IGDB in tests: every behaviour here is proven with a fake client.
  Credentials, the live dry runs, deploy and `real-library-read.md` belong to the operator.
