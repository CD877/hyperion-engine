# Hyperion — Master Execution Plan

**v1.0 (2026-07-02) · Altitude: full map — base camp through the stars.**
Supporting docs: [`PM_BRIEF.md`](PM_BRIEF.md) (Stage A–C gates — still authoritative for money/gate criteria), [`SECURITY.md`](SECURITY.md) (posture), [`../CLAUDE.md`](../CLAUDE.md) (session handoff + locked decisions).
Ground-truth rule (imported from Sentinel): **always ground-truth a "next" item against `git log origin/main` + the live DB before building.** Merged status is tracked row-by-row below as PRs land.

---

## §0 North star

**Hyperion models how players play, not what they own.** Session rhythm, binge shape, completion curves, difficulty appetite, mode preference, franchise trajectory — across every platform a player has ever played on. The consumer product (recommendations, DNA card, decision report) is the surface; **the durable asset is the playstyle graph**: the only dataset that can say *"this player is an online-competitive fighting-game player who binges 4X campaigns on Sunday nights and never goes backward in a series"* — and prove it from unlock telemetry.

Three product theses, each falsifiable against the author's own library:

- **T1 — Behavioural traits beat taste similarity** (shipped: the 80/20 playstyle scorer; validated when the fingerprint surfaced 1,370h of fighting games that tag-similarity missed).
- **T2 — Mode-of-play is legible in achievement text.** "Win 10 ranked matches" unlocked across five fighters ⇒ the player plays fighters *online*; MK1's recommendation reason should say so. No store-data recommender can express this. (WS2)
- **T3 — Franchises have direction.** 500h in Civ V+VI ⇒ never surface Civ II — but *do* surface remaster collections and still-alive classics, and treat "you loved Civ IV → Civ VI exists" as a first-class positive edge. Nobody has published sequel-aware recommendation; this is greenfield. (WS3)

