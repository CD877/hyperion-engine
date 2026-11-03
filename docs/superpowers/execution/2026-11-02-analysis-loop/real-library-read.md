# Analysis loop, iteration 1: catalog IDF in ranking (2026-11-02)

Branch `claude/analysis-loop` (worktree `X:\Projects\Hyperion-worktrees\analysis-loop`), cut
from `codex/playstation-ingestion` at `558ab06`. Policy `evidence-v1.6-idf-fingerprint`.

## What the saved runs showed

Read through `recommendation_runs.repository.read_saved_content` on the owner's 88 saved runs
(latest per mode and scope, read-only, inside the private api container). The owner's
largest observed bucket is fighting games: over 3,000 hours across UMvC3, DBFZ, USF4, SF6, SFV,
MARVEL Tōkon, Tekken 7/8, BBTAG, MvC:I, MK11, KOF XIV, GG Strive. Yet:

- `playstyle/library` (2026-10-27 01:49) issued twelve picks with **no fighting game**;
  eleven of twelve reasons read "Shares action catalog tags or facets with played titles".
- `playstyle/discovery` (2026-10-30 15:07): twelve picks, eleven reasoned on "action", none a
  fighter.
- `similar/library` (2026-10-21) reached fighters only through anchor cosine (BlazBlue
  Centralfiction, Mortal Kombat X).

## Cause

`profile.service.get_profile_affinity` (the `/profile` page) projects affinity with
`tag_idf=await get_tag_idf(session)`, so the DNA card shows an IDF-selected fingerprint.
`recommender.channels.retrieve_from_repository` called `project_affinity` **without** it, so
ranking and the eight interest anchors used the raw support order, where sixteen ubiquitous
tags (Action, Singleplayer, Adventure, Story Rich, Atmospheric, Great Soundtrack...) outrank
Fighting. The product showed one taste and ranked on another.

## Fix

`retrieve_from_repository(..., tag_idf=...)` passes the catalog IDF to `project_affinity`;
`retrieve_candidates_detailed` supplies `get_tag_idf(session)`;
`generate_ranked_run_from_repository(..., tag_idf=...)` and `FrozenInputs.tag_idf` carry the
captured catalog's IDF through the frozen evaluation path. IDF selects which observed tags
form the fingerprint and anchors; weights remain the normalised observed support share
(`compute_genre_fingerprint` is unchanged). Tests: `tests/recommender/test_channels_idf.py`.

## Real-library read (rollback-only, live data, both variants in one process)

Method: `scratchpad/probe_idf.py` streamed into the api container, `load_inputs` +
`generate_ranked_run` with and without `tag_idf`, every session rolled back, nothing saved.

Fingerprint (top 15, weight = observed support share):

| | raw support (before) | catalog IDF (after) |
|---|---|---|
| selected | Action .128, Singleplayer .120, Adventure .097, Multiplayer .090, Story Rich .081, Atmospheric .071, Great Soundtrack .067, Third Person .054, RPG .049, Open World .047, Female Protagonist .041, Fighting .040, Fantasy .039, Local Multiplayer .038, Co-op .038 | Action .155, Multiplayer .109, Story Rich .098, Atmospheric .086, Great Soundtrack .082, Third Person .066, Open World .057, Female Protagonist .050, Fighting .049, Local Multiplayer .046, Arcade .043, 2D Fighter .042, Gore .041, Competitive .040, Action RPG .037 |
| interest anchors | Action, Singleplayer, Adventure, Multiplayer, Story Rich, Atmospheric, Great Soundtrack, Third Person | Great Soundtrack, Fighting, Third Person, Multiplayer, Story Rich, Local Multiplayer, 2D Fighter, Competitive |

Issued picks (rank order, first twelve):

