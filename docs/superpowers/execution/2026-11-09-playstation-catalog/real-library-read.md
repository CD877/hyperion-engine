# PlayStation catalog expansion: real-library read (2026-11-09)

Operator-filled after the real run. Status: **not run.** No IGDB credentials existed when this
was built, so nothing below has been measured; every section is a heading to fill.
Spec: `docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md` (section 6).
Runbook: `docs/runbooks/playstation-igdb-catalog.md`.

Before filling anything, redact: no secrets, tokens, account ids or Steam ids. Game names, IGDB
names and IGDB URLs are public metadata and may appear.

## 1. Setup

- Source revision / image deployed:
- Migration 0024 applied (date, backup file name):
- Catalog version before / after the real run:
- PlayStation-scope rows before (the live stack had 78 on 2026-11-09):

## 2. Dry runs at three floors

`playstation-catalog --dry-run --min-ratings N`, then the choice and why (the default is 10).

| Floor | Native published | on_steam | registry_owned | ambiguous | too_few_tags | key_collision | Steam flagged | shared_release | native_owned | not_on_playstation | no_match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | | | | | | | | | | | |
| 10 | | | | | | | | | | | |
| 20 | | | | | | | | | | | |

Lines read before the real run (anything odd, e.g. a name listed `ambiguous` that is not):

## 3. After the real run

Aggregate probe (runbook): PlayStation-scope rows, flagged Steam rows, native rows, withdrawn
rows, by-resolution counts. Then the owner's PSN/Xbox titles newly joined (the projection probe in
`docs/runbooks/console-title-metadata.md`, before and after): `joined`, `native`,
`native_tagless`, PSN titles joined to native rows (`igdb_release` / `igdb_game`) and to flagged
Steam rows (`igdb_steam_release`), Xbox titles that made a native row uncertain.

## 4. `backend/scripts/preview_runs.py` before and after

Rollback-only, snapshot built in session (recipe: CLAUDE.md "Analysis loop"), platform
`playstation`. Per mode (`similar`, `playstyle`, `mood`) and scope (`library`, `discovery`):

| Mode / scope | Candidates before | Candidates after | Top picks before | Top picks after |
| --- | --- | --- | --- | --- |
| | | | | |

## 5. Dated top-20 factual inspection

Date of the read:

For the PlayStation-scope **library** and **discovery** runs after the real run, each of the top 20
picks with: whether it is a flagged Steam row or a native row, the cited IGDB platform/tag source,
whether the owner played it on any connected platform (a played game must never be a discovery
pick), and whether any platform label or tag lacks a stored citation. Plain words; nothing here is
calibration or efficacy.

| # | Pick | Steam row / native row | Platform label cited? | Played on PS/Xbox/Steam? | Notes |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

## 6. Wrong labels or joins found

Every label or join that is not supported (name, IGDB name and URL, which resolution or join basis
produced it, what was changed). A wrong one is fixed in the rules, not tuned around.