**Efficacy before reach** (Sentinel's axiom, transplanted): no workstream below matters if the recommendations don't change what one real player buys and plays. The Stage A gate stays sovereign.

---

## §1 Where we are (2026-07-02)

Fork reunified at `3152b2e`; schema = code = alembic `0009`; mypy/ruff clean; 441 tests green; product smoke verified against the real library. Decision Report + `recommendation_feedback` (the gate instrument) live. IGDB canonical-ID code written, **blocked only on Twitch app credentials — the single critical-path credential for WS2/WS3/WS5.** Local main awaits `git push`. Stage A gate: 1/3 acted-on picks (Halo Wars); five fighting picks are live candidates.

---

## §2 Horizon map

| Horizon | What it is | Gate to advance | Maps to |
|---|---|---|---|
| **H1 — Prove the engine** (now → ~M2) | Stage A gate + the two engine theses (T2 semantics, T3 franchise) built and validated on the author's library. Steam-only, single-user. | PM_BRIEF Stage A gate (≥3 acted picks) **plus** T2/T3 pass the real-library read | WS1–WS3 |
| **H2 — Prove the reach** (~M2 → M9) | Profile productionised, multi-tenant, public launch, Pro tier; cross-platform ingestion ladder climbs (RA → Xbox → PSN → GOG → companion channel). | PM_BRIEF Stage B: 5k–15k free, 2–4% Pro, $500–2k/mo | WS4–WS6, WS8 |
| **H3 — Prove the asset** (M10+) | The learning loop compounds; the playstyle graph becomes queryable; B2B API + aggregate insights + embeddable widgets. | PM_BRIEF Stage C: one $2k/mo API customer by M15 | WS7, WS9 |
| **H4 — The stars** (conditional on H3) | The cross-platform playstyle identity layer: portable "gamer DNA" (user-owned, consent-first), publisher pre-launch audience modeling, session-telemetry ingestion (Riot/Bungie-class) making Hyperion the behavioural layer *live-service games consult before design decisions*. | Not gated yet — earns a dated plan only if H3 compounds | parked theses in §10 |

Gates are honest stop points. A failed gate means rework or park, not push on.

---

## §3 Review protocol

Adapted from Sentinel §1 (Dennie drives Codex manually; there is no wired bot):

- **Verdict gate:** BLOCKER > NIT > MERGE. Verdict valid only for the reviewed head SHA.
- **Review Packet** emitted at every PR end, in a single copyable block (global preference), containing: PR/branch/SHA, objective, scope + non-goals, files, risk surfaces (ranking-affecting? schema? auth/privacy? money?), test counts, 3–5 "scrutinize" items for a zero-context reviewer, known debt accepted.
- **Routing:** Codex — routine implementation, refactors, tests, copy. Claude — ranking-affecting changes, schema/contracts, auth/privacy/security surfaces, billing, anything touching locked decisions.
- **The Hyperion-specific gate:** any ranking-affecting PR additionally requires the **real-library read** (run the recommender + decision report for `76561198000001001`, read the top-20) before merge. Green tests prove the math, not the product — this is the recurring bug class and the packet must state the read happened.

**Effort scale:** S ≤ 0.5 day · M = 1–2 days · L = 3–5 days (working time). **Model routing:** Haiku = mechanical/tight-spec · Sonnet = default · Opus = architectural/contracts/protected.

---

## §4 WS1 — Close Stage A (H1; mostly Dennie)

| # | Item | Owner | Status |
|---|---|---|---|
| 1.1 | `git push origin main` (6 commits) | ⚠ Dennie | pending |
| 1.2 | Task Scheduler weekly `just snapshot` (command prepared in handoff) | ⚠ Dennie | pending |
| 1.3 | Browser login → `/decision-report` click-through (also verifies auth fixes live) | ⚠ Dennie | pending |
| 1.4 | **THE GATE:** honest 10-card feedback pass, all 3 modes; ≥2 more acted-on picks | ⚠ Dennie | 1/3 |
| 1.5 | Triage ~15 dependabot branches (batch-merge GH Actions bumps; frontend majors individually) | Haiku · S | pending |

Nothing in WS2+ ships to a public user before 1.4 resolves — but WS2/WS3 *engineering* may proceed in parallel because they are themselves H1 validation work (they deepen the engine the gate is testing).

---

## §5 WS2 — Achievement Semantics Layer (T2: "the MK1 thesis")

The engine currently stores achievement `api_name` only. This workstream makes achievement *text* a first-class behavioural signal: classify every achievement in the catalog into a mode taxonomy, then read a player's **unlocked** distribution as a mode-preference vector.

**Taxonomy (9 classes):** `online-competitive · online-coop · local-multiplayer · story-campaign · collectible-completion · difficulty-challenge · grind-mastery · exploration · speedrun` — deliberately close to TrueAchievements' human-curated flag vocabulary (the industry's best labels; validation source, not data source — Cloudflare-walled). Prior art: Kwak WebSci'22 (378k PSN trophies, SRL+clustering — the methodological template), Hamari & Eranti 2011 (completion-logic decomposition), Cunha et al. 2024 (rarity decays ~exponentially within a game — legitimizes rarity-as-depth).

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 2.1 | `game_achievements` table (appid, api_name, display_name, description, hidden, global_pct, fetched_at) + migration; resumable `catalog achievements-schema` CLI over `GetSchemaForGame` (~19k calls, one overnight run, same retry/resume pattern as `tag_details`) | Sonnet | M | — | Codex |
| 2.2 | Regex/keyword pass 1 (`ranked\|matchmaking\|win \d+ online…` → labels); writes `label_heuristic` | Haiku | S | 2.1 | Codex |
| 2.3 | **Haiku Batch API labeling pass** — one request per game (title+tags+all achievements as context), structured-output 9-class enum + confidence, prompt-cached taxonomy prefix (sorted-key, same discipline as narrator). Whole-catalog cost ≈ **$30–60**; re-runs on taxonomy revision are a rounding error. Hidden achievements: classify on name, prior = story, flag low-confidence | Sonnet | M | 2.1 | **Claude** (contract + cost) |
| 2.4 | Resolution + storage: agree→accept; disagree→LLM wins, flagged; low-conf hidden→`unknown` (excluded from profile math, never polluting) | Sonnet | S | 2.2, 2.3 | Codex |
| 2.5 | **Mode-preference profile trait:** distribution of player's unlocked labels, IDF-weighted against catalog base rate (story unlocks ≈ no information; "Win 10 ranked" ≈ high information — the fingerprint logic transplanted). New `PlayerProfile` block | Sonnet | M | 2.4 | **Claude** (ranking-affecting) |
| 2.6 | Scorer + decision-report integration: playstyle scorer gains a mode-match component; `why_this_fits` can say *"you play fighters online — MK1's ranked ladder fits how you play"*; mode facet feeds `preferences.py` | Sonnet | M | 2.5 | **Claude** (ranking-affecting) |
| 2.7 | **Rarity-depth traits** (independent, cheap): per-game depth percentile (rarest unlock reached on the exponential curve) + rarity appetite (median global % of unlocks) as difficulty_seeker corroborator. Within-game percentile only — never compare raw % across games | Sonnet | S | 2.1 | Codex |
| 2.8 | Validation harness: stratified 300–500 hand-label sample (target ≥85% precision on the two online classes), TA cross-check on ~20 shared Xbox/Steam titles (manual), **real-user smoke: the author's 2,833 unlocks must light up online-competitive-fighting or the math is wrong** | Sonnet | M | 2.6 | **Claude** |