| mode/scope | before | after |
|---|---|---|
| playstyle/library | KOTOR, Skyrim SE, Witcher 3, FFX/X-2, Fable Anniversary, Sekiro, Ori, GreedFall, FF VIII, Jedi: Survivor, Shadow of the Tomb Raider, GoW Ragnarök | Shadow of the Tomb Raider, **TEKKEN 7**, Skyrim SE, **Mortal Kombat X**, KOTOR, Witcher 3, Sekiro, RDR2, Resident Evil 0, **Mortal Kombat 11**, GoW Ragnarök, Fallout 3 |
| playstyle/discovery | FFXV, Risen 2, Sacred 2, Darksiders III, Fallout 4, Dark Souls III, CONTROL, WarriOrb, Avowed, BIOMUTANT, Darksiders II, Two Worlds | CONTROL, Dark Souls III, FFXV, Fallout 4, Resident Evil 3, Darksiders III, Vampyr, Darksiders II, Silent Hill Homecoming, FFXVI, **BlazBlue: Continuum Shift Extend**, BIOMUTANT |
| similar/library | Ghost of Tsushima, SF6, DMC3, Shadow of the TR, MH: World, Fallout 3, God of War, RE2, MK11, FF VII Rebirth, Cyberpunk, SoulCalibur VI | **Street Fighter V**, Ghost of Tsushima, **BlazBlue Centralfiction**, DMC3, **KOF XIII**, SF6, Shadow of the TR, **Ultra SF IV**, MH: World, **DBFZ**, **TEKKEN 7**, Fallout 3 |
| similar/discovery | Steelrising, JUMP FORCE, Mortal Shell, My Friendly Neighborhood, Avowed, Lovely Planet, Darksiders II, Potentia, Brutal Legend, RE3, Soulstice, Immortal: Unchained | **BlazBlue: Calamity Trigger**, Vampyr, Potentia, JUMP FORCE, Steelrising, **Final Vendetta**, **Vanguard Princess**, **GUILTY GEAR**, RE3, **MELTY BLOOD: TYPE LUMINA**, Darksiders II, Avowed |
| mood/library | UMvC3, SF6, USF4, SFV, DBFZ, BBTAG, Injustice 2, Fatal Fury CotW, Tekken 7, MvC Fighting Collection, KOF XIII, MvC:I | same order (recent play is all fighters); anchor cosines rise, e.g. SFV 0.795 → 0.920 |
| mood/discovery | UNIB, Samurai Gunn 2, JUMP FORCE, BlazBlue CT, Fighting EX Layer, DOA5LR, Fantasy Strike, GUILTY GEAR, The Last Blade, Killer Instinct, Sumo Revise, Final Vendetta | same order |

Fighting games enter playstyle/library (three of twelve) and similar/library (seven of
twelve) where there were none or two. Mood is unchanged because the recent anchor already
was fighters. Action-adventure and RPG picks remain where the observed support is real.

## Iteration 2: the cited reason names the most specific shared property

Policy `evidence-v1.6.1-specific-reason`. `decision.evidence_rules.resolve_reason_refs`
chose the shared tag with the most supporting titles, which for this library is "action"
on 38 of the 48 picks across playstyle/similar × library/discovery (after iteration 1).
It now takes `tag_idf` (carried on `RetrievalResult` and through `build_generated_run`)
and, among properties shared with at least two titles, cites the most specific one: a
facet ranks at the IDF ceiling, a tag by its catalog IDF, and reception/presentation/
content-rating/store-meta tags (`_DESCRIPTOR_TAGS`: beautiful, cinematic, e-sports, great
soundtrack, gore, indie, remaster...) rank after every other supported property. The
two-title support rule, the cited app IDs, the audit's shared-tag check and every score
and order are unchanged (`tests/decision/test_reason_specificity.py`). Without an IDF
the previous most-shared rule still applies.

Read on the same four runs (rollback-only, the branch module executed against live
inputs, 48 picks):

| cited property | before | after |
|---|---|---|
| action | 38 | 0 |
| 2d fighter | 7 | 7 |
| fighting | 0 | 10 |
| souls-like | 0 | 10 |
| third-person shooter / stealth / zombies | 0 | 4 / 3 / 3 |
| dark fantasy / magic / action rpg / party-based rpg / jrpg / beat 'em up / drama | 0 | 3 / 2 / 2 / 1 / 1 / 1 / 1 |
| open world / adventure | 2 / 1 | 0 |

