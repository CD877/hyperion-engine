# Play Trajectory Profiling — how someone plays, read from what they unlocked, when, and in what order

**Date:** 2026-10-19
**Status:** design for review — nothing built
**Target branch:** `codex/playstation-ingestion` (worktree `X:\Projects\Hyperion-worktrees\private-release`). `main` is 237 commits behind it and its `scorers.py` / `session_analysis.py` no longer exist there. Do not build this on `main`.
**Governing rules:** private-release `CLAUDE.md` §"Rules that protect factual output" and the Oct-15 trustworthy design. Every number this layer emits is an `EvidenceRef` with `source_class`, `sample_size`, `coverage` and `limitations`. Ranking consumption is behind a pilot flag and an R6 ablation. Unknown stays unknown.

---

## 1. Intent

Hyperion's thesis is that *how* someone plays predicts what they will play next better than *what* they bought. The Oct-15 cleanup correctly deleted the previous behavioural layer because it fabricated numbers (a 30-minute floor on single-unlock "sessions", a 45-minute tail, rarity presented as difficulty appetite, unlock gaps presented as abandonment). What replaced it is honest but empty: the live ranking uses anchor cosine, tag/facet overlap and explicit preferences only. Nothing about rhythm, order, depth, franchise behaviour or purchase timing reaches a score, a reason or the profile page.

This design puts the behavioural layer back, built only from things that were actually observed, and names what each observation can and cannot support. It covers four questions:

1. **When and how long** they play (time of day, weekday, measured session length and count).
2. **How deep** they go (hours past the main story, hours past the last unlock, rarity reached within a game).
3. **Which achievements** they earn and **in what order** (mode of play from achievement text; within-game rarity trajectory; cross-game sequence, franchise runs, time-since-release at first play).
4. **What that predicts**: next game (franchise and genre adjacency), commitment fit (evergreen vs slow-burn vs linear), and purchase timing (launch adopter vs late adopter), each as cited evidence rather than a score-derived claim.

## 2. What the real data supports today (verified 2026-10-19, private DB `hyperion_private_e09811888780`, schema 0018)

| Source | Rows | Timestamps | Achievement text | Rarity | Measured sessions |
|---|---|---|---|---|---|
| Steam `player_unlocks` | 1,061 earned / 8,059 defined, 107 games, 2013-02 → 2026-09 | `unlock_time` | **No** — `api_name` only (`NEW_ACHIEVEMENT_4_12`, `TK_ACH_25`); roughly a quarter are legible (`ACH_ID_RANKMATCH_WIN_3`, `ACHIEVEMENT_DIFLEVEL_KING`) | `game_achievement_pcts` global % | No. `playtime_forever` is lifetime only |
| Steam `activity_observations` | 5 (started 2026-10-17) | `observed_at` per sync, ~12h cadence | — | — | **Yes, forward-only**: `playtime_increased` before/after minutes per app per sync window |
| PSN `psn_evidence` | 1,005 earned trophies, 85 titles, 2015-05 → 2026-10; 111 game rows | `earnedDateTime` | **Yes** — `trophyName` + `trophyDetail` + `trophyType` (bronze/silver/gold/platinum) | `trophyEarnedRate`, `trophyRare` | **Yes, lifetime**: `playDuration` + `playCount` + `firstPlayedDateTime` + `lastPlayedDateTime` per game |
| Xbox `xbox_evidence` | 0 (lane built, not connected) | `time_unlocked` (quarantined) | Yes — `name`, `description`, `rarity` | yes | `minutes_played` per title |
| GOG `gog_evidence` | 0 (lane built, not connected) | `unlock_time` (quarantined) | — | — | `lastSession` |
| Catalog | `hltb_main_hours` on 60% | — | — | — | **No release date column** |

Three facts from the real library that the design is shaped around:

