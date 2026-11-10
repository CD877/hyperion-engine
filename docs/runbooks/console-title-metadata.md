# Console title metadata

Xbox and PlayStation play history counts toward the taste profile only when a title carries
tags. A title that matches exactly one Steam catalog row by name joins that row and rides its
tags, facets and vector. A title that does not (most Xbox 360 titles: abbreviated dashboard
names, games never on Steam) stays a *native* source, and an Xbox native with no tags adds no
fingerprint support, no anchor and no facet. `console_title_metadata` gives those titles cited
tags, or a Steam join, from IGDB. Design:
`docs/superpowers/specs/2026-11-08-console-title-metadata-design.md`; plan:
`docs/superpowers/plans/2026-11-08-console-title-metadata.md`.

## The table (migration 0023)

`console_title_metadata` is shared and public, like `game_achievement_pcts`: primary key
`(platform_family, title_key)` (`xbox` keyed by `xbox_title_key(name)`, `playstation` by
`title_key(name)`), no `steam_id` or `auth_generation`, only provider title names and public
IGDB game metadata. It is deliberately absent from `privacy/tables.py`, so owner export and
erasure never touch it. A row records the decision (`matched`, `aliased`, `ambiguous`,
`no_match`), the rule that accepted it (`match_basis`), the cited IGDB record (id, name, URL,
game type, platforms, release year), the Steam app ids on that record's own `external_games`,
the catalog-vocabulary `tags` with the IGDB fields they came from (`raw_attributes`), and
`mapping_version`, `alias_version`, `resolved_at` (when the decision last changed) and
`checked_at` (when IGDB was last asked).

## The command

```bash
python -m hyperion.catalog console-metadata [--dry-run] [--refresh] [--platform xbox|playstation] [--limit N]
```

Run it inside the api container (see `catalog-growth.md` for the container name and the
`docker exec` pattern). It needs `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` in the protected
runtime environment file (a Twitch application at dev.twitch.tv/console/apps, category
"Application Integration", any OAuth redirect such as `http://localhost`); without them it
exits 2 before doing anything. It is the only caller of IGDB for console titles; no profile,
request or worker path asks IGDB.

- It reads provider title names and platform strings across all accounts (never minutes,
  dates or unlocks) for titles that would stay native: not an exact one-row catalog join, and
  for PlayStation not covered by the reviewed registry or an edition alias.
- It asks IGDB `/games` on the union of the platforms the title was seen on (Xbox 360 12,
  Xbox One 49, Series X|S 169, Windows 6; PS3 9, Vita 46, PSP 38, PS4 48, PS5 167). A platform
  it cannot map (PC, mobile, a missing value) widens to the whole family set, never to an
  unfiltered search.
- One line per title asked, tab separated: family, provider name, resolution, basis, IGDB name,
  IGDB URL, tags; then one JSON summary line (counts, `changed`, `version_bumped`).
- `--dry-run` asks and prints but writes nothing and bumps nothing. `--refresh` asks every
  title again, including identified ones (use it after a mapping or alias change, or to
  re-confirm; a record IGDB no longer confirms turns `aliased` into `no_match`).
  `--limit N` caps titles searched this run, failed searches included. Pacing follows the
  IGDB client (0.3 s, retry on 429/5xx); 20 consecutive search failures stop the run (exit 1,
  the ABORTED line); titles that failed are not written and stay due.
- A run that wrote or changed at least one row ends with **one** `bump_catalog_version` in
  the same transaction, so profile snapshots and saved runs rebuild on the next read.
  Re-asking a row and getting the same answer moves only `checked_at` and bumps nothing; the
  first profile read after a bump recomputes the tag IDF once (`refresh-index` does that
  ahead of time).

## What is accepted

A candidate is accepted only when it is a whole game (`game_type`, else the deprecated
`category`, in 0 main game, 4 standalone expansion, 8 remake, 9 remaster, 10 expanded game,
11 port) and the
projection's own key function maps its `name` or one `alternative_names.name` to exactly the
provider title's key, and exactly one candidate does. Two or more are `ambiguous` and nothing
breaks the tie, not even a Steam uid: choosing between two IGDB games would be a guess about
which game was played. No fuzzy or similarity acceptance. IGDB's search ranking is only a
candidate list. Adding a game type to the accepted set (4 was added 2026-11-09) needs
`console-metadata --refresh`: a title answered `no_match` is otherwise not asked again.