As the card renders them: "Shares souls-like with games you've played, like DARK SOULS II
and Sekiro: Shadows Die Twice and 6 more." (Sekiro, God of War Ragnarök, Dark Souls III,
Darksiders III, Vampyr, Steelrising, Monster Hunter: World); "Shares party-based rpg with
games you've played, like Dragon Age: Origins and FINAL FANTASY IX and 1 more." (KOTOR);
"Shares zombies with games you've played, like Resident Evil 5 and Resident Evil
Revelations and 6 more." (Resident Evil 0). Before the descriptor rule RDR2 cited
"beautiful" and BlazBlue Centralfiction "e-sports"; they now cite "third-person shooter"
and "fighting". "magic" (Skyrim, Avowed) and "drama" (FINAL FANTASY XVI) remain: true,
specific, a little thin.

## Iteration 3: library scope spends the explore slots on the backlog

Policy `evidence-v1.6.2-library-explore-quota`. The explore channel retrieves unowned
titles only (`SQLCandidateRepository.fetch`: `app_id NOT IN owned`), while library scope
restricts every query to owned titles, so in library scope its 20 slots (40 under
"adventurous") could never return anything: every saved library run carried
`explore_no_candidates`, and the UI rendered it as "Some suggestion sources had no eligible
games this time". `retrieve_from_repository` now transfers the explore quota to backlog in
library scope (to familiar when the library is empty); discovery and either keep it.

Read (rollback-only, branch `channels.py` executed against live inputs, `as_of` 2026-11-02):

| mode/scope | quotas before → after | candidates / eligible | notes |
|---|---|---|---|
| playstyle/library | explore 20, backlog 60 → explore 0, backlog 80 | 143 / 127 → 150 / 134 | `explore_no_candidates` gone |
| similar/library | same | same | same |

Picks: similar/library unchanged; playstyle/library keeps its first seven and gains
Dragon's Dogma: Dark Arisen (#8) and Life is Strange: Before the Storm (#12) from the wider
backlog, displacing God of War Ragnarök and Fallout 3 to the next page.

## Iteration 4: interest anchors cover observed subgenre facets

Policy `evidence-v1.7-facet-anchors`, builder `evidence-v1.5.1-facet-anchors`.

Diagnosis (rollback-only, live inputs): the owner's four Civilization titles carry about
1,100 hours but only 39 support points under per-title `log1p` weighting, so "4X" ranks
103rd of 261 observed tags (Fighting 2nd at 303 points over ~30 titles). No fingerprint
slot, no anchor, and not one strategy title among the 169 discovery candidates: Civ IV's
best anchor cosine was 0.63 (against the "Great Soundtrack" anchor) while fighters reach
0.9. The second-largest genre by hours was invisible in every mode.

Change: `profile.affinity.project_affinity` now fills the eight interest anchor slots with
up to four observed-facet anchors first (`_facet_anchor_selection`: facets carried by at
least two supporting titles, chosen greedily by how many still-uncovered titles each adds,
then weight, then name, so two facets over the same titles yield one anchor), then the
most distinctive tags by support × catalog IDF, never a mode tag. `TasteAnchor.facets`
names the facet; familiar retrieval queries by its centroid, or by the facet predicate
when no verified vector exists; saved anchor summaries carry `facets`; the anchor count
stays at most 10 (lifetime + 8 + recent). Weights, the fingerprint, playstyle overlap and
the DNA page's interests are unchanged. Tests: `tests/profile/test_facet_anchors.py`,
`tests/recommender/test_facet_anchor_retrieval.py`.

Real-library read of the **branch code** (throwaway container from the private api image
with the branch `src` mounted read-only, snapshot built in-session and rolled back):

