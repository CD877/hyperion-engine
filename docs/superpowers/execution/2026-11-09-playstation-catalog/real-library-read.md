# PlayStation catalog expansion: real-library read (2026-11-09)

Operator-filled after the real run. Status: **filled 2026-11-09 by the operator: setup, dry runs at three floors,
real run at floor 10, `console-metadata` run, aggregate probe, before and after previews.** The builder had no
IGDB credentials, so every number below comes from the live stack, not from tests. Uncommitted.
Spec: `docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md` (section 6).
Runbook: `docs/runbooks/playstation-igdb-catalog.md`.

Before filling anything, redact: no secrets, tokens, account ids or Steam ids. Game names, IGDB
names and IGDB URLs are public metadata and may appear.

## 1. Setup

- Source revision / image deployed: `190f2285a86af498649bbc05bed524da8c7b703b` (PR #30 merge);
  backend `sha256:6e575bc17b74…` (api + worker), web `sha256:9473aa2c25ef…`; smoke green, `/readyz` 200.
- Migration 0024 applied (date, backup file name): 2026-11-09 ~14:18 UTC; backup
  `hyperion-pre-playstation-catalog.sql.gz` (104,746,688 bytes, sha256 `a8989c5c…2b40`, `gzip -t` OK).
  Migration 0023 had been applied earlier the same day (df17106 deploy, backup
  `hyperion-pre-console-metadata.sql.gz`).
- Catalog version before / after the real run: 645 / 646 after `playstation-catalog --min-ratings 10`
  (2026-11-09 14:33-14:36 UTC), then 647 after `console-metadata` (14:39-14:41 UTC); `refresh-index` ran after both
  (IDF recomputed for 647: 451 distinct tags, 375 at the ceiling, 29,433 of 29,437 rows tagged).
- PlayStation-scope rows before (the live stack had 78 on 2026-11-09): **78** (live count after
  migration 0024, before any fill). `catalog_games` 29,131 rows (Steam `grow` batches 1-2 had added
  9,857 since the 19,274 at the start of the day); 41 native (negative-key) rows; `catalog_igdb_platforms` empty.

## 2. Dry runs at three floors

`playstation-catalog --dry-run --min-ratings N`, then the choice and why (the default is 10).

| Floor | Native published | on_steam | registry_owned | ambiguous | too_few_tags | key_collision | Steam flagged | shared_release | native_owned | not_on_playstation | no_match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 414 | 3,812 | 81 | 14 | 7 | 0 | 6,070 | 178 | 8 | 21,521 | 1,274 |
| 10 | 306 | 2,910 | 66 | 11 | 2 | 0 | 6,073 | 178 | 5 | 21,521 | 1,274 |
| 20 | 205 | 1,955 | 59 | 8 | 1 | 0 | 6,073 | 178 | 5 | 21,521 | 1,274 |

Also per floor, native `edition` skips: 69 / 31 / 12. Steam `registry_owned`: 2 at every floor.
`key_collision` is not printed (0). Dry runs 2026-11-09 14:20-14:28 UTC on `190f228`, ~2.5 min each, exit 0,
no warnings or errors, nothing written (`bumped: false`). 29,053 Steam rows checked per run (29,131 rows minus the
78 registry-owned PlayStation rows). Choice: floor 10 (the default), because none of the red-flag tests
tripped: no error, `shared_release` 178 of 29,053 checked (0.6%), native `ambiguous` 11 (3.5% of 317 asked),
no Steam row `ambiguous`.

Lines read before the real run (anything odd, e.g. a name listed `ambiguous` that is not):

Read every one of the 306 floor-10 native names (the command prints 25 per resolution, so the dry run was
repeated read-only with the example cap raised in a scratchpad launcher; the repository was not edited):

- All 306 are games. Two are borderline "experiences" IGDB files as games: *The Matrix: Awakens - An Unreal
  Engine 5 Experience* (a free tech demo) and *Kid A Mnesia Exhibition* (an interactive art piece). Live-service
  titles (Fortnite, Valorant, Roblox, Genshin Impact, XDefiant) are present.
- Native `ambiguous` (11), kept out as the command found each name shared with another PS4/PS5 game (not
  independently verified here): *Jak and Daxter: The Precursor Legacy*, *Indigo Prophecy*, *War of the
  Monsters*, *TwinBee*, *Overwatch*, *Ratchet & Clank*, *P.T.* (a playable teaser, so correctly not published),
  *Siren*, *Everybody's Golf*, *MediEvil*, *Sonic Generations*.
- Flagged examples (first 25 plus a check of nine odd-looking ones against IGDB itself): IGDB lists PS4 (48) for
  Stubbs the Zombie, Alien Shooter, Arcania: Gothic 4, Puzzle Quest: Challenge of the Warlords, Oddworld:
  Stranger's Wrath HD, Prototype, S.T.A.L.K.E.R.: Shadow of Chernobyl, Max Payne (PS4 original) and Red Faction,
  so the labels follow IGDB. Many older ones are PS1/PS2 "classics" re-released on the PS4 store, which IGDB
  models as PS4: the citation supports "IGDB lists PS4", not "native PS4 port".
- Same-game pairs that will both sit in the PlayStation scope, by my own name-overlap check against the 78
  registry rows and the Steam rows flagged in the same run: **one genuine registry pair**, native *Ghost of
  Tsushima* next to the registry row *Ghost of Tsushima Director's Cut* (the registry entry carries no
  alias for the base title, so `registry_owned` does not catch it; the owner played the Director's Cut). The
  other overlaps are remasters/ports IGDB lists as separate games and the design keeps distinct (*Days Gone
  Remastered* / flagged *Days Gone*, *The Witcher 3: Wild Hunt Remastered*, *Metro Exodus: Enhanced Edition*,
  *Skyrim Anniversary Edition*, *Dark Souls* / flagged *DARK SOULS: REMASTERED*, ...); a played edition may
  still surface as a discovery pick under its sibling.

## 3. After the real run

Aggregate probe (runbook): PlayStation-scope rows, flagged Steam rows, native rows, withdrawn
rows, by-resolution counts. Then the owner's PSN/Xbox titles newly joined (the projection probe in
`docs/runbooks/console-title-metadata.md`, before and after): `joined`, `native`,
`native_tagless`, PSN titles joined to native rows (`igdb_release` / `igdb_game`) and to flagged
Steam rows (`igdb_steam_release`), Xbox titles that made a native row uncertain.

