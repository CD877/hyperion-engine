# Console title metadata: real-library read (2026-11-08)

Operator-filled after the real run. Status: **filled 2026-11-09 by the operator** (live IGDB, real
account, uncommitted). The builder had no IGDB credentials, so every number below comes from the live stack.
Spec: `docs/superpowers/specs/2026-11-08-console-title-metadata-design.md` (section 6.3).
Runbook: `docs/runbooks/console-title-metadata.md`.

Before filling anything, redact: no secrets, tokens, account ids or Steam ids. Provider title
names, IGDB names and IGDB URLs are public game metadata and may appear.

## 1. Setup

- Source revision / image deployed: migration and first deploy at `df1710623d6b...` (PR #29 merge), 2026-11-09
  morning; the real `console-metadata` run itself executed on `190f2285a86a...` (PR #30 merge, migration 0024 on top).
- Migration 0023 applied (date, backup file name): 2026-11-09 ~10:45 UTC, backup
  `hyperion-pre-console-metadata.sql.gz` (102,002,581 bytes, sha256 `2e0f38ed...8888`).
- Catalog version before / after the real run: 646 / 647 (the same day's `playstation-catalog` run had moved it 645 -> 646).
  `refresh-index` ran afterwards.
- Owner projection before the run (the probe in the runbook), measured with the metadata map stubbed empty in process
  (nothing written; same code and catalog otherwise): `joined` 124, `native` 79, `native_tagless` 77,
  `xbox_matched_by_name` 42, `xbox_matched_by_igdb` 0, `xbox_tagged_native` 0, `xbox_untagged_native` 77.
  This matches the 77-of-79 recorded before the run.

## 2. Command report

`console-metadata --dry-run` first, then the real run. Paste the full report (one line per
title: family, provider name, resolution, basis, IGDB name, IGDB URL, tags) and the JSON
summary.

The dry run (2026-11-09 14:36-14:38 UTC) and the real run (14:39-14:41 UTC) returned identical lines for all 122
titles. Summary JSON of the real run: `{"aliased": 19, "ambiguous": 1, "asked": 122, "changed": 122, "considered": 122,
"dry_run": false, "elapsed_s": 98.07, "matched": 79, "no_match": 23, "version_bumped": true}`. 46 PlayStation titles
(plus one more PlayStation title whose name carries a stray line break, no_match) and 75 Xbox titles. The one-line-per-title
report holds provider game names from the owner's history; it is not pasted here.

| | Titles |
| --- | --- |
| Considered | 122 |
| Matched by IGDB name | 71 |
| Matched by IGDB alternative name | 8 (GTA IV, KOF XIII, Marvel vs. Capcom 3, Pac-Man CE DX, PES 2009, Tekken Tag 2, Transformers 2, Transformers: WFC) |
| Aliased (reviewed alias confirmed) | 19 (all Xbox) |
| Joined to a Steam row (probe `xbox_matched_by_igdb`) | 9 |
| Ambiguous | 1 (RESIDENT EVIL 2: the 1998 original and the 2019 remake share a name) |
| No match | 23 (14 PlayStation, 9 Xbox) |

Stored: `playstation` matched 32 / ambiguous 1 / no_match 14; `xbox` matched 47 / aliased 19 / no_match 9.

## 3. Probe after the run

`native_tagless` before and after (expected: from 77 to the handful IGDB cannot identify): **77 -> 9.**

| Measure | Before | After |
| --- | --- | --- |
| `joined` | 124 | 132 |
| `native` | 79 | 70 |
| `native_tagless` | 77 | 9 |
| `xbox_matched_by_name` | 42 | 42 |
| `xbox_matched_by_igdb` | 0 | 9 |
| `xbox_tagged_native` | 0 | 59 |
| `xbox_untagged_native` | 77 | 9 |
| uncertain app ids | 2 | 5 |

The 9 left are exactly the Xbox titles IGDB did not identify (the 9 Xbox `no_match` rows: abbreviated dashboard names
and non-game apps such as Halo Waypoint and a beta). PSN decisions are unchanged (50 exact_title, 42 reviewed_release,
6 edition_alias, 4 uncertain_release natives, 10 media): this owner's PSN titles already joined by name.

## 4. `backend/scripts/preview_runs.py` before and after

Rollback-only, snapshot built in session (recipe: CLAUDE.md "Analysis loop"), platform `all`, 12 picks per run (a run
issues at most 12 per pool). "Before" is the same code and catalog read with the console metadata map stubbed empty in a
scratchpad copy of the script (no database write); "after" is the unmodified script on the live data, catalog version 647.
Policy `evidence-v1.7.4-anchor-without-self`, builder `evidence-v1.5.5-playstation-igdb-catalog`.

Anchors before, identical for all six runs: `1980s(272)`, `open_world_rpg(41)`, `traditional_2d_fighter(38)`,
`action_rpg(32)`, `4x(5)`, `Third Person(72)`, `Fighting(46)`, `Story Rich(95)`, `Open World(61)`, `recent 2.5D(4)`.
Anchors after, identical for all six runs: `1980s(270)`, `traditional_2d_fighter(45)`, `open_world_rpg(43)`,
`action_rpg(33)`, `crpg(14)`, `Third Person(103)`, `Fighting(61)`, `Story Rich(97)`, `Action(211)`, `recent 2.5D(4)`.

| Mode / scope | Candidates before / after | Same picks (of 12) | Picks that left | Picks that entered |
| --- | --- | --- | --- | --- |
| similar / library | 175 / 179 | 11 | Sid Meier's Civilization VI | DEATH STRANDING DIRECTOR'S CUT |
| similar / discovery | 205 / 204 | 7 | Sid Meier's Civilization IV, Mortal Shell, Final Vendetta, Monster Hunter Wilds, GUILTY GEAR | Potentia, FINAL FANTASY XV WINDOWS EDITION, Divinity: Original Sin - Enhanced Edition, Resident Evil 3, STRANGER OF PARADISE FINAL FANTASY ORIGIN |
| playstyle / library | 175 / 179 | 11 | Horizon Zero Dawn Complete Edition | Devil May Cry 4 Special Edition |
| playstyle / discovery | 204 / 202 | 7 | Darksiders III, Risen 2: Dark Waters, Kingdoms of Amalur: Re-Reckoning, Sacred 2 Gold, Middle-earth: Shadow of War | Darksiders II Deathinitive Edition, FINAL FANTASY XVI, Call of Duty: Modern Warfare II, BIOMUTANT, Avowed |
| mood / library | 175 / 179 | 12 | none | none |
| mood / discovery | 205 / 203 | 12 | none | none |

(Same-pick counts ignore rank; small rank shuffles happen inside the 11 or 12 that stayed.)

## 5. Reading

Which anchors and picks only console play explains (shooters, the Xbox 360 fighting-game run,
Fable and Mass Effect RPGs), and whether the Steam-supported anchors were displaced. Plain
words; nothing is calibration or efficacy.

- Console play now counts: the 68 Xbox titles that gained tags (59 tagged natives and 9 joined to a Steam row) add a broad
  `Action(211)` anchor and a new `crpg(14)` anchor, lift `Fighting` 46 -> 61 and `Third Person` 72 -> 103, and add
  support to `traditional_2d_fighter` 38 -> 45 and `open_world_rpg` 41 -> 43. The `crpg` anchor is where the Xbox 360 Fable,
  Mass Effect, Dragon Age run lands; the Halo/Gears/Call of Duty run is what `Action` and `Third Person` now carry
  (my reading of the titles involved; the anchors print tags, not titles).
- Displaced: the `4x(5)` anchor (the owner's Civilization titles, added in analysis-loop iteration 4) and `Open World(61)` left the
  ten shown anchors, and the two Civilization picks (VI in similar / library, IV in similar / discovery) dropped out of the top 12.
  This is a direct effect of the new anchors taking two of the ten slots. Worth a look if strategy should keep a slot.
- Discovery picks changed most (7 of 12 stay in similar and playstyle; mood is unchanged): more console-flavoured action and
  RPG picks (Resident Evil 3, Divinity: Original Sin, Avowed, Call of Duty: Modern Warfare II, BIOMUTANT). Library picks barely move
  (11 of 12). Mood is unchanged in both scopes: its anchors are the fighting-game run the Steam side already supported.
- No fabricated support: every new anchor traces to a cited IGDB tag on a cited record (provenance rows) or a Steam join.

## 6. Wrong identities found

Every identity that is not the game the owner played (provider name, IGDB name and URL, what
was changed: alias removed, alias corrected, rule tightened). A wrong identity is fixed before
the alias list is kept.

All 122 lines were read before the real run; I found no identity that is not the game the owner played, so nothing
was changed. Judgement items for the reviewer:

- *Crash Bandicoot*, *Crash Bandicoot 2: Cortex Strikes Back*, *Crash Bandicoot: Warped* (PSN) matched the original games'
  IGDB records, while the history is most likely the N. Sane Trilogy's three trophy lists. Exact-name acceptance and the tags are
  right, but it is an edition boundary (originals vs remake).
- *DEATH STRANDING DIRECTOR'S CUT* matched IGDB's "Death Stranding: Director's Cut" record (an accepted expanded game).
- *Halo Waypoint*, *Destiny Beta*, *Halo 5: Forge* and the five trophy-suffixed PlayStation sets ("... Trophy", "... Trophies")
  stayed `no_match`: not games, betas or trophy-only names. Correct to leave native.
- *RESIDENT EVIL 2* is `ambiguous`, by design (two IGDB games share the key; nothing breaks the tie).
- *Uncharted: The Lost Legacy*, *NieR:Automata*, *Call of Duty Modern Warfare* (2019) are `no_match`; the exact-key rule found
  no single accepted candidate. They could be revisited through the alias file, one reviewed alias each.

## 7. Refresh after PR #33 (IGDB standalone expansions, game_type 4), 2026-11-09 23:09-23:13 UTC

Deployed `3fc7a654eb12...` (no migration; backup `hyperion-pre-standalone-expansions.sql.gz`, 156,756,535 bytes, sha256
`0d977c9d...bea81`). `console-metadata --refresh --dry-run` (23:09-23:11, read-only) and the real run (23:11:41-23:13:30, exit 0,
`version_bumped` true, catalog version 854 -> 855) returned identical lines. Every title was asked again (`asked` 122); `changed` 2:

- PlayStation *Uncharted: The Lost Legacy*: `no_match` -> `matched` (basis `igdb_name`, IGDB "Uncharted: The Lost Legacy", a standalone
  expansion). Correct identity.
- Xbox *DEADRISING2:CASE WEST*: `no_match` -> `aliased` (basis `reviewed_alias`, IGDB "Dead Rising 2: Case West", a standalone expansion).
  Correct identity.

The other 120 lines are unchanged from the 2026-11-09 14:39 real run; no wrong identity found.

| Family | Before (matched / aliased / ambiguous / no_match) | After |
| --- | --- | --- |
| playstation | 32 / - / 1 / 14 | 33 / - / 1 / 13 |
| xbox | 47 / 19 / - / 9 | 47 / 20 / - / 8 |
| total | 79 / 19 / 1 / 23 | 80 / 20 / 1 / 21 |

Owner projection after (counts only): `joined` 132, `native` 70, `native_tagless` 8 (was 9), `xbox_matched_by_name` 42, `xbox_matched_by_igdb` 9,
`xbox_tagged_native` 60 (was 59), `xbox_untagged_native` 8 (was 9), uncertain app ids 5. PSN joins are unchanged in number (98); one record's
basis moved from `exact_title` to `edition_alias` (50/6 -> 49/7). The 21 titles still unresolved are the trophy-suffixed sets, apps, betas and
names the exact-key rule cannot tie to one accepted game.