**The Steam dormancy is a platform migration, not a gaming gap.** Steam unlocks per year: 2017 = 161, 2018 = 14, 2019 = 0, 2020 = 2, 2021 = 28. PSN trophies per year: 2017 = 185, 2018 = 155, 2019 = 86, 2020 = 175. Merged by canonical game identity the timeline is continuous from 2013 to 2026. Any trajectory computed from one platform alone mislabels the dormant years as inactivity.

**Sony measures what Steam only lets us guess.** PSN per-game `playDuration` / `playCount` gives a real mean session length: Dragon Ball FighterZ 519 h over 309 sessions (1.7 h), Street Fighter 6 273 h / 270 (1.0 h), Ultimate Marvel vs Capcom 3 227 h / 168 (1.4 h), Persona 5 207 h / 152 (1.4 h), Final Fantasy VII Rebirth 205 h / 177 (1.2 h). The deleted Steam-inferred median was 0.5 h, which was the floor constant, not a measurement.

**Trophy text makes mode of play legible without a model.** Random sample of earned trophies: "Get a 5-game win streak in Ranked Match", "Fight in 10 Versus Mode battles", "World Match - Play 10 Casual Matches", "[Versus] Played against a friend offline", "Perform a 60-hit combo (Arcade/online only)", "Story - Complete the Android 21 Arc", "Complete the Tomb of Miktrull", "Find 5 trading cards", "Open all of the safes and locks in the game". The nine-class taxonomy in the master plan (online-competitive, online-coop, local-multiplayer, story-campaign, collectible-completion, difficulty-challenge, grind-mastery, exploration, speedrun) maps onto these with keyword rules alone.

### 2.1 Patterns visible in the unlock order (Steam, main DB probe, 41 games with ≥3 stamped unlocks)

These are what the old layer could not see and the new one must. Numbers are from `scratchpad/probe_behaviour.py` run against the real user.

| Pattern | Evidence | What it predicts |
|---|---|---|
| **Front-loaded, long tail** (fighters) | Tekken 7: 90% of achievements in 14 days, last played 1,933 days after the last unlock. Guilty Gear Strive: 56% in 12 days, tail 1,530 d. Ultra SFIV tail 3,731 d. SFV 87% in 140 d, tail 767 d. PSN confirms: SF6 270 sessions over 3 years, UMvC3 168 sessions over 10 years. | The achievement list is the tutorial; the game is the hobby. The deleted curve classifier labelled all of these **"dropped"** (14 of 41 games), the exact inverse of the truth. Evergreen-fit is a real trait: live-service fighters with ranked modes fit this player; "may exceed your commitment" never applies to them. |
| **Linear, paced, complete** (narrative) | Telltale Game of Thrones: 47/48 in strict episode order 1_1 → 6_8, each episode in one sitting, sittings spaced to the episode release dates (Dec 2014 → Nov 2015). Walking Dead S2 40/40. | Narrative completionist who consumes at release. Episodic and story-driven picks carry a high finish probability. |
| **Rare early** (strategy, fighters) | Civ V day one: Conquest of the World (7.1% global), Destroy Civ, King difficulty (10%), multiplayer win (9.1%) within three weeks, domination victory. Rare-early share in the first third of unlocks: USFIV 0.75, MvC:I 0.70, UMvC3 0.50, SFV 0.46; zero for every RPG and story game. | Transferred skill in a genre: the player arrives competent. Within-genre difficulty or depth is observable per facet, not as one global "difficulty seeker" number. |
| **Return and deepen** (Civ VI) | 21 unlocks at launch (Oct–Nov 2016), one in 2020, then Oct 2022 → Mar 2023 straight into 2–8% rarity DLC achievements; 733 h total; last played Sep 2025. | Long-horizon ownership. A six-year-old game in the library is not stale for this player; expansions to owned 4X games are play-next candidates. |
| **Slow burn, low ratio, high hours** (RPG) | Baldur's Gate 3: 427 h, 37% of achievements, unlock span 280 d. Persona 5 207 h, FF7 Rebirth 205 h (PSN). Rare-early 0. | Immersion over checklist. Low completion ratio is not low engagement; long RPGs are fine. |
| **Franchise runs** | Resident Evil 0, Revelations, 5, Revelations 2, 7 started within six months (Aug 2016 → Feb 2017). Telltale ×3 in two years. Tomb Raider ×2, Final Fantasy ×4. | When this player enters a franchise they play several entries consecutively. The next entry in a running franchise is the strongest next-game signal in the data. |
| **Launch adopter by genre** | First play within days of release: SFV (Feb 2016), Civ VI (Oct 2016), Tekken 7 (Jun 2017), MvC:I (Sep 2017), SF6 (PSN first played 2023-06-03), Tekken 8 (2024-01-27). Late adopter: BG3 (+20 months), Skyrim SE (+7 years), Divinity OS2 (0% after 24 h). | Purchase timing is a per-genre trait. Fighters and 4X: BUY_OR_WISHLIST at release. RPGs: WAIT_FOR_SALE. The decision report currently has no evidence basis for this verdict split at all. |
| **When** | Sunday carries 2× the unlocks of any other day (221 vs 72–121). UTC hours 22–01 and 13–19. | Timezone-confirmed "best time" is a fact, not a nudge. Unchanged from Oct-15: no local-time claim without a confirmed IANA zone. |