Measured 2026-11-09 ~14:42 UTC, catalog version 647, counts only.

| Catalog side | Count |
| --- | --- |
| PlayStation-scope rows (before 78) | 6,457 = 78 registry + 6,073 flagged Steam + 306 native |
| `catalog_igdb_platforms` | 29,359 rows (6,379 of them carry a label in scope): `steam_flag` flagged 6,073, native_owned 5, no_match 1,274, not_on_playstation 21,521, registry_owned 2, shared_release 178; `igdb_native` published 306, withdrawn 0 |
| IGDB-native rows ready / withdrawn | 306 / 0 |
| `console_title_metadata` rows | 122: playstation matched 32, ambiguous 1, no_match 14; xbox matched 47, aliased 19, no_match 9 |
| `catalog_games` | 29,437 (29,131 before the PlayStation run); 19,574 with a vector (the 9,857 `grow` rows are not embedded yet) |
| `assign-identities --check` | 29,437 rows, all with an identity, 0 without a release |

Owner's projection (read-only, `load_connected_projection`):

| Measure | Value |
| --- | --- |
| joined history games / native sources / native without tags | 132 / 70 / 9 |
| Xbox titles: joined by name / joined by a cited IGDB Steam release / native with cited tags / native without tags | 42 / 9 / 59 / 9 (**native without tags was 77 before `console-metadata`**) |
| uncertain app ids | 5 |
| PSN joined records by target row | flagged Steam row 42 (exact_title 37, edition_alias 5), IGDB-native row 8 (exact_title), registry row 43 (reviewed_release 42, exact_title 1), unflagged Steam row 5 |
| PSN records joined through `igdb_release` / `igdb_game` / `igdb_steam_release` | 0 / 0 / 0: the new native and flagged rows carry the PSN titles' own names, so the exact-title join gets there first; the IGDB fallback is for names that differ |
| PSN records still native | 4 (`uncertain_release`) |
| Joined history games sitting on a row in the PlayStation scope | 98 of 132 (54 flagged Steam rows, 6 IGDB-native, 38 registry) |

Every label in the scope has a citation: the 78 registry rows are hand-reviewed; each of the other 6,379 has its
`catalog_igdb_platforms` row with the IGDB record.

## 4. `backend/scripts/preview_runs.py` before and after

Rollback-only, snapshot built in session (recipe: CLAUDE.md "Analysis loop"), platform
`playstation`. Per mode (`similar`, `playstyle`, `mood`) and scope (`library`, `discovery`):

Read 2026-11-09 (~14:19 UTC) on `190f228`, policy `evidence-v1.7.4-anchor-without-self`, builder
`evidence-v1.5.5-playstation-igdb-catalog`, platform `playstation`, owner's account, rollback-only
(nothing saved). `preview_runs.py` has no platform option and the repository was not edited: the run used a
scratchpad copy that differs only in `RunContext(platform="playstation")`. A run issues at most 12 items per
pool, so each read below lists 12 picks, not 20.

| Mode / scope | Candidates before | Candidates after | Top picks before | Top picks after |
| --- | --- | --- | --- | --- |
| similar / library | 40 (recent 40/40, compatible 25/40, familiar 40/140, backlog 40/80) | 137 (recent 40/40, compatible 40/40, familiar 137/140, backlog 80/80) | 12 (section 5a) | 12 (section 5b) |
| similar / discovery | 36 (recent 36/40, compatible 19/40, familiar 36/140, explore 20/20) | 206 (recent 40/40, compatible 40/40, familiar 140/140, explore 20/20) | 12 (section 5a) | 12 (section 5b) |
| playstyle / library | 40 (same coverage as similar / library) | 137 (same coverage) | 12 (section 5a) | 12 (section 5b) |
| playstyle / discovery | 36 (same coverage as similar / discovery) | 206 (same coverage) | 12 (section 5a) | 12 (section 5b) |
| mood / library | 40 (same coverage as similar / library) | 137 (same coverage) | 12 (section 5a) | 12 (section 5b) |
| mood / discovery | 36 (same coverage as similar / discovery) | 203 (same coverage) | 12 (section 5a) | 12 (section 5b) |

