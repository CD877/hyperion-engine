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
  Director's Cut) uses its `version_parent`'s platforms; a remaster or remake is its own game.
- **Native pass (Part B).** An accepted PS4/PS5 game with no Steam release becomes a native row
  `playstation:igdb-<igdb id>` (negative key from `native_catalog_key`), tags from the
  `igdb-tags-v1` map (at least 3 mapped tags), IGDB cover art, at most one validated PlayStation
  Store link, and PS4/PS5 labels. No IGDB summary text is stored.
- **Withdrawal.** A published native row IGDB later invalidates (its record gained a Steam
  external, or an edition of it did, or it became an edition of another game, withdrawn as
  `ambiguous`) is kept but set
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
| `native_owned` | a native catalog row carries the IGDB game, or the reviewed registry covers it (registry rows have no IGDB id, so the game's or the edition parent's name key is matched): the Steam row is not flagged (due on every run) |
| `published` | native row published or refreshed from IGDB |
| `withdrawn` | native row invalidated; `withdrawn_reason` is `now_on_steam`, `registry_owned`, `ambiguous` or `no_longer_on_playstation` |

Skipped IGDB games with no catalog row are only reported by the run, never stored: `edition`,
`on_steam` (the game or any of its editions, read from the unfloored name pass, lists a Steam
external), `registry_owned`, `ambiguous` (name shared with another PS4/PS5 game, counted over
the *unfloored* PS4/PS5 walk), `too_few_tags`, `unnamed` (name is only symbols),
`key_collision`.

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
- No PS3/Vita/PSP labels (`hyperion_releases` allows only PC/PS4/PS5), no GOG/Epic PC labels.
- IGDB's data terms (Twitch Developer Services Agreement) cover artwork URLs too; fine for the
  private stack, a public-release gate in `docs/SECURITY.md` section 7.
- Never run against live IGDB in tests: every behaviour here is proven with a fake client.
  Credentials, the live dry runs, deploy and `real-library-read.md` belong to the operator.