## 3. Goals, non-goals, anti-goals

**Goals**
- Every behavioural observation available in the connected data is computed once per profile snapshot and emitted as evidence with provenance.
- The profile page shows "how you play" from measured and observed facts first, with sample sizes.
- Decision reasons can cite trajectory evidence ("you've played every Resident Evil since 2016 back to back", "you bought the last four fighters in their launch week").
- Ranking can consume trajectory features behind one pilot flag, evaluated by the existing R6 ablation harness before it is ever on.
- The layer is platform-agnostic: one normalised `UnlockEvent` stream from Steam, PSN, Xbox and GOG, deduplicated by canonical game identity.

**Non-goals (this design)**
- No model-labelled achievement semantics. Keyword rules on PSN/Xbox text now; Steam text ingestion (master plan WS2 2.1) is a prerequisite step, not part of this layer; the Haiku batch pass (WS2 2.3) stays a separate budgeted decision.
- No new scoring formula for similarity, tags or facets. Trajectory adds features and reasons beside them.
- No multi-tenant learning. Per-user rules only; thresholds are constants with named provenance, moved to config later (WS7 7.2).

**Anti-goals (would make this a failure even if it works)**
- Any label that cannot be traced to the numbers that fired it.
- Any "dropped", "bounced", "lost interest" claim from unlock gaps or inactivity. Tail length after the last unlock is reported as a tail, never as abandonment.
- Session duration from unlock clustering. Measured sessions come from PSN `playCount`/`playDuration`, Xbox `minutes_played`, and Steam `activity_observations` deltas, nothing else.
- Cross-game comparison of raw rarity percentages. Rarity is a within-game rank.
- Shipping a reason string the author's own library contradicts. Every rule is read against the real user before it is on.

## 4. The layer

### 4.1 Normalised input: `UnlockEvent` and `MeasuredPlay`

```
UnlockEvent(
  source: "steam"|"psn"|"xbox"|"gog",
  source_game_key: str,
  canonical_id: str | None,        # hyperion_games id when resolved; None keeps the event, excluded from cross-platform merges
  app_id: int | None,              # Steam app id when known (catalog join)
  at: datetime,                    # tz-aware UTC; quarantine rules of the provider lanes already applied
  rarity_pct: float | None,        # global earn rate from the same provider; None when absent
  tier: str | None,                # psn trophyType; xbox gamerscore band; None for steam/gog
  text: str | None,                # trophyName + trophyDetail / name + description; None for steam until WS2 2.1
  labels: tuple[str, ...],         # mode labels from rules; () = unknown
)

MeasuredPlay(
  source, source_game_key, canonical_id, app_id,
  total_minutes: int | None,
  session_count: int | None,       # psn playCount; None elsewhere
  first_played: datetime | None,
  last_played: datetime | None,
  windows: tuple[(start, end, minutes), ...]   # steam activity_observations deltas; empty for lifetime-only sources
)
```

