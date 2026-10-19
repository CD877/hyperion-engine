# Play Trajectory Profile Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put a behavioural layer back into the profile, computed only from observed unlock events and provider-measured play, and show it on the profile page as cited facts.

**Architecture:** Two pure modules (`profile/mode_labels.py`, `profile/trajectory.py`) turn a normalised cross-platform unlock stream plus measured play into per-game trajectories, rule-based archetypes, a cross-game sequence and player-level `EvidenceRef` observations. One adapter module (`profile/trajectory_sources.py`) reads the evidence tables that already exist (Steam unlocks, PSN earning/definition/title/game rows, Steam `activity_observations`). The builder appends the observations to the existing `evidence` tuple, so they flow through `profile_evidence_out` and the existing `/profile` route unchanged. The frontend gains a "How you play" section keyed on the new observation ids.

**Tech Stack:** Python 3.12, SQLAlchemy async, pytest; Next.js 15 / React 19 / TypeScript / Vitest. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-10-19-play-trajectory-profiling-design.md` (sections 4.1 to 4.5 and step 1 of 4.6). Steps 2 and 3 of 4.6 (decision reasons flag, ranking flag) and the 4.7 prerequisites (Steam achievement text, release dates, series keys) are separate plans and are out of scope here.

## Global Constraints

- **Branch and checkout:** all work happens in `X:\Projects\Hyperion-worktrees\private-release` on branch `codex/playstation-ingestion`. Never on `main`. Paths below are relative to that worktree.
- **Factual-output rules** (private-release `CLAUDE.md`): no session duration from unlock clustering; no label named `dropped`, `bounced` or `abandoned`; no difficulty claim from rarity; unknown stays `None`; local-time claims only with a confirmed IANA zone.
- **Overlapping platform playtime uses the largest reported value, not a sum** (existing builder rule; this plan follows the codebase, not the spec's "summed", and records both source values in `detail`).
- **Achievement lists are per source.** A Steam achievement list and a PSN trophy list for the same game are never merged into one ratio.
- **Evidence contract:** every emitted fact is an `EvidenceRef` built with `profile.evidence.observation(...)`. Public shape is unchanged except one addition: `source_class` gains the value `"measured"`.
- **Determinism:** sort by `(game_key, at)`; no randomness; no wall clock inside pure functions (`as_of` is passed in).
- **Old snapshots hydrate unchanged:** no new `PlayerProfile` fields; everything new lives inside `evidence`.
- **Verification commands** (from `backend`): `python -m pytest tests/profile -q`, `python -m ruff check`, `python -m ruff format --check`, `python -m mypy`. From `frontend`: `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check`, `pnpm build`. SQL-backed tests use the `db_session` fixture and need the guarded disposable database (`docs/runbooks/disposable-test-data.md`); they fail, never skip, without it.
- **Style:** ruff line length 100, `from __future__ import annotations`, frozen dataclasses, tz-aware datetimes everywhere.

## Review Focus

1. **Same game on Steam and PlayStation** (UMvC3, SF6): one `GameTrajectory` keyed `app:<id>`, two `earn_ratio_by_source` entries, `hours_total` = max of the two. Pinned in Task 2 (`test_two_sources_keep_ratios_apart_and_hours_max`).
2. **PSN trophy set with no resolvable game** (title neither represented nor supplemental): its earned trophies are dropped and counted in `unmapped_trophy_events`, never raised. Pinned in Task 7.
3. **Steam game with unlocks but zero reported playtime** (private playtime): `hours_total is None`; no archetype rule that needs hours fires; `single_touch` does not fire. Pinned in Task 2 (`test_zero_playtime_with_unlocks_leaves_hours_unknown`) and Task 3 (`test_single_touch_requires_known_low_hours`).
4. **First sync after a long gap** writes one huge `playtime_increased` delta: a window counts only when the previous observation for that app is within 48 hours. Pinned in Task 7.
5. **Fewer than 30 days of sync history**: `steam_play_window_median_minutes` is `None` with the limitation "Fewer than 30 days of sync history". Pinned in Task 6.

---

### Task 1: Mode labels from achievement text

**Files:**
- Create: `backend/src/hyperion/profile/mode_labels.py`
- Test: `backend/tests/profile/test_mode_labels.py`
- Also: copy `docs/superpowers/specs/2026-10-19-play-trajectory-profiling-design.md` and this plan from `X:\Projects\Hyperion\docs\superpowers\...` into the worktree's `docs/superpowers/specs/` and `docs/superpowers/plans/` so the spec travels with the branch.

**Interfaces:**
- Produces: `MODE_LABELS: tuple[str, ...]` = `("online-competitive", "online-coop", "local-multiplayer", "story-campaign", "collectible-completion", "difficulty-challenge", "grind-mastery", "exploration", "speedrun")` and `label_mode(name: str | None, detail: str | None, *, hidden: bool = False) -> tuple[str, ...]`. Returns `()` for unknown. Multi-label allowed, order = `MODE_LABELS` order. Hidden with empty detail returns `()`.

- [ ] **Step 1: Write the failing tests** (real trophy strings from the author's PSN history)

```python
import pytest
from hyperion.profile.mode_labels import MODE_LABELS, label_mode

@pytest.mark.parametrize(
    ("name", "detail", "expected"),
    [
        ("Indestructible", "Get a 5-game win streak in Ranked Match.", ("online-competitive",)),
        ("Divine Brawler", "Earn 100,000 Player Points (PP).", ("online-competitive",)),
        ("Casual Combatant", "World Match - Play 10 Casual Matches.", ("online-competitive",)),
        ("Besties", "[Versus] Played against a friend offline.", ("local-multiplayer",)),
        ("My Appetite", "Story - Complete the Android 21 Arc.", ("story-campaign",)),
        ("Starter Set", "Find 5 trading cards", ("collectible-completion",)),
        ("Master of Unlocking", "Open all of the safes and locks in the game.", ("collectible-completion",)),
        ("Amazing!", "Perform a 60-hit combo. (Arcade/online only)", ("grind-mastery",)),
        ("100 Headshots", "Kill 100 Enemies with Headshots", ("grind-mastery",)),
        ("UNDEFEATED", "Don't lose any fight before reaching the end", ("difficulty-challenge",)),
        ("Ranked partners", "Win ten ranked online matches with a friend", ("online-competitive", "online-coop")),
        ("Spartan Ways", "Remember the Spartan teachings", ()),
        ("Corrupted Monk", 'Defeated the "Corrupted Monk"', ()),
    ],
)
def test_real_trophy_text_labels(name, detail, expected):
    assert label_mode(name, detail) == expected

def test_hidden_without_text_is_unknown():
    assert label_mode("???", "", hidden=True) == ()
    assert label_mode(None, None) == ()