Notes empty on all twelve reads (before and after); every pick `[supported]`. After-read 2026-11-09 ~14:45 UTC,
catalog version 647, same scratchpad script and policy/builder as the before-read. Retrieval coverage is now full
in every channel; before, the PlayStation pool was thin enough that library had 40 candidates and discovery 36.

## 5a. Before the fill (2026-11-09): picks per run, in rank order

Library scope picks are all in the `owned` pool (owned on a connected platform); discovery picks are all
`unowned`. Only 78 rows carry a PlayStation label today (the hand-reviewed registry rows, per the design
spec; the live count is 78), so every pick below is one of those 78.

- similar / library: Street Fighter 6; Monster Hunter: World; Ghost of Tsushima DIRECTOR'S CUT; FINAL FANTASY VII REBIRTH; God of War; TEKKEN 8; GreedFall; ELDEN RING; Mortal Kombat 1; Resident Evil Revelations 2; Cyberpunk 2077; Red Dead Redemption 2
- similar / discovery: DARK SOULS III; FINAL FANTASY XVI; Monster Hunter Wilds; Lies of P; Clair Obscur: Expedition 33; Black Myth: Wukong; Returnal; The Last of Us Part I; Sackboy: A Big Adventure; Persona 3 Reload; ARMORED CORE VI FIRES OF RUBICON; Ratchet & Clank: Rift Apart
- playstyle / library: Sekiro: Shadows Die Twice - GOTY Edition; Red Dead Redemption 2; GreedFall; God of War Ragnarök; Resident Evil Revelations 2; Ghost of Tsushima DIRECTOR'S CUT; Cyberpunk 2077; God of War; FINAL FANTASY VII REBIRTH; Marvel's Spider-Man: Miles Morales; ELDEN RING; Mortal Kombat 1
- playstyle / discovery: DARK SOULS III; FINAL FANTASY XVI; Monster Hunter Wilds; Ratchet & Clank: Rift Apart; Black Myth: Wukong; The Last of Us Part I; Lies of P; Clair Obscur: Expedition 33; DRAGON BALL: Sparking! ZERO; ARMORED CORE VI FIRES OF RUBICON; Returnal; Gravity Rush 2
- mood / library: TEKKEN 8; Mortal Kombat 1; UNDER NIGHT IN-BIRTH Exe:Late[st]; Marvel's Spider-Man: Miles Morales; Street Fighter 6; FINAL FANTASY VII REBIRTH; Guilty Gear Xrd -Revelator-; Tekken 6; Monster Hunter: World; Cyberpunk 2077; Ghost of Tsushima DIRECTOR'S CUT; God of War
- mood / discovery: FINAL FANTASY XVI; DRAGON BALL: Sparking! ZERO; Sackboy: A Big Adventure; ARMORED CORE VI FIRES OF RUBICON; Monster Hunter Wilds; Persona 5 Royal; Black Myth: Wukong; Ratchet & Clank: Rift Apart; Metaphor: ReFantazio; Lies of P; Persona 3 Reload; DARK SOULS III

Each pick's reason cites owned Steam/PSN titles by name (e.g. "Souls-like: DARK SOULS ..."); none cites a native
IGDB row, because none exists in the PlayStation scope yet.

## 5b. After the fill (2026-11-09 ~14:45 UTC): picks per run, in rank order

Tag after each name: F = Steam row flagged PS4/PS5 from a cited IGDB record, R = reviewed registry row, N = IGDB-native row. Library picks are all `owned`, discovery picks all `unowned`.