A window is "minutes played between two syncs" (cadence is about 12 h). It is never counted as a session; `session_count` stays None for Steam.

```
```

Both are produced by one adapter per provider from the evidence tables that already exist. No new ingestion. Canonical merge uses `hyperion_games` / `catalog_game_identities` from the game-identities work; an unresolved key stays single-platform and says so in `limitations`.

### 4.2 Per-game trajectory: `GameTrajectory` (pure, observed numbers only)

For each game with ≥1 event or measured play:

| Field | Definition | Source class |
|---|---|---|
| `defined`, `earned`, `earn_ratio` | achievements/trophies known and earned, **per source**; Steam achievements and PSN trophies for the same game are different lists and are never merged into one ratio. A canonical-merged game carries one ratio per source | observed |
| `first_unlock_at`, `last_unlock_at`, `unlock_span_days` | first and last earned timestamps | observed |
| `tail_days` | `last_played − last_unlock_at`; None when either is missing | observed |
| `hours_total` | playtime; summed across platforms when canonical-merged, with the per-source split retained | observed / measured |
| `hours_per_main` | `hours_total / hltb_main_hours`; None when HLTB is null | observed (catalog estimate as denominator, labelled) |
| `rarity_rank_corr` | Spearman between unlock order index and within-game rarity percentile; None under 5 rated unlocks | observed |
| `rare_early_share` | share of the first third of unlocks with within-game rarity percentile ≤ 20 | observed |
| `depth_percentile` | within-game rarity percentile of the rarest earned (master plan 2.7) | observed |
| `mean_session_minutes`, `session_count` | from `MeasuredPlay` when `session_count` is known; else None | **measured** |
| `days_since_release_at_first_play` | `first_played − release_date`; None until a release-date source exists | observed, **unavailable today** |
| `mode_label_counts` | counts of earned labels from 4.1 (unknown excluded) | observed (rule-labelled) |

### 4.3 Archetype per game: `trajectory_archetype(gt) -> (label, fired_rules)`

Rules are ordered; the first that fires wins; the output carries the rule id and the field values that satisfied it so the label is auditable. `source_class = "inferred"` on every archetype observation.

| Label | Rule (initial constants, to be read against the real library before merge) |
|---|---|
| `front_loaded_long_tail` | `earn_ratio ≥ 0.5` and `unlock_span_days ≤ 60` and `tail_days ≥ 180` and (`hours_total ≥ 40` or `session_count ≥ 40`) |
| `return_deepening` | two or more unlock clusters separated by ≥ 365 days, and the later cluster's median within-game rarity percentile is lower (rarer) than the earlier cluster's |
| `linear_paced` | `rarity_rank_corr ≤ −0.8` and `earn_ratio ≥ 0.8` and unlock bursts ≥ 4 with ≥ 7 days between consecutive bursts |
| `slow_burn` | `hours_per_main ≥ 2` and `earn_ratio < 0.5` and `unlock_span_days ≥ 90` |
| `single_touch` | `earned ≤ 2` and `hours_total < 2` |
| `unknown` | anything else, including every game with no stamped unlocks and no measured play |

No archetype is called `dropped`, `bounced` or `abandoned`. A long tail is reported as "played N days after the last unlock".

### 4.4 Cross-game sequence: `PlaySequence`

- `starts`: games ordered by first observed play (first unlock, or `first_played` when measured), with gap days.
- `franchise_runs`: maximal runs of ≥ 2 games sharing a series key started within 365 days of each other. Series key = IGDB franchise/collection when `hyperion_games` carries it; else the curated name-stem overlay from WS3; a run with only a name-stem key is `strength = "limited"`.
- `facet_transitions`: counts of (facet of game *n*) → (facet of game *n+1*), for the next-game prior.
- `adoption_by_facet`: median `days_since_release_at_first_play` per facet over games with a known release date; None until release dates exist.
- `platform_timeline`: per-year counts per source, so the profile can say "2018–2021 was PlayStation" instead of "quiet".