def test_label_order_follows_taxonomy():
    assert label_mode("x", "Win 10 ranked matches with a friend online") == ("online-competitive", "online-coop")
    assert len(MODE_LABELS) == 9
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_mode_labels.py -q` (from `backend`)
Expected: FAIL with `ModuleNotFoundError: hyperion.profile.mode_labels`

- [ ] **Step 3: Implement `label_mode` in `profile/mode_labels.py`**

One compiled, case-insensitive regex per label over `f"{name} {detail}"`. Keep rules conservative (precision over recall); the test strings above are the floor. Starting patterns: online-competitive `\branked\b|\bplayer points\b|\bmatchmaking\b|\b(world|online) match(es)?\b|\bonline\b.*\b(win|victor)`; online-coop `\bco-?op\b.*\bonline\b|\bonline\b.*\b(co-?op|with a friend)\b|\braid\b`; local-multiplayer `\boffline\b.*\b(versus|friend|player)|\blocal\b.*\b(versus|multiplayer|co-?op)\b`; story-campaign `^story\b|\bstory\s*-|\bchapter\b|\bepisode\b|\bcampaign\b|\barc\b|\bprologue\b|\bending\b`; collectible-completion `\b(find|collect(ed)?|open|found) (all|every|\d+)\b|\ball (the )?(trophies|collectibles|items|safes|cards)\b`; difficulty-challenge `\b(hard|very hard|hardest|nightmare|expert|legendary) (difficulty|mode)\b|\bon (hard|nightmare|expert|legendary)\b|\bwithout (dying|taking damage|losing)\b|\bdon'?t lose\b|\bno damage\b`; grind-mastery `\b\d{2,}-hit combo\b|\b(\d{3,}|\d{1,3},\d{3}) (kills?|enemies|matches|battles|wins|victories|headshots|hours)\b|\bmax(imum)? level\b`; exploration `\bexplore\b|\b(discover|visit|uncover) (all|every|\d+)\b`; speedrun `\bunder \d+ (seconds|minutes|hours)\b|\bwithin \d+ (minutes|hours)\b|\bspeed ?run\b`.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_mode_labels.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-10-19-play-trajectory-profiling-design.md docs/superpowers/plans/2026-10-19-play-trajectory-profile.md backend/src/hyperion/profile/mode_labels.py backend/tests/profile/test_mode_labels.py
git commit -m "feat(profile): keyword mode labels for achievement text (spec + plan)"
```

---

### Task 2: Normalised events, measured play and per-game trajectory numbers

**Files:**
- Create: `backend/src/hyperion/profile/trajectory.py`
- Test: `backend/tests/profile/test_trajectory.py`

**Interfaces:**
- Produces (all frozen dataclasses, all datetimes tz-aware UTC):

```python
GameKey = str  # "app:<steam app id>" or an external source_id such as "playstation:<identity>"

@dataclass(frozen=True)
class UnlockEvent:
    source: Literal["steam", "psn", "xbox", "gog"]
    game_key: GameKey
    at: datetime
    rarity_pct: float | None          # provider global earn rate, 0-100
    tier: str | None
    text: str | None
    labels: tuple[str, ...] = ()

@dataclass(frozen=True)
class DefinedAchievement:            # one defined (earned or not) entry, for within-game percentiles and ratios
    source: str
    game_key: GameKey
    rarity_pct: float | None

@dataclass(frozen=True)
class MeasuredPlay:
    source: str
    game_key: GameKey
    total_minutes: int | None
    session_count: int | None
    first_played: datetime | None
    last_played: datetime | None
    windows: tuple[tuple[datetime, datetime, int], ...] = ()   # (start, end, minutes); Steam sync deltas only

@dataclass(frozen=True)
class GameFacts:
    game_key: GameKey
    app_id: int | None
    name: str
    facets: tuple[str, ...]
    hltb_main_hours: float | None
    hours_by_source: Mapping[str, float]   # reported hours per platform; may be empty
    last_played: datetime | None
    first_played: datetime | None          # provider first-played when known (PSN); else None

@dataclass(frozen=True)
class GameTrajectory:
    game_key: GameKey
    app_id: int | None
    name: str
    facets: tuple[str, ...]
    sources: tuple[str, ...]
    defined_by_source: Mapping[str, int]
    earned_by_source: Mapping[str, int]
    earn_ratio_by_source: Mapping[str, float]     # only sources with defined > 0
    first_unlock_at: datetime | None
    last_unlock_at: datetime | None
    unlock_span_days: int | None
    tail_days: int | None                         # last_played - last_unlock_at
    hours_total: float | None                     # max over hours_by_source; None when no source reports > 0
    hours_per_main: float | None
    rarity_rank_corr: float | None                # Spearman(order index, within-game percentile); None under 5 rated
    rare_early_share: float | None                # first third of unlocks with percentile <= 20
    depth_percentile: float | None                # min percentile among earned
    mean_session_minutes: float | None            # from MeasuredPlay with session_count
    session_count: int | None
    first_play_at: datetime | None                # min(first_played, first_unlock_at)
    burst_starts: tuple[datetime, ...]            # 3h same-game bursts via session_analysis.cluster_sessions
    mode_label_counts: Mapping[str, int]
    percentiles_in_order: tuple[float | None, ...]
```

- `valid_events(events: Sequence[UnlockEvent], as_of: datetime) -> tuple[tuple[UnlockEvent, ...], int]` returns the kept events (deduplicated on `(source, game_key, at, text)`, tz-aware, year ≥ 2009, ≤ `as_of`, sorted) and the rejected count. Same rules as `profile.evidence.valid_unlock_events`.
- `within_game_percentiles(defined: Sequence[DefinedAchievement]) -> Mapping[tuple[str, GameKey, float], float]` is internal; expose `rarity_percentile(rate: float, rates_in_game: Sequence[float]) -> float` = `100 * count(r < rate) / len(rates)`. Rarest is 0.
- `game_trajectory(facts: GameFacts, events: Sequence[UnlockEvent], defined: Sequence[DefinedAchievement], measured: Sequence[MeasuredPlay], *, as_of: datetime) -> GameTrajectory`. `events`, `defined` and `measured` are already filtered to this `game_key`.
- `spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None` (None under 5 points or zero variance), stdlib only.
- Mapping fields on the frozen dataclasses are frozen in `__post_init__` with `hyperion.immutable.freeze_mapping`, as `PlayerProfile` does.
- The spec's `days_since_release_at_first_play` is not a field until a release-date source exists; the always-null `adoption_days_since_release` observation in Task 6 stands in for it.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import UTC, datetime, timedelta
from hyperion.profile.trajectory import (
    DefinedAchievement, GameFacts, MeasuredPlay, UnlockEvent, game_trajectory, rarity_percentile, spearman, valid_events,
)
NOW = datetime(2026, 10, 19, tzinfo=UTC)
D = timedelta(days=1)

def ev(key, at, rate=None, source="steam", text=None):
    return UnlockEvent(source, key, at, rate, None, text)

def facts(key="app:1", **kw):
    base = dict(app_id=1, name="Game", facets=("traditional_2d_fighter",), hltb_main_hours=10.0,
                hours_by_source={"steam": 100.0}, last_played=NOW, first_played=None)
    return GameFacts(key, **{**base, **kw})

def test_rarity_percentile_rarest_is_zero():
    assert rarity_percentile(2.0, [2.0, 10.0, 50.0, 90.0]) == 0.0
    assert rarity_percentile(90.0, [2.0, 10.0, 50.0, 90.0]) == 75.0

def test_valid_events_rejects_future_naive_epoch_and_duplicates():
    kept, rejected = valid_events(
        [ev("app:1", NOW), ev("app:1", NOW), ev("app:1", NOW + D), ev("app:1", datetime(1970, 1, 1, tzinfo=UTC)),
         ev("app:1", NOW.replace(tzinfo=None))], NOW)
    assert len(kept) == 1 and rejected == 4

def test_front_loaded_fighter_numbers():
    # 9 of 10 achievements in 14 days, common first, last played 5 years later
    rates = [90, 80, 70, 60, 50, 40, 30, 20, 10, 5]
    events = [ev("app:1", NOW - 2000 * D + i * D, r) for i, r in enumerate(rates[:9])]
    defined = [DefinedAchievement("steam", "app:1", r) for r in rates]
    t = game_trajectory(facts(), events, defined, [], as_of=NOW)
    assert t.earn_ratio_by_source == {"steam": 0.9}
    assert t.unlock_span_days == 8 and t.tail_days == 1992
    assert t.rarity_rank_corr == -1.0 and t.depth_percentile == 10.0
    assert t.rare_early_share == 0.0 and t.hours_per_main == 10.0

def test_measured_sessions_come_only_from_provider_counts():
    m = MeasuredPlay("psn", "app:1", 31165, 309, NOW - 3000 * D, NOW, ())
    t = game_trajectory(facts(hours_by_source={"psn": 519.4}), [], [], [m], as_of=NOW)
    assert t.session_count == 309 and round(t.mean_session_minutes, 1) == 100.9
    t2 = game_trajectory(facts(), [ev("app:1", NOW - D), ev("app:1", NOW - D + timedelta(hours=1))], [], [], as_of=NOW)
    assert t2.session_count is None and t2.mean_session_minutes is None

def test_zero_playtime_with_unlocks_leaves_hours_unknown():
    t = game_trajectory(facts(hours_by_source={"steam": 0.0}), [ev("app:1", NOW - D)], [], [], as_of=NOW)
    assert t.hours_total is None and t.hours_per_main is None

def test_two_sources_keep_ratios_apart_and_hours_max():
    events = [ev("app:1", NOW - 3 * D, 50, "steam"), ev("app:1", NOW - 2 * D, 50, "psn")]
    defined = [DefinedAchievement("steam", "app:1", 50), DefinedAchievement("steam", "app:1", 10),
               DefinedAchievement("psn", "app:1", 50)]
    t = game_trajectory(facts(hours_by_source={"steam": 100.0, "psn": 227.0}), events, defined, [], as_of=NOW)
    assert t.earn_ratio_by_source == {"steam": 0.5, "psn": 1.0}
    assert t.hours_total == 227.0 and t.sources == ("psn", "steam")

def test_spearman_needs_five_points():
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) is None
    assert spearman([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]) == -1.0
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_trajectory.py -q`
Expected: FAIL with `ModuleNotFoundError: hyperion.profile.trajectory`