- similar / library: Street Fighter V [F]; Monster Hunter: World [R]; BlazBlue Centralfiction [F]; Resident Evil 2 [F]; Street Fighter 6 [R]; FINAL FANTASY VII REBIRTH [R]; Ultra Street Fighter IV [F]; God of War [R]; DEATH STRANDING DIRECTOR'S CUT [F]; DRAGON BALL FighterZ [F]; TEKKEN 7 [F]; Shadow of the Tomb Raider: Definitive Edition [F]
- similar / discovery: Steelrising [F]; GUILTY GEAR [F]; JUMP FORCE [F]; STRANGER OF PARADISE FINAL FANTASY ORIGIN [F]; Divinity: Original Sin - Enhanced Edition [F]; Avowed [F]; Resident Evil 3 [F]; Final Vendetta [F]; Monster Hunter Wilds [R]; Samurai GUNN 2 [F]; DARK SOULS III [R]; MELTY BLOOD: TYPE LUMINA [F]
- playstyle / library: Shadow of the Tomb Raider: Definitive Edition [F]; DRAGON BALL Z: KAKAROT [F]; The Elder Scrolls V: Skyrim Special Edition [F]; Resident Evil 0 [F]; Sekiro: Shadows Die Twice - GOTY Edition [R]; Red Dead Redemption 2 [R]; Mortal Kombat X [F]; Devil May Cry 4 Special Edition [F]; TEKKEN 7 [F]; STAR WARS Jedi: Survivor [F]; Life is Strange: Before the Storm [F]; Resident Evil Revelations [F]
- playstyle / discovery: Resident Evil 3 [F]; Kingdoms of Amalur: Re-Reckoning [F]; CONTROL Ultimate Edition [F]; Darksiders III [F]; DARK SOULS III [R]; Vampyr [F]; FINAL FANTASY XVI [R]; Darksiders II Deathinitive Edition [F]; KILL la KILL -IF [F]; Tormented Souls [F]; Genshin Impact [N]; Lost in Random [F]
- mood / library: Ultra Street Fighter IV [F]; Marvel vs. Capcom: Infinite [F]; Street Fighter V [F]; TEKKEN 7 [F]; DRAGON BALL FighterZ [F]; Injustice 2 [F]; BlazBlue: Cross Tag Battle [F]; FATAL FURY: City of the Wolves [F]; BlazBlue Centralfiction [F]; TEKKEN 8 [R]; THE KING OF FIGHTERS XV [F]; Mortal Kombat 1 [R]
- mood / discovery: JUMP FORCE [F]; Samurai GUNN 2 [F]; FIGHTING EX LAYER [F]; GUILTY GEAR [F]; Fantasy Strike [F]; DEAD OR ALIVE 5 Last Round: Core Fighters [F]; UNDER NIGHT IN-BIRTH II Sys:Celes [F]; Final Vendetta [F]; GigaBash [F]; CHAOS CODE -NEW SIGN OF CATASTROPHE- [F]; Blade Strangers [F]; MELTY BLOOD: TYPE LUMINA [F]

Across the 72 picks: F 59, R 12, N 1, unresolved 0. The one IGDB-native pick is Genshin Impact (playstyle / discovery); native rows rank on thinner evidence (unweighted IGDB tags), as the spec expected.

## 5. Dated top-20 factual inspection

Date of the read: 2026-11-09 (~14:45 UTC), catalog version 647.

For the PlayStation-scope **library** and **discovery** runs after the real run, each of the top 20
picks with: whether it is a flagged Steam row or a native row, the cited IGDB platform/tag source,
whether the owner played it on any connected platform (a played game must never be a discovery
pick), and whether any platform label or tag lacks a stored citation. Plain words; nothing here is
calibration or efficacy.

A run issues at most 12 items per pool, so the inspection covers all 72 issued picks (6 runs x 12; 29 distinct
library picks, 29 distinct discovery picks) rather than 20 per scope. Per-pick listing with its row class is section 5b.

| Question | Answer for the 72 picks |
| --- | --- |
| Steam row / registry row / native row | 59 flagged Steam rows (F), 12 reviewed registry rows (R), 1 IGDB-native row (N: Genshin Impact, playstyle / discovery) |
| Platform label cited? | Yes for all 72: each F/N pick has its `catalog_igdb_platforms` row (IGDB record id, URL, platforms); each R pick is a hand-reviewed registry row |
| Tag cited? | Steam tags (F, R) are SteamSpy's voted tags as before; the N pick's tags come from `igdb-tags-v1` with the IGDB fields kept in provenance |
| Played on a connected platform? | All library picks are in the `owned` pool and all discovery picks in the `unowned` pool, i.e. not in the account's membership or uncertain set. I did not check play history for each pick independently of that pool rule |
| Reason cites | Owned titles by name, in the card's own form (for example "Fighting: Ultra Street Fighter IV, ..."). The cited names I read are all Steam titles; I did not check every cited id against the native set |
| Strength | Every pick `[supported]`; scores are internal and are not read as calibration |

Observations on the picks (plain words): the fighting-game and souls-like anchors now draw on many more PS4/PS5-labelled
Steam rows, so library runs fill 137 candidates (40 before) and discovery 203-206 (36 before). Discovery picks lean on Steam
rows flagged from IGDB: for example indie fighters and action RPGs the owner does not have. Native IGDB rows barely reach a
top 12 (1 of 72), consistent with their thinner, unweighted tags.

## 6. Wrong labels or joins found

Every label or join that is not supported (name, IGDB name and URL, which resolution or join basis
produced it, what was changed). A wrong one is fixed in the rules, not tuned around.

None of the 72 issued picks carries a label or join I could show to be unsupported. Findings to weigh, all unchanged
(nothing was edited or tuned by the operator):

1. **Ghost of Tsushima pair (checked after the run).** The native base-game row *Ghost of Tsushima* (`playstation:igdb-75235`,
   PS4/PS5) coexists with the registry row *Ghost of Tsushima DIRECTOR'S CUT* (positive Steam id, PC/PS4/PS5). The owner's PSN
   record "Ghost of Tsushima" now joins the **native** row by exact title (before the fill it landed on the registry row, which is
   why that row was an `owned` pick in the before-read). The registry row is therefore not in the owner's history, and it is in
   the discovery candidate set (all three modes) but ineligible in every run (reason not inspected) and never issued; it did not
   appear in any of the 72 picks. Same game, two rows, one owned by the other name: fixed in the rules by giving the registry
   entry an alias for the base title so `playstation-catalog` withdraws the native row as `registry_owned` (a code change; not
   done here).