### 4.5 Player-level observations (what the profile page and reasons read)

Each is one `EvidenceRef`, with `sample_size` = games or events behind it, `coverage` = share of played games with the needed inputs, and `limitations` naming what is missing.

| id | value | needs | source_class |
|---|---|---|---|
| `measured_mean_session_minutes` | median over games of `mean_session_minutes` | PSN/Xbox measured play | measured |
| `measured_session_count` | sum of `session_count` | same | measured |
| `steam_play_windows` | count and median minutes of `activity_observations` deltas | ≥ 30 days of sync history before it is shown | measured |
| `unlock_weekday_distribution`, `unlock_hour_distribution` | existing, now over the merged cross-platform event stream; local labels only with a confirmed IANA zone | events | observed |
| `archetype_mix` | counts of 4.3 labels per facet (e.g. fighting: 8 front_loaded_long_tail; rpg: 4 slow_burn). A game counts once under each facet it carries | 4.3 | inferred |
| `rare_early_by_facet` | median `rare_early_share` per facet | rarity | observed |
| `franchise_runs` | list from 4.4 with the titles and dates | series keys | observed (limited when name-stem only) |
| `adoption_by_facet` | from 4.4 | release dates | observed, **unknown today** |
| `platform_timeline` | from 4.4 | events | observed |
| `mode_preference` | IDF-weighted distribution of earned labels against the labelled base rate (master plan 2.5), computed only over games whose achievements have text | labels | observed (rule-labelled) |

### 4.6 Where it is consumed

**Step 1 — Profile page ("How you play").** Rendered from 4.5 as facts with sample sizes. No ranking change. This is the first deliverable and is safe to ship on its own: it is the DNA card the product promised, and the user's reaction to it is the first validation of the rules.

**Step 2 — Decision reasons (flag `play_trajectory_reasons`).** New `ReasonCode`s rendered only when the cited evidence exists:
- `franchise_run_next` — candidate shares a series key with a run in `franchise_runs`.
- `evergreen_fit` — candidate's facet has `archetype_mix` dominated by `front_loaded_long_tail` and the candidate has an online/ranked label or, until Steam achievement text exists, a tag in `_MODE_TAGS` (Multiplayer, PvP, Online Co-op). Candidates are Steam catalog rows, so the tag path is the only one that fires today.
- `slow_burn_fit` — candidate `hltb_main_hours ≥ 40` and the facet's mix is `slow_burn`-dominated; replaces nothing, but explicitly blocks any "may exceed your commitment" text (which must not exist anyway).
- `launch_adopter_facet` / `late_adopter_facet` — purchase-timing evidence for the BUY_OR_WISHLIST vs WAIT_FOR_SALE split; only after release dates exist.
- `mode_match` — candidate text labels overlap `mode_preference`; only for games whose achievements have text (PSN/Xbox now, Steam after WS2 2.1).

**Step 3 — Ranking features (flag `play_trajectory_ranking`).** Added to `CandidateTrace.features` and used as a bounded multiplier in the same pre-ordering slot as explicit preferences (`policy.preference_adjustments`), disclosed in `adjustments`, capped like preferences. Features: `franchise_run_affinity`, `archetype_fit`, `mode_match`. Flag stays off until the R6 ablation (`baseline` vs `trajectory`) shows no regression on the frozen capture and the real-library read is clean. `rank_candidates` currently raises when a pilot flag is set; the new flag follows that pattern until validated.

### 4.7 Prerequisites that are separate deliverables