- [ ] **Step 3: Implement the dataclasses and functions above in `profile/trajectory.py`**

`burst_starts` reuses `hyperion.profile.session_analysis.cluster_sessions` on `[(0, e.at) for e in events]`. Percentiles: compute the rate list per `(source, game_key)` from `defined`; an event whose `rarity_pct` is None gets `None` in `percentiles_in_order`. `tail_days` is `max(0, (last_played - last_unlock_at).days)` and None when either is missing. `hours_total` is `max(v for v in hours_by_source.values() if v > 0)` or None.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_trajectory.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/trajectory.py backend/tests/profile/test_trajectory.py
git commit -m "feat(profile): per-game play trajectory numbers from unlock events and measured play"
```

---

### Task 3: Archetype rules with auditable firing

**Files:**
- Modify: `backend/src/hyperion/profile/trajectory.py`
- Test: `backend/tests/profile/test_trajectory.py`

**Interfaces:**
- Produces: `ARCHETYPES = ("front_loaded_long_tail", "return_deepening", "linear_paced", "slow_burn", "single_touch", "unknown")`; `ArchetypeCall(label: str, rule_id: str, fired: Mapping[str, float | int | None])` frozen; `trajectory_archetype(t: GameTrajectory) -> ArchetypeCall`. `fired` holds every field the winning rule read, by `GameTrajectory` field name. Rules in this order, first match wins; constants live in one `_RULES` block with a comment naming the real-library value behind each:
  - `front_loaded_long_tail`: any `earn_ratio_by_source` value ≥ 0.5 and `unlock_span_days ≤ 60` and `tail_days ≥ 180` and (`hours_total ≥ 40` or `session_count ≥ 40`).
  - `return_deepening`: split sorted unlocks into clusters wherever the gap exceeds 365 days; needs ≥ 2 clusters with ≥ 3 rated unlocks each; median percentile of the last cluster is lower than that of the first.
  - `linear_paced`: `rarity_rank_corr ≤ -0.8` and any ratio ≥ 0.8 and `len(burst_starts) ≥ 4` and median gap between consecutive burst starts ≥ 7 days.
  - `slow_burn`: `hours_per_main ≥ 2` and all ratios < 0.5 and `unlock_span_days ≥ 90`.
  - `single_touch`: total earned ≤ 2 and `hours_total is not None and hours_total < 2`.
  - else `unknown` with `rule_id="none"`.

- [ ] **Step 1: Write the failing tests** (shapes from the spec §2.1)

```python
from hyperion.profile.trajectory import ARCHETYPES, trajectory_archetype

def build(events, defined, hours=100.0, hltb=10.0, last_played=NOW, measured=()):
    return game_trajectory(facts(hours_by_source={"steam": hours}, hltb_main_hours=hltb, last_played=last_played),
                           events, defined, list(measured), as_of=NOW)

def test_tekken_shape_is_front_loaded_long_tail():
    rates = list(range(95, 5, -2))[:42]                       # 42 defined
    events = [ev("app:1", NOW - 1947 * D + timedelta(hours=8 * i), r) for i, r in enumerate(rates[:38])]
    call = trajectory_archetype(build(events, [DefinedAchievement("steam", "app:1", r) for r in rates], hours=124.8))
    assert call.label == "front_loaded_long_tail"
    assert call.fired["tail_days"] >= 180 and call.fired["unlock_span_days"] <= 60