2. **Two non-game "experiences" published as native rows**: *The Matrix: Awakens - An Unreal Engine 5 Experience* and *Kid A
   Mnesia Exhibition* (IGDB lists them as games). Neither appears in any pick.
3. **IGDB's PS4 label includes PS1/PS2 classics re-released on the PS4 store** (checked against IGDB for Stubbs the Zombie, Alien
   Shooter, Arcania, Puzzle Quest, Prototype, S.T.A.L.K.E.R.: Shadow of Chernobyl, Max Payne, Red Faction, Oddworld: Stranger's
   Wrath HD: all list PS4), so "on PS4 per IGDB" is not "native PS4 port" for the oldest flagged rows.
4. **Distinct sibling rows by design**: remasters/ports IGDB lists as separate games sit next to the flagged original (*Days
   Gone Remastered* / *Days Gone*, *The Witcher 3: Wild Hunt Remastered*, *Metro Exodus: Enhanced Edition*, *DARK SOULS:
   REMASTERED* / *Dark Souls*).
5. **No PSN record joined through `igdb_release` / `igdb_game` / `igdb_steam_release`.** The exact-title join reaches the new rows
   first; the fallback only matters where names differ. 8 PSN records joined a native row, 42 a flagged Steam row.
6. **Not done here, needed for the Steam rows `grow` adds next**: new Steam rows are neither flagged nor embedded until
   `playstation-catalog` (flags) and `embed` (vectors) run again after the grow batches.

## 7. After PR #31 (duplicate rules), the full Steam grow and the embed run (2026-11-09 19:06-19:10 UTC)

Deployed `90858facac3d...` (PR #31 merge; no migration, head 0024; backup `hyperion-pre-ps-duplicates.sql.gz`,
149,618,231 bytes, sha256 `227d5b90...73c4`). Before it, the Steam `grow` had added 20,148 rows (catalog 39,728) and `embed`
gave every row a vector (0 NULL). `playstation-catalog --dry-run --min-ratings 10` (19:02-19:04 UTC, read-only, exit 0) and
the real run (19:06:29-19:08:00 UTC, exit 0, `bumped` true, catalog version 769 -> 770, 798 rows changed) returned the same counts.

| Native pass | Count | Steam flag pass | Count |
| --- | --- | --- | --- |
| published | 288 (3 of them withdrawn by the flags pass in the same run) | checked | 10,305 |
| withdrawn | 18 | flagged | 771 |
| edition | 128 | not_on_playstation | 9,153 |
| on_steam | 2,841 | no_match | 349 |
| registry_owned | 56 | shared_release | 28 |
| ambiguous | 11 | native_owned | 1 |
| too_few_tags | 2 | withdrawn (native rows, found by the flags pass) | 3 |

The 10,305 are the 10,291 Steam rows grown after the first run, plus rows due again (5 `native_owned`, others). Of the 10,291
first-checked rows: 762 flagged, 9,153 not_on_playstation, 349 no_match, 27 shared_release. Three formerly `native_owned` Steam rows
were flagged once their native twin was withdrawn; one moved to shared_release.

Counts after the real run (counts only):

| Measure | Value |
| --- | --- |
| `catalog_games` / with a vector / NULL vectors | 39,728 / 39,728 / 0 |
| catalog version | 770 |
| PlayStation-scope rows (non-withdrawn, PS4 or PS5) | 7,201 (6,457 before this run) |
| flagged Steam rows | 6,838 (6,073 before) |
| native rows published (ready) / withdrawn | 285 / 21 |
| `catalog_igdb_platforms` rows | 39,650: steam_flag flagged 6,838, not_on_playstation 30,674, no_match 1,623, shared_release 206, native_owned 1, registry_owned 2; igdb_native published 285, withdrawn 21 |

Withdrawn native rows (21), with the stored `withdrawn_reason`; each keeps its row, key, vector and identities and has lost its
PS4/PS5 labels (`platforms` is empty, `metadata_status = 'withdrawn'`):

- `ambiguous` (14, an edition of another game under the new rules): Absolute Drift: Zen Edition; Catherine: Full Body; Mobile Suit Gundam:
  Extreme vs. Maxiboost - On; Naruto Shippuden: Ultimate Ninja Storm 4 - Road to Boruto; Ninja Gaiden Sigma; Resident Evil Code: Veronica X;
  Street Fighter V: Arcade Edition; Street Fighter V: Champion Edition; The Binding of Isaac: Afterbirth+; The Binding of Isaac: Repentance;
  The Elder Scrolls V: Skyrim - Anniversary Edition; The King of Fighters '98: Ultimate Match; Unmechanical: Extended Edition; World of Final
  Fantasy: Maxima.
- `now_on_steam` (6): Disney Infinity 3.0; Ghost of Tsushima; Godfall; Tetris Effect; The Last Door; Virtua Fighter 5: Ultimate Showdown.
- `registry_owned` (1): Sonic the Hedgehog.