Anchors: lifetime(272), open_world_rpg(40), traditional_2d_fighter(39), action_rpg(37),
4x(5), Great Soundtrack(83), Fighting(46), Third Person(71), Story Rich(99), recent(2).
Before: the eight tag anchors were Great Soundtrack, Fighting, Third Person, Multiplayer,
Story Rich, Local Multiplayer, 2D Fighter, Competitive (three mode tags).

| mode/scope | before (iteration 3) | after |
|---|---|---|
| similar/library | SFV, Ghost of Tsushima, BlazBlue CF, DMC3, KOF XIII, SF6, Shadow of the TR, USF4, MH: World, DBFZ, Tekken 7, Fallout 3 | **Civilization VI (cos 0.943)**, SFV, MH: World, **Civilization: Beyond Earth**, BlazBlue CF, RE2, Ghost of Tsushima, **Civilization VII**, SF6, FF VII Rebirth, KOF XIII, God of War |
| similar/discovery | BlazBlue CT, Vampyr, Potentia, JUMP FORCE, Steelrising, Final Vendetta, Vanguard Princess, GUILTY GEAR, RE3, Melty Blood, Darksiders II, Avowed | **Civilization IV (cos 0.884)**, Mortal Shell, BlazBlue CT, Kingdoms of Amalur, Steelrising, JUMP FORCE, Avowed, Final Vendetta, Stranger of Paradise, Monster Hunter Wilds, Dark Souls III, Vanguard Princess |
| playstyle/library | Shadow of the TR, Tekken 7, Skyrim SE, MK X, KOTOR, Witcher 3, Sekiro, Dragon's Dogma, RDR2, RE0, MK11, Life is Strange: BtS | Shadow of the TR, Tekken 7, Skyrim SE, MK X, KOTOR, Fable Anniversary, RE Revelations, Sekiro, Dragon's Dogma, RDR2, Witcher 3, MK11 |
| playstyle/discovery | CONTROL, Dark Souls III, FFXV, Fallout 4, RE3, Darksiders III, Vampyr, Darksiders II, Silent Hill Homecoming, FFXVI, BlazBlue CSE, BIOMUTANT | Kingdoms of Amalur, RE3, Fallout 4, CONTROL, FFXV, Dark Souls III, Amalur Re-Reckoning, Sacred 2, Darksiders III, DMC HD Collection, Tomb Raider: Legend, Vampyr |
| mood (both scopes) | fighters | unchanged |

Similar mode now spans the owner's three observed families (strategy, fighting, action
RPG) instead of two. Playstyle stays overlap-driven by contract: Civilization's tag overlap
is 0.2 against 0.7 for action titles, so it does not appear there, and the facet anchors
only reorder its lower picks through retrieval. Candidates per library run rose 150 → 165.

## Iteration 5: reason sentences use the catalog's casing and the subgenre names