Portability: classifier is text-in/label-out — PSN trophy and Xbox achievement text flow through the same pipe when WS5 lands. At 80k catalog (WS8): ~$125 to relabel.

---

## §6 WS3 — Franchise Intelligence (T3: "the Civ thesis")

No published prior art on sequel-aware recommendation (verified; nearest is McAuley KDD'15 substitutes/complements). Rule-based now, structured so a supersession graph falls out later.

**Signals** (offline, onto `catalog_games` + a small `game_series` table): `series_id` (IGDB franchise/collection; Wikidata P179/P1545 overlay for gaps — CC0), `series_position` (mainline entries = `game_type=main_game ∧ version_parent=null`, ordered by `first_release_date`; spinoff ambiguity patched by curated overlay), `reissue_of` (IGDB `version_parent`/`remakes`/`remasters`/`game_type` first, name-regex fallback), liveness = SteamSpy `ccu` (persist it — already in the seed payload) + `reviews_90d` (keyless `appreviews?filter=recent` endpoint, add to weekly snapshot) + keyless `GetNumberOfCurrentPlayers` spot-checks.

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 3.1 | Extend `catalog/igdb.py` fetch: franchise/collection, game_type, version_parent/remakes/remasters, first_release_date — **same pass as canonical-ids** (one credential, one backfill run). Measure remaster fill-rate + PSN/Xbox uid formats while at it (§9 verify list) | Sonnet | M | ⚠ Twitch creds | **Claude** (schema) |
| 3.2 | `game_series` derivation + `series_position`; curated overlay file for ambiguous franchises (Civ:BE, Civ Rev out of mainline) | Sonnet | M | 3.1 | Codex |
| 3.3 | Liveness ingestion: persist `ccu`, add `reviews_90d` collector to snapshot job | Haiku | S | — | Codex |
| 3.4 | **`franchise_direction_factor`** — multiplicative, pre-normalisation (same locked slot as facet preferences): never penalize forward; backward decays `0.5^gap` floored at 0.05 (never hard-filtered); reissue exemption at 1.0 with reason; liveness override capped at 0.85 with reason ("older entry, community still active"); release-gap ≥8y counts as +1 generation (mechanical-break proxy). Reasons feed `templates.risk`/`why_this_fits`; verdict precedence untouched | Sonnet | M | 3.2, 3.3 | **Claude** (ranking-affecting) |
| 3.5 | **Forward supersession as a feature:** "you loved Civ IV+V → Civ VI" becomes an explicit BUY_OR_WISHLIST reason; directed `superseded_by` edges materialized (the graph v2, McAuley-style typed relation) | Sonnet | M | 3.4 | **Claude** |
| 3.6 | Validation: real-library read — Civ II/III must vanish for this player, Capcom Fighting Collection + Brood War Remastered must survive, MK9 must not chase MK1. Tune liveness thresholds as catalog percentiles, not absolutes | Sonnet | S | 3.4 | — |

---

## §7 WS4 — Profile productionisation (H2 precondition)

| PR | Scope | Model | Effort | Reviewer |
|---|---|---|---|---|
| 4.1 | Persist `PlayerProfile` (Postgres row, versioned) + profile-service seam between routes and builder | Opus | L | **Claude** (architectural) |
| 4.2 | Rebuild triggered by ingestion events, not per-request; staleness TTL fallback | Sonnet | M | Codex |
| 4.3 | IDF cache invalidation keyed on catalog version; kill remaining process-lifetime caches | Sonnet | S | Codex |
| 4.4 | Hygiene sweep (review-findings debt): dead config knobs, duplicated `fake_redis` fixtures, frontend `DEMO_PROFILE`/unused deps/duplicate CSRF helper in `api.ts`, shared `<ErrorState/>` | Haiku | M | Codex |

---

## §8 WS5 — Cross-platform ingestion ladder (the unification answer)

The industry pattern (Exophase/TrueAchievements/PSNProfiles/GG.deals, verified): nobody has official cross-platform APIs. Winners combine **(1)** official Steam API, **(2)** tolerated unofficial PSN/Xbox endpoints read via service accounts against *public profiles* (no user credential handover), **(3)** a local companion channel for platforms with no public surface. Hyperion's schema already anticipates this (`player_unlocks.source`, `platform_identities`, `igdb_game_id`). Climb in feasibility order — each rung shippable alone:

| Rung | Source | What we get | Mechanism | User friction | PRs (model·effort) |
|---|---|---|---|---|---|
| 5.1 | **Steam extras** | per-OS/Deck playtime splits, sharpened `rtime_last_played`, `GetUserStatsForGame` where present; handle "playtime private" ⇒ 0-with-achievements = *hidden not unplayed* | official, current key | none | Sonnet·S |
| 5.2 | **RetroAchievements** | unlocks with timestamps **+ hardcore/softcore split** (a genuine difficulty-appetite signal no other source has) | official public API, dev key | username only | Sonnet·S |
| 5.3 | **Xbox** | achievements w/ `timeUnlocked`, **minutes played**, last-played | OpenXBL broker (150 req/hr free → paid tiers); evaluate self-brokered `xbox-webapi-python` at scale | gamertag + "game history = Everybody" | Sonnet·M + Opus·S (adapter contract) |
| 5.4 | **PSN** | trophies w/ `earnedDateTime` + rarity, **played-games list with playtime** (only console with 3rd-party-reachable playtime) | `psn-api` pattern: **our service-account NPSSO** reads public profiles; NPSSO rotates ~2-monthly (ops runbook, alerting) | online ID + trophies public | Sonnet·M + Opus·S (identity/verification) |
| 5.5 | **GOG** | achievements w/ timestamps + **sessions endpoint** | unofficial Galaxy endpoints, stable for years; per-user OAuth-style token, long-lived refresh | GOG login link | Sonnet·M |
| 5.6 | **Companion channel** (Epic/EA/Ubisoft/local sessions) | library + locally-watched playtime + **real session boundaries** (better than unlock-inference, forward-only) | **GG.deals-validated pattern:** a Playnite extension (or export importer) uploads to our API; Playnite's MIT plugin source = the map of every launcher's local data | installs Playnite ext | Sonnet·L |
| 5.7 | **Match-API ecosystems** (Riot, Bungie) | full session telemetry — exact start/end, duration, queue/mode, per-match performance: the richest *session-rhythm* signal anywhere; upgrades binge/timing traits from inference to ground truth | official, tracker-friendly (personal → production keys) | Riot ID / OAuth | Sonnet·L (H3-adjacent) |
| — | Epic direct | achievements via approved OAuth app (Exophase precedent) | **verify dev-org approval first** (§9) | OAuth | parked until verified |
| — | Battle.net | WoW-shaped only | official OAuth | only for WoW-heavy users | opportunistic |
| — | EA / Ubisoft direct | scrape-grade / churning endpoints | reverse-engineered | — | **parked** — 5.6 covers them |
| — | Nintendo | no achievements exist; parental-controls playtime needs self-enrollment; documented bans | reverse-engineered + 3rd-party signing | very high | **out of scope**; Exophase-style friend-code activity log noted for someday |

**Cross-cutting PRs (the hard unification work):**

| PR | Scope | Model | Effort | Reviewer |
|---|---|---|---|---|
| 5.a | **Ingestion adapter contract:** `PlatformAdapter` interface (identity verify → library → unlocks → playtime), normalized into `player_unlocks`/`platform_identities`; per-source rate/retry/backfill semantics | Opus | M | **Claude** (contract) |
| 5.b | **Identity resolution + ownership proof:** verification-code-in-bio flow (industry-standard, tolerated), per-platform privacy-settings guidance UX | Sonnet | M | **Claude** (privacy) |
| 5.c | **Timestamp-repair pipeline** (the TrueAchievements lesson: even first-party feeds return corrupt/future timestamps): quarantine impossible values, source-priority merge on igdb_game_id collisions, never silently poison session inference | Sonnet | M | **Claude** (data integrity) |
| 5.d | **Cross-platform dedup semantics:** same game on 2 platforms = one taste signal, playtime summed, unlocks unioned by igdb_game_id; kills the "played it on PS5" blind spot *structurally* (manual exclusions become the fallback, not the mechanism) | Sonnet | M | **Claude** (ranking-affecting) |
| 5.e | Per-source trait scoping: behavioural traits aggregate across sources; Steam-only signals (global rarity %) stay scoped until per-platform equivalents land (PSN/Xbox expose rarity too — wire when adapters land) | Sonnet | S | Codex |

---

## §9 WS6 — Multi-tenancy & Stage B launch (H2)

SECURITY.md §7 checklist is the A→B gate (public-ingress hardening, GDPR export/erasure, prompt-injection posture for the narrator). Effort ratings here are coarser — these land after WS4 and will be re-sliced into a dated Phase plan when H2 opens.

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 6.1 | `steam_id` → task parameter everywhere (still a global setting in ingestion); per-user ingestion job model | Sonnet | M | 4.1 | **Claude** (contract) |
| 6.2 | Scheduled per-user ingestion queue (worker + retry + per-source rate budgets) | Sonnet | L | 6.1, 5.a | Codex |
| 6.3 | Onboarding UX: Steam OAuth signup → first-profile "maturing" flow → platform-link prompts | Sonnet | L | 6.1 | Codex |
| 6.4 | Stripe + Pro entitlements on the existing quota layer; graceful-degradation copy | Opus | L | — | **Claude** (billing = protected) |
| 6.5 | Public-ingress hardening per SECURITY.md §7 (WAF, CSP/HSTS, secrets rotation, audit trail) | Opus | M | — | **Claude** (security) |
| 6.6 | GDPR surface: export endpoint + erasure path (incl. per-platform linked data) | Sonnet | M | 6.1 | **Claude** (privacy) |
| 6.7 | Per-tenant observability: ingestion health, quota burn, per-source failure dashboards | Sonnet | M | 6.2 | Codex |
| 6.8 | Narrator prompt-injection posture (structured-data-only inputs, output sanitisation) — deferred SECURITY §5 item | Sonnet | S | — | **Claude** (security) |

## §9b WS7 — Learning loop (H3, the moat-builder)

`recommendation_feedback` becomes training signal; the hardcoded Dennie facet preferences are the explicit prototype of per-user learned weights. Every "wrong/obvious/act now" click makes the product better — this is what compounds into the asset.

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 7.1 | Offline eval set: verdict-outcome joins over feedback rows; frozen replay fixtures (recommendation inputs snapshotted at submission — the denormalised rows make this possible) | Opus | M | gate data | **Claude** (contract — this is the QA layer of the moat) |
| 7.2 | Scorer constants → config: `_SESSION_W`, IDF floor/ceiling, WS3 thresholds externalised with defaults (no behavior change) | Haiku | S | — | Codex |
| 7.3 | Per-user learned facet/mode preferences v0: simple multiplicative weight updates from feedback, DB-backed `get_preferences(steam_id)` (the Stage-B shape `preferences.py` was built for) | Sonnet | M | 7.1, 7.2 | **Claude** (ranking-affecting) |
| 7.4 | A/B harness for ranking changes: assignment, exposure logging, eval against 7.1 metrics | Opus | L | 7.1 | **Claude** |
| 7.5 | Learned franchise/liveness thresholds (WS3 approach B) once feedback rows support it | Sonnet | M | 7.3, 3.4 | Codex |

## §9c WS8 — Catalog scale

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 8.1 | **Sign the IGDB commercial agreement** — reportedly lightweight; do it before revenue exists | ⚠ Dennie | S | — | n/a |
| 8.2 | Catalog 20k → 80k seed + enrich (long-tail indie coverage is where cross-genre surprise lives); `tag_details` DB-write retry debt fixed as part of this | Sonnet | L | — | Codex |
| 8.3 | Embedding + IDF refresh pipeline keyed on catalog version (pairs with 4.3) | Sonnet | M | 8.2 | Codex |
| 8.4 | HLTB coverage push, 60% → target ≥80% (length drives session-fit scoring) | Haiku | M | 8.2 | Codex |
| 8.5 | Achievement-schema + semantics relabel at 80k scale (~$125 batch rerun; resumable CLI already built in 2.1/2.3) | Haiku | S | 2.3, 8.2 | Codex |

## §9d WS9 — The Graph (H3/H4)

Privacy architecture designed in from day one: per-user data never leaves; only k-anonymous aggregates are sold; consent is a product surface, not a checkbox (Sentinel's consent-copy-is-a-brand-event lesson applies verbatim). Sliced properly only when H3 opens; held at epic granularity until then.

| PR | Scope | Model | Effort | Deps | Reviewer |
|---|---|---|---|---|---|
| 9.1 | Aggregate schema + k-anonymity layer (cohort thresholds, suppression rules) — the contract everything B2B sits on | Opus | L | 6.x live | **Claude** (privacy + contract) |
| 9.2 | Playstyle insights API v0 ("X% of soulslike completionists also binge 4X"): authed, quota'd, per-customer keys | Opus | L | 9.1 | **Claude** |
| 9.3 | Embeddable rec widget (publisher/site-side, read-only, consent-scoped) | Sonnet | L | 9.2 | Codex |
| 9.4 | Publisher pre-launch audience queries ("how many players play the way this game demands?") — the H4 wedge, gated on a real customer conversation | Opus | L | 9.2 | **Claude** |
| 9.5 | Consent + data-provenance surface for end users (what's aggregated, what's never shared, one-click opt-out) | Sonnet | M | 9.1 | **Claude** (privacy) |

---

## §10 Parked theses (H4 material — no dated plan yet, deliberately)

Portable user-owned "gamer DNA" (export/API for the *player*, not just publishers) · session-telemetry-native traits from match APIs replacing unlock inference wholesale · publisher pre-launch audience modeling ("how many players *play the way this game demands*?") · realtime presence polling · per-game stats APIs (not generalisable) · Nintendo activity-log channel. Nothing here is a backlog item until it appears in a dated plan with a gate.

---

## §11 Risk register

1. **Grey-space ToS at commercial scale (PSN/Xbox unofficial endpoints).** Every precedent (PSNProfiles, TA, Exophase) operates tolerated-but-unlicensed for a decade+; none has written safe harbor. Mitigation: user-linked public profiles only, never population scraping; read-only; legal review before Stage C revenue depends on it; adapters isolated so any single source can be amputated without touching the engine.
2. **Privacy-default flips kill sources overnight** (Valve, April 2018: game-details private-by-default killed SteamSpy). Mitigation: everything keyed to explicit user linking + user-fixable privacy settings; no aggregate depends on ambient public data.
3. **NPSSO/service-account ops** — 2-month rotation, single point of failure. Runbook + alerting + a second verified service account before PSN goes to users.
4. **Dirty first-party timestamps** (TA documented corrupt/future Xbox timestamps network-wide). 5.c repair pipeline is load-bearing for every behavioural trait — it ships *with* the first console adapter, never after.
5. **Semantics mislabeling poisons the flagship reason strings.** A wrong "you play online" is worse than silence. Mitigation: 2.8 validation gates 2.6; `unknown` class excluded from math; ≥85% precision bar on the online classes specifically.
6. **Franchise rule false-positives** (reboots sharing names, spinoff ambiguity). Floor-not-filter design means worst case is a decayed-but-visible item with an honest reason; curated overlay + feedback loop (WS7) absorb the tail.
7. **Broker dependency (OpenXBL)** — cost piñata + SPOF at scale. Decision point at ~500 linked Xbox users: paid tier vs self-brokered `xbox-webapi-python`.
8. **Scope creep vs the gate** (PM_BRIEF's standing steer; the narrator shipped early as evidence). WS2/WS3 are allowed pre-gate *because they are the theses being validated*; WS4+ is not. If the gate fails, the honest move is rework/park — this plan does not override that.
9. **IGDB single-backbone risk** — MobyGames is $5k/mo, GiantBomb forbids commercial use; there is no plan-B backbone at comparable terms. Mitigation: sign the commercial agreement early; Wikidata (CC0) overlay keeps series/ordinal data source-independent; store raw external IDs so a future migration is a re-join, not a re-crawl.

---

## §12 Verify-before-hardening (unknowns owed an answer before their workstream starts)

1. IGDB `uid` formats for `playstation_store_us` (store product IDs, **not** NPWR trophy-set IDs) and Xbox marketplace — may need one extra mapping hop through the platform APIs themselves. *(Test with own library the day Twitch creds land — 3.1.)*
2. IGDB `remakes`/`remasters`/`version_parent` fill-rate on our 19k catalog (no published stats). *(Batch query in 3.1.)*
3. Epic dev-org/app approval viability for a non-game tracker (Exophase managed it in 2022; unknown whether that door is still open). *(15-min application recon before planning Epic direct.)*
4. OpenXBL paid-tier economics vs self-brokering at multi-tenant scale. *(Decision at 5.3 design time.)*
5. PSN played-games playtime privacy edge cases (games-list privacy governs it — unconfirmed). *(Empirical test during 5.4.)*
6. Exophase-displayed unlock timestamps per platform (medium confidence) — verify with own linked profile as a cheap cross-platform ground-truth source for 5.c.

---

## §13 Immediate next actions (dispatch sequence)

1. ⚠ **Dennie:** `git push origin main`; Task Scheduler command; browser click-through; **the gate session** (WS1 — everything else is engineering, this is the product).
2. ⚠ **Dennie (~15 min):** register the Twitch app → `just edit-secrets` for `IGDB_CLIENT_ID`/`IGDB_CLIENT_SECRET`. **Single credential unblocking canonical IDs + all of WS3 + the WS5 dedup layer.**
3. **Dispatch 2.1** (achievement schema ingestion — needs only the existing Steam key; overnight resumable run) and **3.3** (liveness persistence) — independent, no conflicts, both feed everything downstream.
4. On creds landing: **3.1 + canonical-ids backfill in one pass**, then 3.2/3.4 (franchise factor) and 2.2→2.6 (semantics ladder) in parallel lanes.
5. **2.8 + 3.6 validation reads against the author's library** — T2/T3 pass or the theses get reworked before any H2 spend.
6. WS4 starts only after the Stage A gate resolves; WS6 only after WS4; the ladder holds.

---

*Maintenance: update merged-status rows as PRs land; reconcile against `git log origin/main` dated, Sentinel-style. This doc supersedes the CLAUDE.md roadmap ladder for horizon planning; CLAUDE.md remains the session handoff. PM_BRIEF gates remain sovereign.*