| Needed for | Work | Status |
|---|---|---|
| Steam achievement text (mode labels for the 107 Steam games) | WS2 2.1 `GetSchemaForGame` ingestion. Owned games only first (107 calls), not the 19k catalog | not started |
| Release dates (`adoption_by_facet`, purchase-timing reasons) | a `release_date` column. `hyperion_releases` (19,329 rows) is a platform-edition table (game, platform, name) with no date; add `released_at` there per edition, since PS4/PS5/Steam dates differ. Source: IGDB `first_release_date` (needs Twitch creds, WS3 3.1) or keyless Steam `appdetails` for owned + candidate apps | not started |
| Series keys (`franchise_runs` at `supported` strength) | WS3 3.1/3.2 | not started; name-stem overlay is the interim |
| Cross-platform merge | `hyperion_games` canonical identities | shipped on private-release |
| Steam measured windows | `activity_observations` accumulating | live since 2026-10-17 |

## 5. Constraints

- Pure functions in `profile/trajectory.py`, no I/O, like the old `session_analysis.py`. Provider adapters in `profile/trajectory_sources.py` read the existing evidence tables. The builder calls them inside `build_evidence_profile`; `builder_version` bumps.
- Deterministic: sort by `(canonical_id or source_game_key, at)`; no randomness; constants named in one place with a comment naming the real-library value that motivated each.
- Serialise with the existing Pydantic TypeAdapter path; the profile dataclass is frozen.
- Timezone: UTC internally; local only with a confirmed IANA zone, as today.
- Rarity is a within-game percentile over that game's defined achievements with a known rate; a game with fewer than 5 rated achievements has `rarity_rank_corr = None`.
- Nothing here writes to `recommendation_feedback` or reinterprets saved runs; old snapshots keep their version.
- Tests: fixtures built from the patterns in §2.1 (a fighter, a Telltale, a Civ VI return, a BG3, a Resident Evil run) so the archetype rules are pinned to real shapes; a regression test that no label named dropped/bounced/abandoned exists; a test that a PSN-only game contributes measured sessions and a Steam-only game contributes None.
- After implementation, the real-library read is mandatory: print every game's archetype and fired rule for the author and check it against §2.1 by eye before any flag is considered.

## 6. Decisions already made in this design (the builder does not revisit these)

- Measured session data comes only from provider-reported counts/durations and sync deltas. Unlock clustering never produces a duration.
- Archetypes are rule-based with auditable firing, not clustered.
- The profile page ships before any reason or ranking change.
- Ranking consumption reuses the preference-multiplier slot and cap; no new normalisation.
- Steam achievement text ingestion is scoped to owned games first.
- Name-stem franchise keys are allowed at `limited` strength until IGDB keys exist.

## 7. Left to the builder

- Exact constants in §4.3 after the first real-library read.
- Whether `return_deepening` needs a third cluster to be robust.
- Storage: compute at snapshot time and store in the snapshot JSON (preferred, one place) vs a `profile_trajectories` table. Snapshot JSON unless size becomes a problem.
- Rendering copy on the profile page, within the Oct-15 rule that every displayed trait shows value-or-null, source class and sample size.

## 8. Open calls for Dennie

1. **Branch.** Confirm all engine work targets `codex/playstation-ingestion` and that `main`'s CLAUDE.md should say so (it still describes `scorers.py` and the deleted traits as live).
2. **First surface.** Profile page facts first (recommended, zero ranking risk), or go straight to the reasons flag.
3. **Steam achievement text.** Approve a scoped `GetSchemaForGame` fetch for the 107 owned games (one short run, existing key) so Steam mode labels exist alongside PSN.
4. **Release dates.** Steam `appdetails` (keyless, rate-limited, no new credential) vs IGDB (blocked on the Twitch app). Recommendation: `appdetails` for owned + candidate apps now; IGDB later as the canonical source.
5. **Archetype names in the UI.** Show "evergreen / slow burn / linear" to the user, or keep labels internal and show only the numbers. Recommendation: numbers first, labels after the real-library read.