Policy `evidence-v1.7.1-facet-label`. The audited claim key stays the casefolded shared
tag (`detail.facet`, which the evaluation audit compares), and the fact now also carries
`facet_label`, the catalog's own casing of that tag ("2D Fighter", "Souls-like",
"Zombies"), plus `facet_id` for a curated-subgenre claim. The card
(`frontend/src/lib/evidence-display.ts`) prints the subgenre's display name from the
preference vocabulary when `facet_id` is one, else `facet_label`, else the claim key, and
never invents a name; a subgenre claim reads as a category ("JRPGs, like FINAL FANTASY X
and FINAL FANTASY IX you've played."), a tag claim as a property ("Shares 2D Fighter with
games you've played, like Ultra Street Fighter IV and Street Fighter V and 7 more."). The
legacy sentence uses the label too. Nothing about ordering, selection or support changes.

Read with the branch code against live data (same throwaway container as iteration 4):
every issued label is the catalog's casing, e.g. "4X", "2D Fighter", "Souls-like",
"Fighting", "Zombies", "Stealth", "Dark Fantasy", "Party-Based RPG", "Third-Person
Shooter", "JRPG", "Magic", "Drama", "Spectacle fighter".

## Iteration 6: a channel's pages skip the rows it already fetched

Policy `evidence-v1.7.2-retrieval-paging`. Every saved run carried
`familiar_retrieval_budget_exhausted`. Measured rollback-only on live inputs: the familiar
channel's nine anchor queries (lifetime, four facets, four tags) return heavily
overlapping neighbours, so of 540 rows fetched 431 were duplicates in library scope and 370
in discovery; each spec paged by offset four times over the same rows, gave up, and the
channel returned 95 of 140 slots (library) or 120 (discovery) with `rejected=0`. In library
scope the note was simply false: the owned pool was far from exhausted.

Change: `retrieve_from_repository.collect` keeps a per-channel `seen` set and every page
omits it (`RetrievalQuery.omit_app_ids`, now honoured by every query kind in
`SQLCandidateRepository`, `FrozenRepository` and the test repository; offsets are no
longer used), so overlapping anchors add new rows and a short page means the pool, not
the budget, ran out. Cross-channel provenance is unchanged (`seen` is per channel); within a
channel the first spec that reaches a row cites it and later specs never refetch it.
Tests: `tests/recommender/test_channel_paging.py` (nine overlapping anchors: 200 of 220
before the pool ends, no exhaustion; the old code returned 96), the rewritten provenance
pin in `test_channels.py`, and omit queries of every kind in the SQL/frozen parity test.

Read with the branch code against live data:

| run | familiar returned / inspected / queries | exhausted | candidates |
|---|---|---|---|
| similar + playstyle / library | 95 / 406 / 32 → **140 / 140 / 9** | yes → no | 165 → 178 |
| similar + playstyle / discovery | 120 / 381 / 32 → **140 / 140 / 9** | yes → no | 178 → 190 |

Every run's notes are now empty. The twelve issued picks are unchanged in similar mode and
in playstyle/discovery; playstyle/library gains Mass Effect (2007) at #3 from the wider
familiar set.

Observed in this read: a library pick could cite **itself** among its supporting titles
(Mortal Kombat X "like Ultra Street Fighter IV and Mortal Kombat X", Sekiro "like DARK
SOULS II and Sekiro", Mass Effect "like Mass Effect and Mass Effect 2"). Iteration 7.

## Iteration 7: a title is never evidence for itself

Policy `evidence-v1.7.3-no-self-citation`. In library scope a candidate is usually also a
retained source, and its own anchor membership and tags counted toward its support and
appeared among its cited titles. `pipeline.rank_candidates` now drops the candidate from
its own vector and overlap support (so `supporting_app_count` and the observed-affinity
citation count other titles only) and `evidence_rules.resolve_reason_refs` never cites the
candidate; the two-title support rule therefore counts other titles only. Scores and
ordering are unchanged. Tests: `tests/decision/test_self_citation.py`.

Read with the branch code against live data (library scope, both modes): Mortal Kombat X
cites Ultra Street Fighter IV and Street Fighter V (+7); Sekiro cites DARK SOULS: Prepare
To Die Edition and DARK SOULS II (+6); Mass Effect (2007) cites Mass Effect 2 and FINAL
FANTASY X/X-2 ("romance", two titles, still supported); Fable Anniversary cites The
Witcher 2 and Skyrim; every count drops by exactly the self-citation. Picks unchanged.

## Left for later iterations (observed, not changed here)

1. ~~4X/Strategy is invisible~~ Addressed for similar mode in iteration 4 through facet
   anchors. The fingerprint itself still ranks tags by per-title `log1p` support, so 4X
   stays out of the top 15 and out of playstyle overlap; a weighting change remains a
   separate policy decision.
2. ~~Reason facet is the most-shared tag~~ Done in iteration 2.
3. ~~Mode tags among the interest anchors~~ Done in iteration 4.
4. ~~The explore quota is wasted in library scope~~ Done in iteration 3.
5. Trajectory read: ELDEN RING (PlayStation, 283 h) has no trophy rows at all; check PSN
   trophy coverage for that title.
6. ~~The facet text is casefolded~~ Done in iteration 5 (`facet_label`, audit key unchanged).