A reviewed alias (`profile/console_aliases.py`) is a hypothesis: for a title with no match the
command searches IGDB for the alias's full title and applies the same rule; a hit is `aliased`
with basis `reviewed_alias`, a miss is `no_match`. To add one, edit the file (family, the
dashboard's own spelling, the full title; every entry must name a real title), rerun the
command. Editing the file changes `CONSOLE_ALIASES_VERSION`, which makes every `ambiguous` and
`no_match` row due once; identified rows stay until `--refresh`.

Tags come from the static map in `catalog/igdb_vocabulary.py` (`igdb-tags-v1`): IGDB genres,
themes, perspectives and modes to the catalog's own tag keys, plus at most eight keywords whose
folded name equals a catalog tag. A target absent from the live catalog vocabulary is dropped
with a warning, never written. Weights stay uniform, as for reviewed PlayStation tags.

## What the profile does with a record

`load_connected_projection` loads the whole table once (no provider I/O) and passes it to the
Xbox and PlayStation projections.

1. An exact one-row name join still wins, unchanged.
2. A `matched`/`aliased` Xbox record whose Steam ids include **exactly one** positive id present
   in the catalog joins that row (`igdb_steam_release`), a full join: it counts as known for
   discovery scope, edition suppression and completion records, like an exact-name join.
   Zero or several catalog Steam ids never join (a title with two same-named catalog rows stays
   uncertain).
3. Otherwise the title is a native source with the cited IGDB name, tags, facets and URL; its
   identity stays the provider key.
4. PlayStation natives not covered by reviewed metadata or a reviewed catalog entry take the
   record the same way (no new PlayStation join).

An unidentified title (`ambiguous`, `no_match`, or no row) behaves exactly as before: native,
tagless, counted in the Xbox totals. The `xbox_catalog_matches`, `xbox_igdb_catalog_matches`
and `xbox_tagged_native_titles` observations show the per-basis counts. `BUILDER_VERSION` is
`evidence-v1.5.4-console-title-metadata`; the policy version is unchanged.

## The IGDB credentials

The Twitch client ID and secret are read from the protected runtime env file and sent only in
the form body of the token request to `id.twitch.tv`. The catalog command line logs no request
URL. Builds before 2026-11-10 sent them in the token URL, which `httpx` printed at INFO
whenever a command requested a token, so output captured from `canonical-ids`,
`console-metadata` or `playstation-catalog` on such a build can hold the secret: redact or
delete it, and rotate.

Rotating (the owner does this; the values never go in chat, a ticket or a commit):

1. Twitch developer console → the application → **New Secret**. The old secret stops working.
2. Replace `IGDB_CLIENT_SECRET` in the protected runtime env file and recreate the api
   container, as in step 3 of the deploy order below.
3. Prove it with a run that asks IGDB about one Steam row and writes nothing:
   `playstation-catalog --dry-run --refresh --part flags --limit 1` must exit 0 and print its
   JSON result. With a wrong secret the token request fails and the run ends in an
   `HTTPStatusError` naming `https://id.twitch.tv/oauth2/token` and the status (400 or 403),
   nothing else. Do not use `console-metadata` as the proof: it counts a failed search, logs
   only the error type and still exits 0 until 20 consecutive failures, and it requests no
   token at all when no title is due. The same rules as any `playstation-catalog` run apply
   (not while the worker is syncing; see
   [playstation-igdb-catalog.md](playstation-igdb-catalog.md)).

Only the catalog commands use these credentials; the API and worker never call IGDB.

## Deploy order (build session, with the owner's go-ahead)

1. Backup (`just backup ...` as in `catalog-growth.md`; rollback is restoring it).
2. `private-migrate` to 0023, rebuild both images, `private-up`, `private-smoke`.
3. Add `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` to the protected runtime env file mounted at
   `/opt/hyperion/backend/.env`, recreate the api container.
4. `console-metadata --dry-run`; read every line; fix any wrong identity in the alias file
   before the real run (a wrong identity is fixed, not tuned around).
5. Real run (one catalog bump), optionally `refresh-index`.
6. Probe the owner's projection read-only (streamed into the api container as in CLAUDE.md
   "Analysis loop"; `STEAM_ID` is the owner's, nothing is written):

```python
import asyncio
import sys

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.profile.connected import load_connected_projection


async def main(steam_id: int) -> None:
    async with get_sessionmaker()() as session:
        history = (await load_connected_projection(session, steam_id)).history
    natives = history.native_games
    print(
        {
            "joined": len(history.games),
            "native": len(natives),
            "native_tagless": sum(1 for n in natives if not n.tags),
            "xbox_matched_by_name": history.xbox_matched_by_name,
            "xbox_matched_by_igdb": history.xbox_matched_by_igdb,
            "xbox_tagged_native": history.xbox_tagged_native,
            "xbox_untagged_native": history.xbox_untagged_native,
        }
    )
    await dispose_engine()


asyncio.run(main(int(sys.argv[1])))
```

7. Fill `docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md`.

## Rollback

The table is additive. Restore the pre-migration backup, or revert the image and leave the
table: the old code never reads it. Dropping rows (or the table, `alembic downgrade 0022`)
returns every title to its previous behaviour after the next catalog version bump.

## Honest limits

- Xbox reports no minutes for Xbox 360 titles: they weigh `log1p(1)` each ("played, duration
  unknown"). Genre presence is counted; the 360 era stays under-represented hour-wise.
- IGDB alternative names cover acronyms but not every dashboard abbreviation; the alias file
  carries the rest and must be kept per owner library as more identities link.
- A Steam join through IGDB is IGDB's edition judgement: a 360 original joining a Steam row
  that is a later port of the same IGDB game is intended; a remaster is a separate IGDB game
  and never joins the original.
- IGDB is free for non-commercial use under the Twitch Developer Services Agreement; commercial
  use needs Twitch's agreement. Fine for the private stack; a public-release gate in
  `docs/SECURITY.md` section 7.
- Live IGDB credentials did not exist when this was built: every behaviour above is proven
  with a fake transport and fake searcher, not against the live service.