def test_telltale_shape_is_linear_paced():
    rates = [90 - i for i in range(48)]
    events = [ev("app:1", NOW - 353 * D + (i // 8) * 60 * D + timedelta(minutes=10 * (i % 8)), rates[i]) for i in range(47)]
    call = trajectory_archetype(build(events, [DefinedAchievement("steam", "app:1", r) for r in rates], hours=20.0, hltb=12.0, last_played=NOW - 1 * D))
    assert call.label == "linear_paced"

def test_civ_vi_shape_is_return_deepening():
    launch = [ev("app:1", NOW - 2500 * D + i * D, r) for i, r in enumerate([74, 73, 69, 64, 60, 49])]
    comeback = [ev("app:1", NOW - 300 * D + i * D, r) for i, r in enumerate([8, 7, 4, 3, 2, 10])]
    defined = [DefinedAchievement("steam", "app:1", i * 100 / 320) for i in range(1, 321)]
    call = trajectory_archetype(build(launch + comeback, defined, hours=732.6, hltb=None))
    assert call.label == "return_deepening"

def test_bg3_shape_is_slow_burn():
    rates = [60 - i for i in range(54)]
    events = [ev("app:1", NOW - 280 * D + i * 14 * D, rates[i]) for i in range(20)]
    call = trajectory_archetype(build(events, [DefinedAchievement("steam", "app:1", r) for r in rates], hours=427.0, hltb=73.0))
    assert call.label == "slow_burn"

def test_single_touch_requires_known_low_hours():
    t = build([ev("app:1", NOW - D)], [DefinedAchievement("steam", "app:1", 50)], hours=1.0)
    assert trajectory_archetype(t).label == "single_touch"
    unknown_hours = build([ev("app:1", NOW - D)], [DefinedAchievement("steam", "app:1", 50)], hours=0.0)
    assert trajectory_archetype(unknown_hours).label == "unknown"

def test_no_forbidden_archetype_names():
    assert not {"dropped", "bounced", "abandoned"} & set(ARCHETYPES)
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_trajectory.py -q -k "shape or single_touch or forbidden"`
Expected: FAIL with `ImportError: cannot import name 'trajectory_archetype'`

- [ ] **Step 3: Implement `ArchetypeCall`, `ARCHETYPES`, `trajectory_archetype`**

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_trajectory.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/trajectory.py backend/tests/profile/test_trajectory.py
git commit -m "feat(profile): rule-based play archetypes with auditable firing"
```

---

### Task 4: Cross-game sequence, franchise runs, platform timeline

**Files:**
- Modify: `backend/src/hyperion/profile/trajectory.py`
- Test: `backend/tests/profile/test_trajectory.py`

**Interfaces:**
- Produces: `series_stem(name: str) -> str`; `FranchiseRun(stem: str, game_keys: tuple[GameKey, ...], names: tuple[str, ...], started: datetime, ended: datetime)`; `PlaySequence(starts: tuple[tuple[datetime, GameKey], ...], gap_days: tuple[int, ...], franchise_runs: tuple[FranchiseRun, ...], facet_transitions: Mapping[tuple[str, str], int], first_plays_by_year_source: Mapping[tuple[int, str], int])`; `play_sequence(trajectories: Sequence[GameTrajectory]) -> PlaySequence`.
- `series_stem` rule (limited strength, interim until IGDB series keys): casefold; drop `™`/`®`; cut at the first of `:`, ` - `, ` – `, `(`; tokenise on non-alphanumerics; drop tokens in `{"the", "a", "of", "and"}`; drop leading tokens in `{"ultra", "super", "ultimate", "hyper"}`; return the first two tokens joined by a space (one token when only one remains).
- A franchise run is a maximal chain of ≥ 2 games sharing a stem whose consecutive `first_play_at` are ≤ 365 days apart.
- `first_plays_by_year_source` counts each trajectory once per source it has, in the year of `first_play_at`.

- [ ] **Step 1: Write the failing tests**

```python
from hyperion.profile.trajectory import play_sequence, series_stem

@pytest.mark.parametrize(("name", "stem"), [
    ("Resident Evil 0", "resident evil"), ("Resident Evil Revelations 2", "resident evil"),
    ("Resident Evil 7 Biohazard", "resident evil"), ("Ultra Street Fighter IV", "street fighter"),
    ("Street Fighter 6", "street fighter"), ("The Walking Dead: Season Two", "walking dead"),
    ("Game of Thrones - A Telltale Games Series", "game thrones"), ("FINAL FANTASY X/X-2 HD Remaster", "final fantasy"),
    ("Sid Meier’s Civilization VI", "sid meier"), ("Bastion", "bastion"),
])
def test_series_stem(name, stem):
    assert series_stem(name) == stem

def test_resident_evil_run_and_timeline():
    names = ["Resident Evil 0", "Resident Evil Revelations", "Resident Evil 5", "Resident Evil Revelations 2", "Resident Evil 7 Biohazard", "Bastion"]
    starts = [NOW - 3700 * D, NOW - 3650 * D, NOW - 3630 * D, NOW - 3615 * D, NOW - 3530 * D, NOW - 3510 * D]
    ts = [game_trajectory(facts(f"app:{i}", app_id=i, name=n), [ev(f"app:{i}", s, 50)], [DefinedAchievement("steam", f"app:{i}", 50)], [], as_of=NOW)
          for i, (n, s) in enumerate(zip(names, starts))]
    seq = play_sequence(ts)
    assert [r.stem for r in seq.franchise_runs] == ["resident evil"]
    assert len(seq.franchise_runs[0].game_keys) == 5
    assert seq.gap_days[0] == 0 and seq.gap_days[1] == 50
    assert sum(seq.first_plays_by_year_source.values()) == 6
    assert all(src == "steam" for _, src in seq.first_plays_by_year_source)

def test_run_breaks_after_a_year():
    ts = [game_trajectory(facts(f"app:{i}", app_id=i, name=f"Final Fantasy {i}"), [ev(f"app:{i}", NOW - gap * D, 50)], [], [], as_of=NOW)
          for i, gap in enumerate([3000, 2900, 1000])]
    assert [len(r.game_keys) for r in play_sequence(ts).franchise_runs] == [2]
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_trajectory.py -q -k "stem or run or timeline"`
Expected: FAIL with `ImportError: cannot import name 'play_sequence'`

- [ ] **Step 3: Implement `series_stem`, `FranchiseRun`, `PlaySequence`, `play_sequence`**

Trajectories without `first_play_at` are excluded from `starts` and runs. `facet_transitions` counts `(facet_a, facet_b)` for each pair of consecutive starts and each facet pair in their facet tuples.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_trajectory.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/trajectory.py backend/tests/profile/test_trajectory.py
git commit -m "feat(profile): cross-game sequence, name-stem franchise runs and platform timeline"
```

---

### Task 5: Evidence contract additions (`measured`, computed `unavailable`, source on distributions)

**Files:**
- Modify: `backend/src/hyperion/profile/evidence.py`
- Test: `backend/tests/profile/test_evidence.py`

**Interfaces:**
- `observation(...)` accepts `source_class="measured"` (no validation change needed; document it in the docstring).
- `unlock_distribution_evidence(events, *, timezone, source: str = "steam_unlock")` — new keyword, default keeps every existing caller and fixture identical.
- `profile_evidence_out(...)["unavailable"]`: `"session_duration"` is listed only when no observation with id `measured_mean_session_minutes` has a non-null value; `"difficulty_preference"` stays always listed.

- [ ] **Step 1: Write the failing tests**

```python
def test_measured_session_observation_removes_session_duration_from_unavailable():
    from dataclasses import replace
    from hyperion.profile.evidence import observation
    base = make_build(2).profile
    measured = observation("measured_mean_session_minutes", "Typical session", 81.0, unit="minutes",
                           source="playstation_play_history", sample_size=12, source_class="measured")
    out = profile_evidence_out(replace(base, evidence=(*base.evidence, measured)), "v")
    assert out["unavailable"] == ["difficulty_preference"]
    row = next(o for o in out["observations"] if o["id"] == "measured_mean_session_minutes")
    assert row["source_class"] == "measured"
    assert "session_duration" in profile_evidence_out(base, "v")["unavailable"]

def test_distribution_source_is_parameterised():
    refs = unlock_distribution_evidence([(1, NOW)], timezone=None, source="connected_unlock")
    assert {r.source for r in refs} == {"connected_unlock"}
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_evidence.py -q -k "measured_session or parameterised"`
Expected: FAIL (`unavailable` still contains `session_duration`; unexpected keyword `source`)

- [ ] **Step 3: Implement the three changes in `profile/evidence.py`**

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_evidence.py -q`
Expected: PASS (the fixture equality test at the bottom of the file is still green because nothing emitted changed yet)

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/evidence.py backend/tests/profile/test_evidence.py
git commit -m "feat(evidence): measured source class, computed unavailable list, distribution source"
```

---

### Task 6: Player-level trajectory observations

**Files:**
- Modify: `backend/src/hyperion/profile/trajectory.py`
- Test: `backend/tests/profile/test_trajectory.py`

**Interfaces:**
- Produces: `trajectory_observations(trajectories: Sequence[GameTrajectory], calls: Mapping[GameKey, ArchetypeCall], sequence: PlaySequence, *, as_of: datetime, steam_windows: Sequence[tuple[datetime, datetime, int]], window_history_days: int | None, rejected_events: int, unmapped_trophy_events: int) -> tuple[EvidenceRef, ...]`, built only with `profile.evidence.observation(...)`. Emitted ids, labels, units, sources and classes:

| id | label | unit | source | source_class | sample_size | notes |
|---|---|---|---|---|---|---|
| `measured_mean_session_minutes` | Typical PlayStation session | minutes | `playstation_play_history` | measured | games with `session_count` | median of per-game `mean_session_minutes`; None when no game has a count |
| `measured_session_count` | PlayStation sessions recorded | sessions | `playstation_play_history` | measured | same | sum |
| `steam_play_windows` | Steam play windows between syncs | windows | `steam_activity` | measured | windows | None with limitation `"Fewer than 30 days of sync history"` when `window_history_days` is None or < 30 |
| `steam_play_window_median_minutes` | Median minutes per Steam play window | minutes | `steam_activity` | measured | windows | same gate; limitation `"A window is minutes between two syncs, not a session"` always |
| `archetype_games_classified` | Games with a play pattern | games | `trajectory` | inferred | trajectories | count of calls with label ≠ unknown |
| `archetype_mix:<facet>:<label>` | `"{Facet}: {label copy}"` | games | `trajectory` | inferred | games in that facet | one per (facet, label≠unknown) with count ≥ 1; a game counts once per facet; plus `archetype_mix:all:<label>` |
| `rare_early_by_facet:<facet>` | Rare achievements early in `<facet>` | ratio | `trajectory` | observed | games in facet with a value | median `rare_early_share` |
| `franchise_run:<n>` | `"{Stem title-cased}: {k} games between {Mon YYYY} and {Mon YYYY}"` | games | `trajectory` | observed | k | `app_ids` = the run's app ids; limitation `"Series grouping uses a name stem, not a verified series key"`; n from 1 in order of `started` |
| `adoption_days_since_release` | Days from release to first play | days | `none` | unknown | 0 | always None; limitation `"Release dates are unavailable"` |
| `first_plays:<year>:<source>` | New games started in `<year>` on `<source>` | games | `trajectory` | observed | count | one per non-zero bucket |
| `mode_lift:<label>` | `"{Label copy} trophies: share earned vs share available"` | ratio | `playstation_trophy` | observed | earned with that label | `earned_share / defined_share` over PSN games whose trophies have text; emitted only when those games together have ≥ 10 defined trophies and the label has ≥ 1 defined; value capped at 10.0 |
| `mode_unknown_share` | Trophies with no mode label | ratio | `playstation_trophy` | observed | earned labelled-or-not | share of earned PSN trophies with `labels == ()` |
| `rejected_unlock_events` | existing id; now includes PSN | events | `connected_unlock` | observed | | emitted here, removed from the builder's own list in Task 8 |
| `unmapped_trophy_events` | Earned trophies with no resolvable game | events | `playstation_trophy` | observed | | |

Label copy per archetype (used in labels above and by the frontend): `front_loaded_long_tail` → "finished the list fast, kept playing for years"; `return_deepening` → "came back later for the rare ones"; `linear_paced` → "played in order at a steady pace"; `slow_burn` → "long slow burn"; `single_touch` → "barely touched". Export as `ARCHETYPE_COPY: Mapping[str, str]`.

- [ ] **Step 1: Write the failing tests**

```python
from hyperion.profile.trajectory import ARCHETYPE_COPY, trajectory_observations

def observations_by_id(refs):
    return {r.evidence_id: r for r in refs}

def test_measured_and_window_observations():
    m = MeasuredPlay("psn", "app:1", 31165, 309, NOW - 3000 * D, NOW, ())
    t = game_trajectory(facts(hours_by_source={"psn": 519.4}), [], [], [m], as_of=NOW)
    refs = observations_by_id(trajectory_observations([t], {t.game_key: trajectory_archetype(t)}, play_sequence([t]),
        as_of=NOW, steam_windows=[(NOW - 2 * D, NOW - D, 90)], window_history_days=12, rejected_events=0, unmapped_trophy_events=0))
    assert refs["measured_mean_session_minutes"].detail["value"] == 100.9
    assert refs["measured_mean_session_minutes"].detail["source_class"] == "measured"
    assert refs["measured_session_count"].detail["value"] == 309
    assert refs["steam_play_windows"].detail["value"] is None
    assert "Fewer than 30 days of sync history" in refs["steam_play_windows"].detail["limitations"]
    assert refs["adoption_days_since_release"].detail["value"] is None

def test_window_median_after_thirty_days():
    refs = observations_by_id(trajectory_observations([], {}, play_sequence([]), as_of=NOW,
        steam_windows=[(NOW - 3 * D, NOW - 2 * D, 30), (NOW - 2 * D, NOW - D, 90), (NOW - D, NOW, 60)],
        window_history_days=45, rejected_events=0, unmapped_trophy_events=0))
    assert refs["steam_play_windows"].detail["value"] == 3
    assert refs["steam_play_window_median_minutes"].detail["value"] == 60

def test_archetype_mix_and_franchise_run_observations():
    rates = list(range(95, 5, -2))[:42]
    def fighter(i):
        events = [ev(f"app:{i}", NOW - 1947 * D + timedelta(hours=8 * j), r) for j, r in enumerate(rates[:38])]
        return game_trajectory(facts(f"app:{i}", app_id=i, name=f"Street Fighter {i}", hours_by_source={"steam": 124.8}),
                               events, [DefinedAchievement("steam", f"app:{i}", r) for r in rates], [], as_of=NOW)
    ts = [fighter(1), fighter(2)]
    calls = {t.game_key: trajectory_archetype(t) for t in ts}
    refs = observations_by_id(trajectory_observations(ts, calls, play_sequence(ts), as_of=NOW, steam_windows=[], window_history_days=None, rejected_events=0, unmapped_trophy_events=0))
    assert refs["archetype_mix:traditional_2d_fighter:front_loaded_long_tail"].detail["value"] == 2
    assert refs["archetype_mix:all:front_loaded_long_tail"].detail["value"] == 2
    assert refs["archetype_games_classified"].detail["value"] == 2
    assert refs["franchise_run:1"].detail["value"] == 2 and refs["franchise_run:1"].app_ids == (1, 2)
    assert ARCHETYPE_COPY["front_loaded_long_tail"] in refs["archetype_mix:traditional_2d_fighter:front_loaded_long_tail"].detail["label"]

def test_mode_lift_needs_ten_defined_and_text():
    from dataclasses import replace
    defined = [DefinedAchievement("psn", "app:1", 50)] * 12
    # Adapters (Task 7) set event.labels; here they are set directly.
    labelled = [replace(ev("app:1", NOW - i * D, 50, "psn", "Win a ranked match"), labels=("online-competitive",)) for i in range(6)]
    t = game_trajectory(facts(), labelled, defined, [], as_of=NOW)
    refs = observations_by_id(trajectory_observations([t], {t.game_key: trajectory_archetype(t)}, play_sequence([t]),
        as_of=NOW, steam_windows=[], window_history_days=None, rejected_events=0, unmapped_trophy_events=0,
        defined_labels={"app:1": {"online-competitive": 3}}))
    assert refs["mode_lift:online-competitive"].detail["value"] == 4.0   # earned share 6/6 vs defined share 3/12
```

The last test fixes one more parameter: `defined_labels: Mapping[GameKey, Mapping[str, int]]` (labels counted over *defined* PSN trophies per game) — add it to the signature with default `{}`.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_trajectory.py -q -k observations`
Expected: FAIL with `ImportError: cannot import name 'trajectory_observations'`

- [ ] **Step 3: Implement `ARCHETYPE_COPY` and `trajectory_observations`**

`defined_share` for a label = `defined_labels[game][label] / defined_by_source["psn"]` summed over games; `earned_share` = earned events with that label / earned PSN events with text. Round values to 1 decimal for minutes/ratios as `observation` callers elsewhere do.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_trajectory.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/trajectory.py backend/tests/profile/test_trajectory.py
git commit -m "feat(profile): player-level play-trajectory observations as evidence refs"
```

---

### Task 7: Source adapters for Steam and PlayStation evidence

**Files:**
- Create: `backend/src/hyperion/profile/trajectory_sources.py`
- Test: `backend/tests/profile/test_trajectory_sources.py`

**Interfaces:**
- Consumes: `PlayerUnlock`, `GameAchievementPct`, `OwnedGame`, `PsnEvidence`, `ActivityObservation` (`hyperion.models.recommendation_event`), `ConnectedProjection` (`hyperion.profile.connected`), `label_mode` (Task 1), Task 2 dataclasses.
- Produces (pure unless marked SQL):
  - `steam_unlock_events(achievements: Sequence[PlayerUnlock], percentages: Sequence[GameAchievementPct]) -> tuple[tuple[UnlockEvent, ...], tuple[DefinedAchievement, ...]]` — `game_key=f"app:{source_game_key}"`, only `source == "steam"` rows with decimal keys; `rarity_pct` from the matching percentage row; `text=None`; `labels=()`.
  - `trophy_game_keys(projection: ConnectedProjection) -> Mapping[str, GameKey]` — title source key (`trophy2:NPWR…`) → game key: via `projection.trophies.represented[title_key]` → first represented game source key → `history.games` entry (`app:<app_id>`) or `history.native_games` entry (`source_id`); else a native game whose `source_keys` contains `"trophy-title:" + title_key` → its `source_id`; else absent.
  - `psn_unlock_events(rows: Sequence[PsnEvidence], game_keys: Mapping[str, GameKey]) -> tuple[tuple[UnlockEvent, ...], tuple[DefinedAchievement, ...], Mapping[GameKey, Mapping[str, int]], int]` — `rows` are kinds `earning` and `definition`; join on `source_key`; event when `data["earned"] is True` and `earnedDateTime` parses; `rarity_pct = float(data["trophyEarnedRate"])` when present; `tier = trophyType`; `text = f"{trophyName}: {trophyDetail}"`; `labels = label_mode(trophyName, trophyDetail, hidden=bool(trophyHidden))`; the mapping is defined-label counts per game; the int is earned trophies whose `title_key` has no game key (unmapped).
  - `psn_measured_play(projection: ConnectedProjection) -> tuple[MeasuredPlay, ...]` — one per `history.games` (`app:<id>`) and per `native_games` (`source_id`), from the game rows behind each (`projection.game_rows` matched by `source_keys`): `total_minutes = max playtime_seconds // 60`, `session_count = sum(playCount)` over member rows when all present else None, `first_played = min(firstPlayedDateTime)`, `last_played = max(lastPlayedDateTime)`.
  - `steam_play_windows(rows: Sequence[ActivityObservation]) -> tuple[tuple[tuple[datetime, datetime, int], ...], int | None]` — after sorting by `(app_id, observed_at)`, windows `(previous.observed_at, row.observed_at, after - before)` for consecutive `playtime_increased` rows of the same app where the gap ≤ 48 h and `after > before`; second value is `(max - min observed_at).days` over all rows, None when < 2 rows.
  - `game_facts(games: Sequence[OwnedGame], features: Mapping[int, CatalogFeatureData], projection: ConnectedProjection) -> tuple[GameFacts, ...]` — Steam: every owned app with `playtime_forever > 0` plus every app with an event (caller merges); `hours_by_source["steam"] = playtime_forever / 60`; `last_played = rtime_last_played`. PSN matched games add `hours_by_source["psn"]` and `last_played = max(...)`, `first_played` from measured. Native PSN games: key `source_id`, `app_id=None`, facets/name from `ExternalGameSource`.
  - **SQL:** `load_trophy_rows(session, steam_id, generation: UUID) -> tuple[PsnEvidence, ...]` (kinds `earning`, `definition`; same `PsnConnection` + `auth_generation` fences as `connected.load_connected_projection`) and `load_activity_rows(session, steam_id, generation: UUID) -> tuple[ActivityObservation, ...]` (`kind == "playtime_increased"`, ordered by `app_id, observed_at`).

- [ ] **Step 1: Write the failing tests**

```python
from datetime import UTC, datetime, timedelta
from hyperion.models.psn import PsnEvidence
from hyperion.models.recommendation_event import ActivityObservation
from hyperion.profile.connected import ConnectedGame, ConnectedHistory, ConnectedProjection
from hyperion.profile.playstation_trophies import TrophyTitleClassification
from hyperion.profile.trajectory_sources import psn_unlock_events, steam_play_windows, trophy_game_keys
NOW = datetime(2026, 10, 19, tzinfo=UTC)
H = timedelta(hours=1)

def psn(kind, key, **data):
    return PsnEvidence(kind=kind, source_key=key, observed_at=NOW, data=data)

def projection():
    history = ConnectedHistory(games=(ConnectedGame(357190, 13600.0, NOW, NOW, ("CUSA01234_00",)),))
    trophies = TrophyTitleClassification((), {"trophy2:NPWR00001_00": (("CUSA01234_00", True),)})
    return ConnectedProjection(history=history, trophies=trophies)

def test_title_maps_to_catalog_app_key():
    assert trophy_game_keys(projection()) == {"trophy2:NPWR00001_00": "app:357190"}

def test_earned_trophies_become_labelled_events_and_unmapped_are_counted():
    rows = [
        psn("definition", "trophy2:NPWR00001_00:1", title_key="trophy2:NPWR00001_00", trophyName="Indestructible",
            trophyDetail="Get a 5-game win streak in Ranked Match.", trophyType="silver", trophyHidden=False),
        psn("earning", "trophy2:NPWR00001_00:1", title_key="trophy2:NPWR00001_00", earned=True,
            earnedDateTime="2017-10-07T20:11:00Z", trophyEarnedRate="7.8", trophyType="silver"),
        psn("earning", "trophy2:NPWR00001_00:2", title_key="trophy2:NPWR00001_00", earned=False, trophyEarnedRate="55.0", trophyType="bronze"),
        psn("earning", "trophy2:NPWR09999_00:1", title_key="trophy2:NPWR09999_00", earned=True, earnedDateTime="2018-01-01T00:00:00Z", trophyEarnedRate="1.0", trophyType="gold"),
    ]
    events, defined, defined_labels, unmapped = psn_unlock_events(rows, {"trophy2:NPWR00001_00": "app:357190"})
    assert len(events) == 1 and events[0].labels == ("online-competitive",) and events[0].rarity_pct == 7.8
    assert events[0].at == datetime(2017, 10, 7, 20, 11, tzinfo=UTC)
    assert len(defined) == 2 and defined_labels == {"app:357190": {"online-competitive": 1}}
    assert unmapped == 1

def test_windows_skip_long_gaps_and_report_history_days():
    def obs(app, at, before, after):
        return ActivityObservation(steam_id=1, app_id=app, kind="playtime_increased", before_value=before, after_value=after, observed_at=at)
    rows = [obs(1, NOW - 40 * timedelta(days=1), 0, 10000), obs(1, NOW - 2 * H, 10000, 10030), obs(1, NOW, 10030, 10090), obs(2, NOW - H, 5, 5)]
    windows, days = steam_play_windows(rows)
    assert windows == ((NOW - 2 * H, NOW, 60),)
    assert days == 40
```

Add one SQL test in `backend/tests/profile/test_builder_sql.py` style (fixture `db_session`): insert a `User`, `PsnConnection`, two `PsnEvidence` rows (one earning, one definition) and one `ActivityObservation` for steam_id 1, plus the same for steam_id 2, and assert `load_trophy_rows` / `load_activity_rows` return only player 1's rows. Name it `test_trajectory_loaders_are_account_fenced`.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_trajectory_sources.py -q`
Expected: FAIL with `ModuleNotFoundError: hyperion.profile.trajectory_sources`

- [ ] **Step 3: Implement the adapters in `profile/trajectory_sources.py`**

Parse ISO stamps with `datetime.fromisoformat(value.replace("Z", "+00:00"))`, as `connected._time` does; reject naive. Use `hyperion.auth.models.User` to resolve the generation when the caller passes none, mirroring `load_connected_projection`.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/profile/test_trajectory_sources.py tests/profile/test_builder_sql.py -q`
Expected: PASS (the SQL test requires the disposable database)

- [ ] **Step 5: Commit**

```bash
git add backend/src/hyperion/profile/trajectory_sources.py backend/tests/profile/test_trajectory_sources.py backend/tests/profile/test_builder_sql.py
git commit -m "feat(profile): trajectory source adapters for Steam unlocks, PSN trophies and sync windows"
```

---

### Task 8: Builder integration, version bump, contract fixture

**Files:**
- Modify: `backend/src/hyperion/profile/builder.py`
- Modify: `docs/contracts/fixtures/evidence-v1.json` (regenerated)
- Test: `backend/tests/profile/test_evidence.py`, `backend/tests/profile/test_builder_sql.py`

**Interfaces:**
- `TrajectoryInputs` frozen dataclass in `trajectory_sources.py`: `connected_facts: tuple[GameFacts, ...] = ()`, `connected_events: tuple[UnlockEvent, ...] = ()`, `connected_defined: tuple[DefinedAchievement, ...] = ()`, `connected_measured: tuple[MeasuredPlay, ...] = ()`, `defined_labels: Mapping[GameKey, Mapping[str, int]] = {}`, `unmapped_trophy_events: int = 0`, `activity_rows: tuple[ActivityObservation, ...] = ()`.
- `build_profile_from_data(..., trajectory_inputs: TrajectoryInputs | None = None)` — new keyword, default None behaves as empty inputs. It: builds Steam `GameFacts` (played apps plus apps with events; an app with events but no catalog row gets `name=str(app_id)`, `facets=()`, `hltb_main_hours=None`) and Steam events/defined from `achievements`/`percentages`; merges with the connected inputs by `game_key` (facts merge `hours_by_source`, keep max `last_played`); runs `valid_events`, `game_trajectory` per key, `trajectory_archetype`, `play_sequence`, `steam_play_windows(activity_rows)`, `trajectory_observations`; **replaces** its current `rejected_unlock_events` observation with the one from `trajectory_observations`; passes **merged** events as `[(app_id or 0, e.at) ...]` to `unlock_distribution_evidence(..., source="connected_unlock" if any PSN events else "steam_unlock")` (that function reads timestamps only); appends every returned ref after the existing refs.
- It also appends one internal ref per trajectory: `EvidenceRef(evidence_id=f"game_trajectory:{game_key}", kind="game_trajectory", source="trajectory", app_ids=(app_id,) if app_id else (), observed_at=last_unlock_at, sample_size=total earned, coverage=None, strength="limited", detail={every GameTrajectory field with datetimes as isoformat strings and mappings as dicts, plus "archetype", "rule_id", "fired"})`. `profile_evidence_out` allowlists `kind == "observation"`, so these stay private; the snapshot dump (`TypeAdapter(...).dump_python(..., warnings="error")`) requires plain JSON values in `detail`.
- `build_evidence_profile`: switch `load_connected_history` to `load_connected_projection`; load trophy rows and activity rows via Task 7 loaders (generation from `User`); build `TrajectoryInputs` with `trophy_game_keys`, `psn_unlock_events`, `psn_measured_play`, `game_facts`; pass to `build_profile_from_data`. The later PSN section is unchanged.
- `BUILDER_VERSION = "evidence-v1.4.0-play-trajectory"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_builder_emits_trajectory_observations_with_unknowns_for_empty_inputs():
    out = profile_evidence_out(make_build(3).profile, "v")
    ids = {o["id"]: o for o in out["observations"]}
    assert ids["measured_mean_session_minutes"]["value"] is None
    assert ids["adoption_days_since_release"]["limitations"] == ["Release dates are unavailable"]
    assert ids["archetype_games_classified"]["value"] == 0
    assert "session_duration" in out["unavailable"]

def test_builder_classifies_steam_unlocks_and_keeps_distribution_ids():
    rates = list(range(95, 5, -2))[:42]
    unlocks = [PlayerUnlock(steam_id=1, source="steam", source_game_key="1", api_name=f"a{i}", achieved=True,
                            unlock_time=NOW - timedelta(days=1947) + timedelta(hours=8 * i), updated_at=NOW) for i in range(38)]
    unlocks += [PlayerUnlock(steam_id=1, source="steam", source_game_key="1", api_name=f"a{i}", achieved=False, updated_at=NOW) for i in range(38, 42)]
    pcts = [GameAchievementPct(app_id=1, api_name=f"a{i}", percent=r, updated_at=NOW) for i, r in enumerate(rates)]
    games = [OwnedGame(app_id=1, playtime_forever=7488, playtime_2weeks=0, rtime_last_played=NOW, updated_at=NOW)]
    catalog = [CatalogGame(app_id=1, name="Tekken 7", tags={"Fighting": 10, "3D Fighter": 5}, positive=10, negative=0, embedding=None, hltb_main_hours=None)]
    result = build_profile_from_data(1, games, unlocks, catalog, pcts, as_of=NOW, declared_inputs=PreferencesOut(),
                                     expected_encoder_version=None, current_owned_app_ids=frozenset({1}), tag_idf={})
    ids = {r.evidence_id: r for r in result.profile.evidence}
    assert ids["archetype_mix:all:front_loaded_long_tail"].detail["value"] == 1
    assert ids["first_plays:2021:steam"].detail["value"] == 1
    assert any(k.startswith("unlock_weekday:UTC:") for k in ids)
    assert ids["rejected_unlock_events"].source == "steam_unlock"
    assert ids["game_trajectory:app:1"].kind == "game_trajectory"
    assert ids["game_trajectory:app:1"].detail["archetype"] == "front_loaded_long_tail"
    assert "game_trajectory:app:1" not in {o["id"] for o in profile_evidence_out(result.profile, "v")["observations"]}
```

Extend `test_builder_sql.py::test_builder_queries_only_selected_player_and_all_supported_play_history` with: insert for steam_id 2 one `ActivityObservation` and assert player 1's `steam_play_windows` observation has `sample_size == 0`.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/profile/test_evidence.py -q -k builder_emits or classifies`
Expected: FAIL with `KeyError: 'measured_mean_session_minutes'`

- [ ] **Step 3: Implement the builder changes and bump `BUILDER_VERSION`**

- [ ] **Step 4: Regenerate the contract fixture**

Run from `backend`:

```bash
python -c "import json,pathlib;from tests.profile.test_evidence import make_build;from hyperion.profile.evidence import profile_evidence_out;p=pathlib.Path('../docs/contracts/fixtures/evidence-v1.json');p.write_text(json.dumps(profile_evidence_out(make_build(11, current=frozenset({1, 11})).profile,'synthetic-evidence-v1'),indent=2)+'\n',encoding='utf-8')"
```

Then inspect the diff: only additions of new observation ids (all `value: null` or `0`) and the `unavailable` list unchanged. The frontend imports this file in `src/test-fixtures/profile.ts`.

- [ ] **Step 5: Run the profile suite, lint, types**

Run: `python -m pytest tests/profile -q && python -m ruff check && python -m ruff format --check && python -m mypy`
Expected: all PASS, mypy 0 errors

- [ ] **Step 6: Commit**

```bash
git add backend/src/hyperion/profile/builder.py backend/src/hyperion/profile/trajectory_sources.py docs/contracts/fixtures/evidence-v1.json backend/tests/profile/test_evidence.py backend/tests/profile/test_builder_sql.py
git commit -m "feat(profile): emit play-trajectory evidence from the builder (evidence-v1.4.0)"
```

---

### Task 9: Profile page "How you play"

**Files:**
- Modify: `frontend/src/lib/profile-api.ts` (`source_class` union + validator list gain `"measured"`)
- Modify: `frontend/src/components/profile-evidence.tsx`
- Test: `frontend/src/components/profile-evidence.test.tsx`

**Interfaces:**
- Consumes the observation ids from Task 6 exactly as listed there.
- Produces a `<section aria-label="How you play">` rendered between "Your gaming history" and "Strongest interests", only when at least one of its rows has a non-null value. Rows, in order, each omitted when its observation is missing or null:
  1. `measured_mean_session_minutes` → "Typical PlayStation session: {duration} ({sample_size} games)" where `duration` is `{value/60 to one decimal} hours` when value ≥ 60, else `{value} minutes`.
  2. `measured_session_count` → "PlayStation sessions recorded: {value}".
  3. `steam_play_window_median_minutes` → "Steam play between syncs (median): {value} minutes".
  4. Archetypes: group `archetype_mix:<facet>:<label>` by facet (skip `all`); for each facet keep only the observation with the highest count and render its `label` verbatim followed by " ({count} games)". Up to 6 facets, by count desc. No facet-name lookup is needed; the backend label already starts with the facet name.
  5. `franchise_run:<n>` → the observation `label` verbatim, up to 4.
  6. `mode_lift:<label>` → shown when value ≥ 1.5 and `sample_size ≥ 10`: "{Label copy}: {value}× your share of what's available".
  7. `first_plays:<year>:<source>` → a compact two-column table "Year · Steam · PlayStation" for years with any count, newest first, max 12 rows.
- `sourceLabels.measured = "Measured"`; `sourceNames` gains `playstation_play_history: "PlayStation play counts and durations"`, `playstation_trophy: "PlayStation trophies"`, `steam_activity: "Steam playtime changes between syncs"`, `connected_unlock: "Steam and PlayStation unlock times"`, `trajectory: "Patterns across your unlock history"`.
- Everything else stays in the existing Advanced details observation grid automatically.

- [ ] **Step 1: Write the failing tests**

```tsx
import { validateEvidenceProfile } from "@/lib/profile-api";

function trajectoryProfile() {
  const p = richProfileFixture();
  const sample = p.evidence.observations.find((o) => o.id === "library_engagement_breadth")!;
  p.evidence.observations.push(
    { ...sample, id: "measured_mean_session_minutes", label: "Typical PlayStation session", value: 100.9, unit: "minutes", source: "playstation_play_history", source_class: "measured", sample_size: 12 },
    { ...sample, id: "measured_session_count", label: "PlayStation sessions recorded", value: 2314, unit: "sessions", source: "playstation_play_history", source_class: "measured", sample_size: 12 },
    { ...sample, id: "archetype_mix:traditional_2d_fighter:front_loaded_long_tail", label: "Traditional 2D fighters: finished the list fast, kept playing for years", value: 6, unit: "games", source: "trajectory", source_class: "inferred", sample_size: 8 },
    { ...sample, id: "archetype_mix:traditional_2d_fighter:slow_burn", label: "Traditional 2D fighters: long slow burn", value: 1, unit: "games", source: "trajectory", source_class: "inferred", sample_size: 8 },
    { ...sample, id: "franchise_run:1", label: "Resident Evil: 5 games between Aug 2016 and Feb 2017", value: 5, unit: "games", source: "trajectory", source_class: "observed", sample_size: 5 },
    { ...sample, id: "mode_lift:online-competitive", label: "Online competitive trophies: share earned vs share available", value: 2.1, unit: "ratio", source: "playstation_trophy", source_class: "observed", sample_size: 40 },
    { ...sample, id: "first_plays:2018:playstation", label: "New games started in 2018 on playstation", value: 9, unit: "games", source: "trajectory", source_class: "observed", sample_size: 9 },
    { ...sample, id: "first_plays:2018:steam", label: "New games started in 2018 on steam", value: 2, unit: "games", source: "trajectory", source_class: "observed", sample_size: 2 },
  );
  return p;
}

describe("how you play", () => {
  it("shows measured, archetype, run, lift and timeline rows and hides unknowns", () => {
    render(<ProfileEvidence profile={trajectoryProfile()} />);
    const section = screen.getByRole("region", { name: "How you play" });
    expect(within(section).getByText(/Typical PlayStation session: 1.7 hours \(12 games\)/)).toBeVisible();
    expect(within(section).getByText(/PlayStation sessions recorded: 2,314/)).toBeVisible();
    expect(within(section).getByText(/Traditional 2D fighters: finished the list fast, kept playing for years \(6 games\)/)).toBeVisible();
    expect(within(section).queryByText(/long slow burn/)).toBeNull();
    expect(within(section).getByText("Resident Evil: 5 games between Aug 2016 and Feb 2017")).toBeVisible();
    expect(within(section).getByText(/Online competitive trophies: 2.1× your share/)).toBeVisible();
    expect(within(section).getByText("2018")).toBeVisible();
  });
  it("renders no section when every trajectory value is unknown", () => {
    render(<ProfileEvidence profile={richProfileFixture()} />);
    expect(screen.queryByRole("region", { name: "How you play" })).toBeNull();
  });
  it("accepts the measured source class", () => {
    const p = trajectoryProfile();
    expect(validateEvidenceProfile(p).evidence.observations.some((o) => o.source_class === "measured")).toBe(true);
  });
});
```

- [ ] **Step 2: Run to verify failure**

Run: `pnpm test -- profile-evidence` (from `frontend`)
Expected: FAIL (no region named "How you play"; validator rejects `measured`)

- [ ] **Step 3: Implement the section and the `measured` additions**

- [ ] **Step 4: Run frontend verification**

Run: `pnpm test && pnpm typecheck && pnpm lint && pnpm format:check && pnpm build`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/profile-api.ts frontend/src/components/profile-evidence.tsx frontend/src/components/profile-evidence.test.tsx
git commit -m "feat(profile-ui): How you play section from measured and trajectory evidence"
```

---

### Task 10: Real-library read, preview script, handoff

**Files:**
- Create: `backend/scripts/preview_trajectory.py`
- Modify: `CLAUDE.md` (private-release; a short "Play trajectory (2026-10-19 handoff)" section after the GOG lane section)

**Interfaces:**
- `python scripts/preview_trajectory.py --steam-id <id>` prints, read-only: one line per `game_trajectory:*` ref (`name | sources | archetype | rule_id | earned/defined per source | span_d | tail_d | hours | x_hltb | rho | rare_early | sessions | mean_min`) sorted by hours desc, then every `franchise_run:*` observation, then every other player-level observation (`id | value | sample_size | source_class`). It calls `build_evidence_profile(session, steam_id, as_of=datetime.now(UTC), declared_inputs=PreferencesOut(), expected_encoder_version=None, current_owned_app_ids=None)` and reads everything from `result.profile.evidence` (helper `trajectory_report(profile: PlayerProfile) -> str`; no DB writes).

- [ ] **Step 1: Write the script**

- [ ] **Step 2: Run it against the author's data**

The private Postgres has no published host port. Run either inside the private stack (`docker compose --env-file "$PRIVATE_ENV_FILE" -p "$PROJECT" -f infra/docker-compose.yml -f infra/docker-compose.private.yml run --rm api python scripts/preview_trajectory.py --steam-id 76561198000001001`, after the image includes this branch) or on the host against a guarded disposable database loaded from a privacy export. Record the exact command used.

Expected, by eye against spec §2.1 (this is the acceptance for the whole plan):
- TEKKEN 7, GUILTY GEAR -STRIVE-, Street Fighter V → `front_loaded_long_tail`
- Game of Thrones - A Telltale Games Series, The Walking Dead: Season Two → `linear_paced`
- Sid Meier's Civilization VI → `return_deepening`
- Baldur's Gate 3 → `slow_burn`
- a `franchise_run` for `resident evil` with ≥ 4 games starting Aug 2016
- `measured_mean_session_minutes` between 60 and 110; `measured_session_count` > 2,000
- `mode_lift:online-competitive` ≥ 1.5
- no archetype or label text containing dropped, bounced or abandoned
- `first_plays:2018:playstation` + `first_plays:2019:playstation` + `first_plays:2020:playstation` ≥ 10 and the Steam counts for those years ≤ 3

If any line disagrees, adjust the constant in `_RULES` (Task 3) with a comment naming the game that moved it, re-run the profile tests, and re-run the read. Do not touch the archetype order.

- [ ] **Step 3: Save the read**

Write the printed report (names only, no identifiers beyond app ids) to `docs/superpowers/execution/2026-10-19-play-trajectory/real-library-read.md` with the date and the command.

- [ ] **Step 4: Handoff section in `CLAUDE.md`**

Five lines: modules added, builder version, the `measured` source class, where the real-library read lives, and that reasons/ranking flags are not implemented (pilot flags still raise).

- [ ] **Step 5: Full verification and commit**

Run from `backend`: `python -m pytest -q && python -m ruff check && python -m ruff format --check && python -m mypy`; from `frontend`: `pnpm test && pnpm typecheck && pnpm lint && pnpm build`.
Expected: all PASS.

```bash
git add backend/scripts/preview_trajectory.py docs/superpowers/execution/2026-10-19-play-trajectory/real-library-read.md CLAUDE.md
git commit -m "chore(profile): trajectory preview script, real-library read and handoff"
```

---

## Out of scope for this plan (follow-up plans)

- Decision-reason codes behind `play_trajectory_reasons` and ranking features behind `play_trajectory_ranking` (spec §4.6 steps 2 and 3), with the R6 ablation.
- Steam achievement text ingestion (`GetSchemaForGame` for owned games), release dates on `hyperion_releases`, IGDB series keys (spec §4.7).
- Updating `main`'s `CLAUDE.md` to say the engine lives on `codex/playstation-ingestion`.