Reading: the Steam-sibling cases (Street Fighter V editions, Binding of Isaac expansions, Skyrim Anniversary Edition, KOF '98 UM, World of
Final Fantasy, Tetris Effect, Disney Infinity, Godfall, The Last Door) are true duplicates of a row that is already in the scope. Catherine:
Full Body, Ninja Gaiden Sigma, Gundam Extreme vs. Maxiboost On, Naruto Storm 4 Road to Boruto, Resident Evil Code: Veronica X, Absolute Drift:
Zen Edition, Unmechanical: Extended Edition and Virtua Fighter 5: Ultimate Showdown look like PS-only games whose parent is not on PS4/PS5, so no
PS-scope row remains for them. The coordinator is fixing that rule separately; a later run republishes a withdrawn row it decides `published`.

Ghost of Tsushima, rechecked: the native base row is now withdrawn (`now_on_steam`, not `registry_owned`), the owner's PSN record joins the
registry *Ghost of Tsushima DIRECTOR'S CUT* row again (basis `edition_alias`), and that row is an `owned` library pick (similar / library).
Finding 1 in section 6 is therefore resolved by PR #31.

PlayStation-scope reads after this run (rollback-only, same scratchpad script as sections 4-5, 12 picks per run):

| Mode / scope | Candidates now (after section 4's run) |
| --- | --- |
| similar / library | 141 (137) |
| similar / discovery | 211 (206) |
| playstyle / library | 141 (137) |
| playstyle / discovery | 213 (206) |
| mood / library | 141 (137) |
| mood / discovery | 212 (203) |

Coverage is full in every channel (recent 40/40, compatible 40/40, familiar 140/140, backlog 80/80 or explore 20/20); notes are empty; every
pick `[supported]`. Picks, in rank order, tag F = flagged Steam row, R = reviewed registry row, N = IGDB-native row:

- similar / library: Street Fighter V [F]; Monster Hunter: World [R]; BlazBlue Centralfiction [F]; Resident Evil 2 [F]; Ghost of Tsushima DIRECTOR'S CUT [R]; Street Fighter 6 [R]; FINAL FANTASY VII REBIRTH [R]; Ultra Street Fighter IV [F]; God of War [R]; DRAGON BALL FighterZ [F]; TEKKEN 7 [F]; Shadow of the Tomb Raider: Definitive Edition [F]
- similar / discovery: Steelrising [F]; GUILTY GEAR [F]; JUMP FORCE [F]; STRANGER OF PARADISE FINAL FANTASY ORIGIN [F]; Divinity: Original Sin - Enhanced Edition [F]; Avowed [F]; Resident Evil 3 [F]; Final Vendetta [F]; Samurai GUNN 2 [F]; Ashen [F]; DARK SOULS III [R]; MELTY BLOOD: TYPE LUMINA [F]
- playstyle / library: Shadow of the Tomb Raider: Definitive Edition [F]; DRAGON BALL Z: KAKAROT [F]; The Elder Scrolls V: Skyrim Special Edition [F]; Resident Evil 0 [F]; Sekiro: Shadows Die Twice - GOTY Edition [R]; Red Dead Redemption 2 [R]; Mortal Kombat X [F]; Devil May Cry 4 Special Edition [F]; TEKKEN 7 [F]; STAR WARS Jedi: Survivor [F]; Life is Strange: Before the Storm [F]; Resident Evil Revelations [F]
- playstyle / discovery: Resident Evil 3 [F]; Bound By Flame [F]; CONTROL Ultimate Edition [F]; Kingdoms of Amalur: Re-Reckoning [F]; Darksiders III [F]; Fallout 4 [F]; DARK SOULS III [R]; RESEQUENCED [F]; Vampyr [F]; Middle-earth: Shadow of War [F]; Darksiders II Deathinitive Edition [F]; KILL la KILL -IF [F]
- mood / library: Injustice 2 [F]; BlazBlue: Cross Tag Battle [F]; Mortal Kombat 1 [R]; DRAGON BALL FighterZ [F]; Ultra Street Fighter IV [F]; Marvel vs. Capcom: Infinite [F]; FATAL FURY: City of the Wolves [F]; THE KING OF FIGHTERS XV [F]; TEKKEN 8 [R]; MARVEL Tōkon: Fighting Souls [F]; BlazBlue Centralfiction [F]; Street Fighter V [F]
- mood / discovery: Fantasy Strike [F]; Omen of Sorrow [F]; THE KING OF FIGHTERS XIII GLOBAL MATCH [F]; Knockout City [F]; Zero-G Gunfight [F]; Samurai GUNN 2 [F]; UNDER NIGHT IN-BIRTH II Sys:Celes [F]; AEW: Fight Forever [F]; Rage of the Dragons NEO [F]; Dissidia Final Fantasy NT [N]; Phantom Breaker: Battle Grounds Ultimate [F]; FIGHTING EX LAYER [F]

Across the 72 picks: F 60, R 11, N 1, unresolved 0.

The one native pick is Dissidia Final Fantasy NT (mood / discovery). All library picks are `owned`, all discovery picks `unowned`; no label
lacks a citation (each F or N pick has its provenance row, each R pick is hand-reviewed). Same limit as section 5: I did not check each
pick's play history beyond the pool rule.

## 8. HELD: `playstation-catalog --refresh` dry-run after PR #33 (2026-11-09 23:05-23:08 UTC)

Deployed `3fc7a654eb12...` (PR #33 merge). Read-only dry-run with `--refresh --min-ratings 10` (39,348 Steam rows re-asked, exit 0, no errors,
nothing written). **Not run for real**: the coordinator held it (decision: unflagging real PS4 games because an expanded game now shares a group with
its parent is a rule regression, to be corrected in code first). The stack stays as after section 7 of the earlier run: PlayStation-scope rows 7,208,
flagged Steam rows 6,838, native 292 ready / 15 withdrawn.

| Native pass | Dry-run (stored now) | Steam flag pass | Dry-run (stored now) |
| --- | --- | --- | --- |
| published | 295 (292) | flagged | 6,834 (6,838) |
| withdrawn | 1 | not_on_playstation | 30,681 (30,674) |
| edition | 46 | no_match | 1,505 (1,623) |
| on_steam | 2,941 | shared_release | 320 (206) |
| registry_owned | 65 | native_owned | 2 (1) |
| ambiguous | 12 | withdrawn (native rows, found by the flags pass) | 4 |
| too_few_tags | 2 | registry_owned | 2 |

What matched the expectations: the *Marvel's Spider-Man: Miles Morales - Launch Edition* native row is withdrawn; newly published natives are *Uncharted:
The Lost Legacy*, *Dynasty Warriors 8: Xtreme Legends*, *Grand Theft Auto Online* and *Ghost of Tsushima: Legends*; 40 Steam rows newly flagged, including
*Dishonored: Death of the Outsider*, *Wolfenstein: The Old Blood*, *Bully: Scholarship Edition*, *Subnautica: Below Zero*, *Red Dead Online*, *Shovel Knight:
Specter of Torment*; *Infamous: First Light* stays `registry_owned`.

What did not: **44 already-flagged Steam rows would change `flagged` -> `shared_release`** (two or more catalog Steam rows now resolve to one IGDB game, so none
is flagged), including *Devil May Cry 4 Special Edition*, *DARK SOULS II: Scholar of the First Sin*, *Divinity: Original Sin - Enhanced Edition*, *Dead Rising 2* and
*Off the Record*, *Observer: System Redux*, both *DRAGON QUEST XI* rows, *Granblue Fantasy Versus* and *Rising*, *Strike Suit Zero* and its Director's Cut, *THE KING
OF FIGHTERS XIII GLOBAL MATCH*. Net flagged -4 (40 new, 44 lost). Four native rows (*Bully*, *No Straight Roads*, *Disgaea 5: Alliance of Vengeance*, *Devil May Cry 3:
Dante's Awakening*) are withdrawn because their Steam editions become the flagged row (the game stays in scope). Other transitions: 88 `no_match` ->
`not_on_playstation`, 72 `not_on_playstation` -> `shared_release`, 30 `no_match` -> `flagged`, 9 `not_on_playstation` -> `flagged`, 1 `shared_release` -> `flagged`,
1 `shared_release` -> `native_owned`. Full name lists: `ps-refresh-dry-run-3fc7a65.md` in the shared notes folder.

## 9. 2026-11-10, 2cbcbaf refresh (PR #34: the flag pass groups a release only by its version parent)

Deployed `2cbcbafcc498...` (PR #34 merge; no migration, head 0024; backup `hyperion-pre-playstation-flag-grouping.sql.gz`, 159,132,306 bytes, sha256
`857d7be5...af52`, `gzip -t` OK, taken while the images built). Swap 28 s (14:20:20-14:20:48 UTC), `private-smoke` PASS, `/readyz` 200, web 200, all three
containers carry revision `2cbcbaf`. Dry-run `playstation-catalog --refresh --dry-run --min-ratings 10` 14:21:23-14:24:22 UTC (read-only, exit 0, 206 IGDB
requests all 200, no errors). The real run, same command without `--dry-run`, 14:25:34-14:28:33 UTC, exit 0, `bumped` true, 39 rows changed, returned the same counts
line for line. Catalog version 855 -> 856.

Gate from the coordinator (stop if any held): more than 3 rows losing a label; any of the 44 from section 8 still moving; more than 5 native rows withdrawn; newly
flagged under 10 or over 150; any error. Result: 0 labels lost; all 44 section-8 rows stay `flagged` (checked by name in the dry-run and again in the database after
the real run); 1 native row withdrawn; 33 newly flagged; no error. The real run therefore went ahead.

| Native pass (decided) | Count | Steam flag pass | Before -> after |
| --- | --- | --- | --- |
| published | 295 (292 stored) | flagged | 6,838 -> 6,871 |
| withdrawn | 1 | not_on_playstation | 30,674 -> 30,760 |
| edition | 46 | no_match | 1,623 -> 1,505 |
| on_steam | 2,941 | shared_release | 206 -> 204 |
| registry_owned | 65 | native_owned | 1 -> 2 |
| ambiguous | 12 | registry_owned | 2 -> 2 |
| too_few_tags | 2 | withdrawn (native rows, found by the flags pass) | 0 |

Steam-row transitions (rows whose name maps to one stored and one new resolution): no_match -> flagged 30; no_match -> not_on_playstation 85;
not_on_playstation -> shared_release 7; shared_release -> flagged 3; shared_release -> native_owned 1; shared_release -> not_on_playstation 5; 3 names that several
catalog rows share also changed.

**(a) Rows that lose a PlayStation label: none.** No Steam row goes from `flagged` to anything else, and no PlayStation-scope row is lost except the withdrawn native
row in (b). The 44 rows section 8 showed moving to `shared_release` (Devil May Cry 4 Special Edition, DARK SOULS II: Scholar of the First Sin, Divinity: Original Sin -
Enhanced Edition, Dead Rising 2 and Off the Record, Observer: System Redux, both DRAGON QUEST XI rows, Granblue Fantasy Versus and Rising, both Strike Suit Zero rows, THE
KING OF FIGHTERS XIII GLOBAL MATCH and the rest) all stay `flagged`. The four native rows the 3fc7a65 dry-run withdrew through the flags pass (Bully: Scholarship Edition,
No Straight Roads, Disgaea 5: Alliance of Vengeance, Devil May Cry 3: Dante's Awakening) stay published.

**(b) Native rows withdrawn: 1.** *Marvel's Spider-Man: Miles Morales - Launch Edition* (`withdrawn_reason` `ambiguous`: an edition of the reviewed Miles Morales
game, so no second PS-scope row). Withdrawn rows 15 -> 16 (ambiguous 8 -> 9, now_on_steam 6, registry_owned 1). The other 15 withdrawn rows are unchanged.

**(c) Newly published native rows: 4.** *Dynasty Warriors 8: Xtreme Legends*, *Ghost of Tsushima: Legends*, *Grand Theft Auto Online*, *Uncharted: The Lost Legacy*. Each got
its vector in the same run (catalog rows 39,729 -> 39,733, 0 NULL vectors).

**(d) Newly flagged Steam rows: 33** (30 from `no_match`, 3 from `shared_release`; the earlier forecast was about 40): ATOM RPG Trudograd; Assassin's Creed Freedom Cry;
DYNASTY WARRIORS 8 Empires; Destroy All Humans! - Clone Carnage; Discovery Tour by Assassin's Creed: Ancient Egypt; Dishonored: Death of the Outsider; Frogun Encore; Guns
of Icarus Alliance; King Arthur: Legion IX; Kinkoi: Golden Time; LOST ORBIT; LOST ORBIT: Terminal Velocity; METAL GEAR SOLID V: GROUND ZEROES; Raiden IV x MIKADO remix; Red
Dead Online; Resident Evil 7 Teaser: Beginning Hour; Saints Row: Gat out of Hell; Serious Sam: Siberian Mayhem; Shadow Tactics: Aiko's Choice; Shadowrun: Dragonfall -
Director's Cut; Shovel Knight Showdown; Shovel Knight: King of Cards; Shovel Knight: Specter of Torment; Squareboy vs Bullies: Arena Edition; Subnautica: Below Zero; Tannenberg;
The Awesome Adventures of Captain Spirit; The Sorrowvirus; Thronebreaker: The Witcher Tales; Tiny Tina's Assault on Dragon Keep: A Wonderlands One-shot Adventure; Vampire:
The Masquerade - Shadows of New York; Wolfenstein: The Old Blood; eFootball PES 2021 SEASON UPDATE. *Marvel's Spider-Man: Miles Morales* is not one of them: the
reviewed registry row is the PlayStation game, and its IGDB game is judged `on_steam` in the native pass.

Rows between `shared_release` and other resolutions: not_on_playstation -> shared_release (7): AbsentedAge: Squarebound; Axegend VR; Crucible Beta; Fortune Summoners; Herald: An
Interactive Period Drama - Book I & II; Jewel Match Solitaire; Time Carnage VR. shared_release -> native_owned (1): UNDER NIGHT IN-BIRTH Exe:Late[cl-r]. shared_release ->
not_on_playstation (5): Assembly Line 2; Assembly Line 2 Mobile Version; Enypnion; Enypnion Redreamed; The Narrator is a DICK : Longer, Harder, and Uncut.

Counts after the real run (counts only):

| Measure | Value |
| --- | --- |
| `catalog_games` / NULL vectors | 39,733 / 0 (4 new native rows, each embedded in the run) |
| catalog version | 856 (855 before) |
| PlayStation-scope rows (non-withdrawn, PS4 or PS5) | 7,244 (7,208 before: +33 flagged, +4 published, -1 withdrawn) |
| withdrawn rows | 16 (15 before) |
| `catalog_igdb_platforms` by origin/resolution | steam_flag: flagged 6,871, not_on_playstation 30,760, no_match 1,505, shared_release 204, native_owned 2, registry_owned 2; igdb_native: published 295, withdrawn 16 |
| `refresh-index` / `assign-identities --check` | IDF for 856 (451 distinct tags, 39,729 tagged rows); every row has an identity, 0 without a release |

`console-metadata --refresh` needs no rerun for this change: PR #34 touches only `playstation_igdb.py` and `console-metadata --refresh` already ran for real on `3fc7a65`
(2026-11-09 23:11:41-23:13:30 UTC, section 7 of the console-title-metadata read: PlayStation 33 matched / 1 ambiguous / 13 no_match, Xbox 47 matched / 20 aliased / 8 no_match).
Not re-measured here: the owner's PlayStation-scope picks (no real-library preview was requested for this run).
