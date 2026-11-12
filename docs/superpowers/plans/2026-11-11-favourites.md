# Favourites Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Favourites section on `/dna` in three tickets: the guess-and-correct opener, ten hall-of-fame shelves, and this-or-that duels. A declared favourite reaches suggestions only as the person's own words.

**Architecture:** Four account-owned tables (migration 0025) and one `/favourites` router store what the person says. A declared favourite becomes a single-title `TasteAnchor` (`source="favourite"`), built during retrieval next to the observed projection. It feeds the interest channel and Similar scoring, is excluded from picks as `declared_favourite` (unless its reported status is `playing` or `paused`), and is cited by a `declared_favourite` reason claim. Duels and shelf skips change no ranking input.

**Tech Stack:** FastAPI/SQLAlchemy async, PostgreSQL 16, Alembic; Next.js 15/React 19, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-11-favourites-design.md`. Read it before each ticket. Section numbers below (§7.5 and so on) refer to it.

## How the tickets run

- **One ticket per fresh Sonnet session**, each kept under about 200k tokens. Search first and read only the lines named here.
- **Branches.** Ticket 1 branches from `claude/favourites-3973fb` (or `main` once the design is merged) as `claude/favourites-opener`. Ticket 2 branches from ticket 1's branch as `claude/favourites-shelves`. Ticket 3 branches from ticket 2's as `claude/favourites-duels`.
- **Commits.** Commit after every task, so a session that runs long can stop and a fresh one can resume from the branch.
- **Ticket 1 is the heaviest.** If its session nears 200k, stop after Task 1.4 (the backend is complete and tested), write the state to the PR description and resume Tasks 1.5–1.6 in a fresh session on the same branch.
- **Not done by any ticket:** apply migrations to a live database, touch live data, push, open a PR or deploy. The dated top-20 read (Task 1.6) is the operator's.
- **Checks for every ticket.** Backend: `python -m pytest <focused paths>`, `python -m ruff check`, `python -m ruff format --check`, `python -m mypy`. Frontend: `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check`. Database tests use the strict D0 disposable targets in `docs/runbooks/disposable-test-data.md`. An infrastructure error fails the run and never falls back to live SQL.

## Global Constraints

- Prompt keys, fixed set and order: `top_five`, `made_me_a_gamer`, `first_time_again`, `comfort`, `story`, `world`, `hidden_gem`, `took_over`, `proudest`, `soundtrack`, `changed_games`.
- At most 5 `top_five` rows per account; one game per shelf.
- New private routes require `X-Account-Incarnation` (`require_account_context`). Mutations also require CSRF (`require_private_csrf`).
- Error codes: 404 `unknown_catalog_game`, 409 `favourite_not_for_me`, 409 `top_five_full`, 422 for a bad prompt key or `low >= high`.
- Rate limits: `favourites` 30/60 s (reads; raised to 120/60 s on 2026-11-11 after the browser check), `favourites_write` 60/60 s, `favourites_search` 60/60 s.
- Only a real change to `user_favourites` bumps `state_revision`. Passes, shelf skips and duels never do.
- Policy version `evidence-v1.8.0-declared-favourites` (from `evidence-v1.7.4-anchor-without-self`). The builder version is unchanged.
- An answer never starts a recommendation run and never spends quota. The page refreshes only its own `/favourites` reads.
- Copy ban, tested: dropped, bounced, abandoned, gave up, barely started, love, loved, points, streak, badge, score, progress, `%`, and `\d+ of \d+`.
- A favourite never alters an observation, snapshot, observed weight, `project_affinity` output or the `/profile` projection.
- Eligible game: any catalog row whose `metadata_status <> 'withdrawn'`.
- Write repo files with LF line endings.

## Review Focus

1. **The same game reached twice.** A game declared on a shelf and in the top five, then removed from one, must still shape suggestions and say so (§7.7 "still on another shelf"). Test: `test_remove_from_one_prompt_keeps_anchor` (Task 1.2).
2. **A favourite later marked Not for me.** It must lose its anchor, stay listed, and read "Not shaping suggestions: you marked it Not for me". Tests: `test_not_for_me_favourite_has_no_anchor` (Task 1.3) and `test_list_marks_not_for_me` (Task 1.2).
3. **A favourite whose catalog row is withdrawn after it was declared.** The listing, anchor loading and duel pairing must skip it without a 500. Test: `test_withdrawn_favourite_is_skipped_everywhere` (Tasks 1.2 and 3.1).
4. **A negative `app_id` (an IGDB-native PlayStation row).** It must be declarable, searchable and anchorable, and its evidence ref must carry `()` app IDs like `completion_refs`. Tests: `test_native_row_declares_and_cites` (Task 1.3) and the route parametrisation in Task 1.2.
5. **A late response after an account switch.** A pending declare must never land in the next account's section. Test: `favourites-section.test.tsx` "drops a response from a previous incarnation" (Task 1.5).

---

## Ticket 1: Opener, plus shared storage, routes and ranking plumbing

### Task 1.1: Migration 0025, models, privacy and the revision helper

**Files:**
- Create: `backend/migrations/versions/0025_favourites.py`
- Create: `backend/src/hyperion/models/favourite.py`
- Modify: `backend/src/hyperion/models/__init__.py` (register the models the way `user_game_state` is)
- Modify: `backend/src/hyperion/privacy/tables.py` (`EXPORT_COLUMNS` near line 377, `EXPORT_KEYS` near line 438)
- Modify: `backend/src/hyperion/data_versions.py` (add `bump_state_revision` after `bump_ingestion_revision`, line 49)
- Modify: `backend/src/hyperion/preferences/service.py:281-291` (use the helper only if it keeps the upsert's atomic single statement; otherwise leave it)
- Create: `backend/src/hyperion/favourites/__init__.py`, `backend/src/hyperion/favourites/contracts.py`
- Test: `backend/tests/favourites/test_storage.py`, `backend/tests/data/test_privacy_coverage.py`

**Interfaces:**
- Produces, in `favourites/contracts.py`:
  - `TOP_FIVE = "top_five"`, `TOP_FIVE_LIMIT = 5`.
  - `SHELF_KEYS: tuple[str, ...]`: the ten shelf keys in Global Constraints order.
  - `PROMPT_KEYS = (TOP_FIVE, *SHELF_KEYS)`.
  - `@dataclass(frozen=True) class DeclaredFavourite: app_id: int; prompt_keys: tuple[str, ...]; declared_at: datetime`. `declared_at` is the earliest of its rows, and `prompt_keys` follows `PROMPT_KEYS` order.
- Produces, in `models/favourite.py`: `UserFavouriteRow`, `UserFavouritePassRow`, `UserFavouriteShelfSkipRow`, `UserFavouriteDuelRow`. Each is `AccountOwned` with `account_fk`, and the columns, keys and checks follow spec §7.3. The check constraints build their key list from `PROMPT_KEYS`, not a second literal.
- Produces, in `data_versions.py`: `async def bump_state_revision(session, steam_id: int, *, expected_auth_generation: UUID) -> int`.

- [ ] **Step 1: Write the failing tests** in `tests/favourites/test_storage.py`:
  - `test_shelf_holds_one_game`: a second row for `(steam_id, "story")` raises `IntegrityError`.
  - `test_top_five_allows_many`: five `top_five` rows insert.
  - `test_bad_prompt_key_rejected`: `prompt_key="best_with_friends"` raises `IntegrityError`.
  - `test_duel_order_checked`: `low_app_id >= high_app_id` raises, and `choice="tie"` raises.
  - `test_source_is_user_report`: the server default is `'user_report'`, and any other value raises.
  - `test_rows_cascade_on_account_delete`: deleting the user removes rows from all four tables.
  - `test_bump_state_revision_increments_once`: returns the previous value plus 1.

  In `test_privacy_coverage.py`, add the four tables to whatever the coverage test enumerates (it fails until `tables.py` lists them).
- [ ] **Step 2: Run** `python -m pytest tests/favourites/test_storage.py tests/data/test_privacy_coverage.py -q`. Expected: FAIL (missing tables and models).
- [ ] **Step 3: Implement.**
  - The migration has `revision = "0025"` and `down_revision = "0024"` (match the id style in `0024_catalog_igdb_platforms.py`). It creates the four tables, the partial unique index `uq_user_favourites_one_per_shelf` on `(steam_id, prompt_key) WHERE prompt_key <> 'top_five'`, and a symmetrical downgrade.
  - Export keys: `user_favourites` `("steam_id", "prompt_key", "app_id")`; passes `("steam_id", "app_id")`; shelf skips `("steam_id", "prompt_key")`; duels `("steam_id", "low_app_id", "high_app_id")`.
- [ ] **Step 4: Run** the same tests. Expected: PASS. Run `python -m mypy` too.
- [ ] **Step 5: Commit** `feat(favourites): storage for declared favourites, passes, shelf skips and duels`.

### Task 1.2: Service and router (declare, remove, pass, list, search, guesses)

**Files:**
- Create: `backend/src/hyperion/favourites/service.py`, `backend/src/hyperion/favourites/guess.py`, `backend/src/hyperion/routes/favourites.py`
- Modify: `backend/src/hyperion/main.py:73-74` (include the router)
- Test: `backend/tests/favourites/test_guess.py` (pure), `backend/tests/favourites/test_service.py`, `backend/tests/routes/test_favourites.py`

**Interfaces:**
- Consumes: Task 1.1 names. Also:
  - `profile.service.get_latest_profile_evidence(session, steam_id, as_of, ...)` (`profile/service.py:220`).
  - `preferences.service.list_game_states(session, steam_id, *, expected_auth_generation) -> dict[int, UserGameState]`.
  - `decision.quick_check.looks_like_not_a_game(name, tags)`.
  - `recommender.editions.edition_base_key(name)`.
  - `data_versions.lock_account`.
- Produces, in `favourites/guess.py` (pure, no SQL):
  - `GuessBasis = Literal["enjoyed", "reported_completed", "completion_record", "hours"]`.
  - `@dataclass(frozen=True) class Guess: app_id: int; name: str; hours_total: float | None; basis: tuple[GuessBasis, ...]`. `basis` is in spec order: enjoyed, then the completion basis, then hours.
  - `def guess_pool(trajectory_refs: Sequence[EvidenceRef], states: Mapping[int, UserGameState], *, eligible: Mapping[int, tuple[str, Mapping[str, object]]], exclude: AbstractSet[int]) -> tuple[Guess, ...]`. `eligible` maps a non-withdrawn catalog `app_id` to `(name, tags)`. `exclude` holds declared top-five and passed ids. It returns the whole round-robin pool of §7.5. Shelves and duels reuse it.
- Produces, in `favourites/service.py`:
  - `async def resolve_favourite_game(session, app_id: int) -> CatalogGame | None` (the only eligibility check).
  - `async def load_declared(session, steam_id, *, expected_auth_generation) -> tuple[DeclaredFavourite, ...]`, ordered by `declared_at`, then `app_id`.
  - `async def declare(session, steam_id, prompt_key, app_id, *, expected_auth_generation) -> FavouriteWrite`.
  - `async def remove(session, steam_id, prompt_key, app_id, *, expected_auth_generation) -> FavouriteWrite`.
  - `async def set_pass` / `async def clear_pass` (same parameters, minus `prompt_key`).
  - `async def list_favourites(...)`, `async def guesses(...)`.
  - `async def search(session, q: str) -> tuple[SearchHit, ...]`.
  - `FavouriteWrite` carries `changed: bool` and `consequence: Consequence` (Task 1.4 fills in `consequence`; until then it is the `no anchor` shape).
- Produces, in `routes/favourites.py`, the ticket-1 rows of spec §7.4, with the paths exactly as written there.

- [ ] **Step 1: Write the failing pure tests** in `test_guess.py`:
  - `test_pool_round_robin_e_h_c`: with E=[a], H=[b, c], C=[d], the pool is a, b, d, c.
  - `test_pool_skips`: not_for_me, excluded, `uncertain_join`, a "Demo" name, an `exclude` id and an id absent from `eligible` are each left out. A `played_elsewhere` game stays in.
  - `test_pool_one_per_edition_base`: two ids sharing an `edition_base_key` keep the one with more hours, then the lower id.
  - `test_basis_order_and_sources`: an enjoyed, cited-complete, 120 h game has `basis == ("enjoyed", "completion_record", "hours")`. A reported-completed game has `"reported_completed"` and not `"completion_record"`.
  - `test_unknown_hours_sort_last`.
  - `test_pool_is_deterministic`: the same input gives the same tuple.
- [ ] **Step 2: Write the failing service and route tests** in `test_service.py` / `test_favourites.py`:
  - `test_declare_bumps_state_revision_once`: a second identical PUT returns `changed=False` and does not bump.
  - `test_remove_absent_is_noop`: DELETE of a missing row is 200/`changed=False` with no bump.
  - `test_pass_and_skip_never_bump`.
  - `test_sixth_top_five_conflicts`: 409 `top_five_full`.
  - `test_shelf_put_replaces`: PUT `story/1` then `story/2` leaves one `story` row, for 2.
  - `test_not_for_me_conflicts`: 409 `favourite_not_for_me`.
  - `test_unknown_and_withdrawn_404`: parametrise over a missing id and a withdrawn row.
  - `test_bad_prompt_key_422`.
  - `test_native_row_declares`: a negative `app_id` with a non-withdrawn row works.
  - `test_remove_from_one_prompt_keeps_anchor`: Review Focus 1. After declaring on `top_five` and `story`, then removing `top_five`, `load_declared` still holds the game with `("story",)`.
  - `test_list_marks_not_for_me`: Review Focus 2. A listed favourite later marked not_for_me is still listed, with `shapes=False` and `reason="not_for_me"`.
  - `test_withdrawn_favourite_is_skipped_everywhere`: Review Focus 3. The listing and `load_declared` skip it, and nothing raises.
  - `test_search_min_length_and_limit`: `q="a"` is 422, and at most 10 hits come back, without withdrawn rows. `q="100%"` matches a literal `%`.
  - `test_guesses_fill_open_slots`: with 2 declared, at most 3 guesses come back. Removing one lets the next guess appear.
  - `test_guesses_without_snapshot`: returns `[]` and `has_history=False`.
  - `test_stale_incarnation_409` and `test_mutation_without_csrf_403`: use the fixtures `tests/routes/test_exclusions.py` uses.
  - `test_export_contains_favourites` and `test_erasure_removes_favourites`: follow the closest existing privacy test.
- [ ] **Step 3: Run** `python -m pytest tests/favourites tests/routes/test_favourites.py -q`. Expected: FAIL.
- [ ] **Step 4: Implement.**
  - Writes take `lock_account` first.
  - The top-five count and the shelf replace run inside that lock.
  - `bump_state_revision` runs only when a `user_favourites` row was inserted or deleted.
  - Search is a case-insensitive name match with `\`, `%` and `_` escaped, ordered by exact match first, then name length, then `app_id`.
  - Errors go through `correction_error`, and rate limits use `rate_limit(...)` with the Global Constraints values.
- [ ] **Step 5: Run** the tests again. Expected: PASS. Then run ruff and mypy.
- [ ] **Step 6: Commit** `feat(favourites): declare, pass, search and guess routes`.

### Task 1.3: A favourite enters ranking

**Files:**
- Create: `backend/src/hyperion/favourites/anchor.py`
- Modify:
  - `backend/src/hyperion/profile/evidence.py:23` (`TasteAnchor.source` gains `"favourite"`)
  - `backend/src/hyperion/profile/affinity.py:47-59` (`AffinityProjection.favourite_anchors: tuple[TasteAnchor, ...] = ()`)
  - `backend/src/hyperion/recommender/contracts.py:86-107` (`RankingInputs.favourites: tuple[DeclaredFavourite, ...] = ()`)
  - `backend/src/hyperion/recommender/channels.py`: protocol at 66-69 gains `load_apps`; `retrieve_from_repository` at 217 builds favourite anchors after `project_affinity`; quota transfers at 297-299; interest specs at 478-485
  - `backend/src/hyperion/recommender/retrieval.py:105-113` (SQL `load_apps`)
  - `backend/src/hyperion/evaluation/adapters.py:233` (frozen `load_apps`)
  - `backend/tests/recommender/test_channels.py:92` (test repository `load_apps`)
  - `backend/src/hyperion/recommender/pipeline.py:153` (`rank_candidates`; Similar at 267-277; support at 303-321)
  - `backend/src/hyperion/recommender/policy.py:31-46` (code `declared_favourite`)
  - `backend/src/hyperion/decision/evidence_rules.py` (`_claim` 67, `classify_evidence` 90, `render_reason` 133, `_select_claim` 166, `resolve_reason_refs` 193)
  - `backend/src/hyperion/recommender/version.py`
  - `backend/src/hyperion/recommendation_runs/inputs.py:80,147,163-164`
  - the trace, export and replay validators that reject an unknown evidence kind or eligibility code (find them with `grep -rn "observed_completed" backend/src`)
- Test: `backend/tests/favourites/test_anchor.py`, `backend/tests/recommender/test_favourites_ranking.py`, `backend/tests/decision/test_favourite_reasons.py`

**Interfaces:**
- Consumes: `DeclaredFavourite` (Task 1.1), `load_declared` (Task 1.2).
- Produces:
  - `favourite_anchor(feature: CatalogFeatureData, *, tag_idf: Mapping[str, float] | None, expected_encoder_version: str | None) -> TasteAnchor | None`.
  - `CandidateRepository.load_apps(app_ids: Iterable[int]) -> dict[int, CatalogFeatureData]` (async, like `load_sources`; non-withdrawn rows only).
  - `favourite_ref(favourite: DeclaredFavourite, feature: CatalogFeatureData, property: FavouriteProperty | None) -> EvidenceRef`. It has kind `"declared_favourite"` and source `"user_report"`. Its app IDs are `(app_id,) if app_id > 0 else ()`, as in `pipeline.completion_refs`.
  - `FavouriteProperty(kind: Literal["facet", "tag", "similar"], key: str | None, label: str | None, facet_id: str | None)` and `favourite_property(feature, anchor) -> FavouriteProperty | None`. These live in `favourites/anchor.py`. Task 1.4 reuses them.
  - `EVIDENCE_POLICY_VERSION = "evidence-v1.8.0-declared-favourites"`.

- [ ] **Step 1: Write the failing anchor tests** in `test_anchor.py`:
  - `test_verified_vector_used`: the anchor embedding is the feature's vector. With the wrong encoder version it is `()`.
  - `test_facets_copied`.
  - `test_top_three_idf_tags_without_mode_or_descriptor`: from tags {Action, Singleplayer, Metroidvania, Souls-like, Pixel Graphics, Exploration} with a fixture IDF, the anchor tags are three, with no MODE or DESCRIPTOR entry, ordered by IDF descending, then name.
  - `test_nothing_to_anchor_returns_none`.
  - `test_property_prefers_facet_then_tag_then_similar`.
- [ ] **Step 2: Write the failing ranking tests** in `test_favourites_ranking.py`, using the existing channel and pipeline fixtures:
  - `test_no_favourites_trace_identical`: with `favourites=()`, the generated run's trace equals the trace produced before this change (compare against a fixture run built on this branch with the field omitted).
  - `test_favourite_adds_interest_spec`: a favourite with facet `metroidvania` adds a `fav:{app_id}` citation in the interest channel. The familiar specs are unchanged.
  - `test_interest_quota_kept_with_favourites_only`: with no facet weights and one favourite, the interest quota is not transferred.
  - `test_favourite_itself_excluded`: eligibility code `declared_favourite`, counted in `exclusions_summary`. Follow-up (Dennie, 2026-11-11): with status `playing` or `paused` the favourite is eligible, not counted, and never supports or cites itself (`test_playing_or_paused_favourite_stays_a_resumable_pick`, `test_eligible_favourite_never_supports_or_cites_itself`); `unknown`, `unplayed` and `dropped` stay excluded.
  - `test_edition_not_excluded_and_not_supported`: "Dark Souls Remastered" stays a candidate while "Dark Souls" is a favourite. The favourite is absent from its `favourite_support_ids` and from its Similar maximum.
  - `test_similar_max_includes_favourite_anchor`: a candidate close only to the favourite's vector gets that favourite in `favourite_support_ids`.
  - `test_playstyle_and_mood_unchanged`: the raw scores in those modes are equal with and without the favourite, except for the excluded favourite itself.
  - `test_not_for_me_favourite_has_no_anchor`: Review Focus 2.
  - `test_observed_claim_never_cites_favourite_only_title`.
  - `test_native_row_declares_and_cites`: Review Focus 4. A negative-id favourite anchors, and its ref's app IDs are `()`.
  - `test_frozen_repository_loads_apps`: `generate_ranked_run_from_repository` works with favourites against the frozen adapter.
- [ ] **Step 3: Write the failing reason tests** in `tests/decision/test_favourite_reasons.py`:
  - `test_one_favourite_reason_text`: the reason equals "Shares Metroidvania with Hollow Knight, one of the favourites you named." and the strength is `limited`.
  - `test_two_favourites_supported`: "Shares Metroidvania with Hollow Knight and Ori and the Blind Forest, favourites you named." The strength is `supported`.
  - `test_supported_observed_claim_outranks_favourite`: an observed tag overlap over two titles is cited first.
  - `test_explicit_interest_outranks_favourite`.
  - `test_prompt_never_quoted`: no `SHELF_KEYS` prompt text and no word "played" appears in the reason.
  - `test_trace_round_trips_with_fav_ref`: export then replay of a run carrying a `fav:` ref validates.

  Add the matching frontend phrasing case in `frontend/src/lib/evidence-display.test.ts` (one favourite, two favourites), so the backend sentence and the display agree.
- [ ] **Step 4: Run** `python -m pytest tests/favourites/test_anchor.py tests/recommender/test_favourites_ranking.py tests/decision/test_favourite_reasons.py tests/decision tests/recommender -q`. Expected: the new tests FAIL and the existing ones PASS.
- [ ] **Step 5: Implement**, in this order, re-running the focused tests after each:
  1. The anchor and property functions.
  2. `load_apps` in all three repositories, calling `ensure` for lineage.
  3. `RankingInputs.favourites`, and `load_inputs` loading it with `load_declared`.
  4. The favourite anchors in `retrieve_from_repository`, stored with `dataclasses.replace(affinity, favourite_anchors=...)`.
  5. The interest specs: `(RetrievalQuery(channel, kind, 0, ...), (f"fav:{app_id}",))`, using the same anchor-to-query mapping the familiar channel uses. The quota transfer treats `explicit or favourite_anchors` as interest testimony.
  6. The pipeline Similar maximum over observed and favourite anchors, with the edition-base guard, then `favourite_support_ids`. If the shared `lifetime` value feeds anything besides Similar, keep a separate Similar maximum instead of changing it.
  7. The eligibility code.
  8. The claim, with order `explicit_interest`, then a supported observed claim, then `declared_favourite`, then the rest.
  9. The validators.
  10. The version bump.

  `recommendation_runs.inputs` does not persist completions in captured JSON, so favourites are not persisted either. The cited `fav:` refs in the trace are the record.
- [ ] **Step 6: Run** the full focused set plus `tests/data tests/routes -q`, then ruff and mypy. Expected: PASS.
- [ ] **Step 7: Commit** `feat(recommender): declared favourites anchor the interest channel and Similar (evidence-v1.8.0)`.

### Task 1.4: The consequence

**Files:**
- Create: `backend/src/hyperion/favourites/consequence.py`
- Modify: `backend/src/hyperion/favourites/service.py` (fill `FavouriteWrite.consequence` and the listing's short form)
- Test: `backend/tests/favourites/test_consequence.py`

**Interfaces:**
- Consumes: `favourite_anchor`, `favourite_property` (Task 1.3).
- Produces: `@dataclass(frozen=True) class Consequence: shapes: bool; property: FavouriteProperty | None; catalog_count: int | None; library_count: int | None; already: bool; still_elsewhere: bool; reason: Literal["not_for_me", "no_anchor"] | None`. Also `async def build_consequence(session, steam_id, app_id, *, expected_auth_generation, already: bool, still_elsewhere: bool) -> Consequence`.

- [ ] **Step 1: Write the failing tests:**
  - `test_catalog_count_matches_attribute_query`: on a fixture catalog, `catalog_count` equals the number of rows the interest channel's attributes query returns for the same facet with no limit, minus the game itself and withdrawn rows.
  - `test_library_count_uses_current_membership`.
  - `test_vector_only_has_no_counts`: `property.kind == "similar"`, and both counts are `None`.
  - `test_no_anchor`: `shapes=False`, `reason="no_anchor"`.
  - `test_not_for_me_reason`.
  - `test_already_and_still_elsewhere_flags`.
- [ ] **Step 2: Run** `python -m pytest tests/favourites/test_consequence.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Reuse the retrieval predicate; do not write a second facet or tag predicate. Factor it out of `retrieval.py` if it is not already callable.
- [ ] **Step 4: Run** the consequence tests plus `tests/favourites tests/routes/test_favourites.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(favourites): every write reports what it changed`.

### Task 1.5: The `/dna` section and the opener

**Files:**
- Create:
  - `frontend/src/lib/favourites-api.ts`
  - `frontend/src/lib/favourites.ts`
  - `frontend/src/components/favourites-section.tsx`
  - `frontend/src/components/favourites-opener.tsx`
- Modify: `frontend/src/app/dna/dna-client.tsx` (render `<FavouritesSection>` above the connected-account panels)
- Test:
  - `frontend/src/lib/favourites-api.test.ts`
  - `frontend/src/lib/favourites.test.ts`
  - `frontend/src/components/favourites-section.test.tsx`
  - `frontend/src/components/favourites-opener.test.tsx`
  - `frontend/src/app/dna/dna-client.test.tsx`

**Interfaces:**
- Consumes: the Task 1.2 routes and the Task 1.4 `consequence` JSON. Also `AccountRequestScope` and the request helpers `game-state-api.ts` uses (incarnation header, CSRF, the typed CSRF retry, epoch fencing), and `playedFor` from `lib/quick-check.ts`.
- Produces:
  - In `lib/favourites-api.ts`: `getFavourites`, `getGuesses`, `searchCatalog`, `declareFavourite(promptKey, appId, scope)`, `removeFavourite(promptKey, appId, scope)`, `passGuess(appId, scope)`, `unpassGuess(appId, scope)`. Each validates the response strictly, in the style of `game-state-api.ts` (integer app ids, including negative ones; known prompt keys).
  - In `lib/favourites.ts`: `PROMPTS: Record<ShelfKey, string>` (empty until ticket 2), `consequenceText(c, gameName): string`, `shortConsequence(c): string`, `basisLines(g): string[]`, and `BANNED_COPY: RegExp[]`.

- [ ] **Step 1: Write the failing tests:**
  - `favourites.test.ts`:
    - `consequenceText` returns the exact §7.7 sentence for each case (facet, tag, vector only, no anchor, already, removed, still on another shelf, pass).
    - `basisLines` returns "You marked it enjoyed", then "Your unlocks show you finished it", then "Played for about 120 hours".
    - Every string exported by `favourites.ts`, and every literal in the two new components, matches none of `BANNED_COPY` (read the component sources with `fs`).
  - `favourites-api.test.ts`: it sends the incarnation header and CSRF on writes, rejects a malformed `app_id` or an unknown prompt key, and encodes the search query.
  - `favourites-opener.test.tsx`:
    - It shows "Games your history points at" with up to five guesses and their basis lines.
    - "Yes, a favourite" declares and shows the consequence sentence.
    - "Not one of mine" passes and shows "Hyperion won't guess it again." with Undo, which un-passes.
    - "Swap in another" opens search. Choosing a game declares it and passes the guess.
    - The no-history copy is "Hyperion has no play history to guess from yet. Search for a game instead."
    - When five are declared, no guesses appear.
  - `favourites-section.test.tsx`:
    - It renders the heading and the line "Favourites are your own words. They don't change your play history."
    - "Not now" collapses it and the choice survives a remount for the same incarnation. A throwing `localStorage` still renders.
    - "Your next Decision Report uses these." appears once a favourite exists.
    - It never calls a recommendation or run endpoint.
    - It drops a response from a previous incarnation (Review Focus 5).
  - `dna-client.test.tsx`: the section renders above the connected-account panels.
- [ ] **Step 2: Run** `pnpm test -- favourites dna-client`. Expected: FAIL.
- [ ] **Step 3: Implement.** Use the existing `/dna` component styles. After a write, refresh only `GET /favourites` and `GET /favourites/guesses`. The `localStorage` key is `hyperion.favourites.collapsed.{accountIncarnation}`.
- [ ] **Step 4: Run** `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(frontend): favourites opener on /dna`.

### Task 1.6: Preview option and the top-20 read scaffold

**Files:**
- Modify: `backend/scripts/preview_runs.py` (repeatable `--favourite PROMPT:APP_ID`)
- Create: `docs/superpowers/execution/2026-11-11-favourites/real-library-read.md` (a template only: commands, the five checks of spec §7.10, and empty result tables)
- Modify: `CLAUDE.md` (a short "Favourites (2026-11-11 handoff)" paragraph: tables, router, anchor path, policy version, and the read left to the operator)
- Test: `backend/tests/scripts/test_preview_runs_args.py` (or wherever existing script tests live)

- [ ] **Step 1: Write the failing test** `test_favourite_arg_parses`. `--favourite story:367520 --favourite top_five:-12` gives `(("story", 367520), ("top_five", -12))`. A bad prompt key, or a missing colon, exits with an argparse error.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement.** Build `DeclaredFavourite`s and inject them with `replace(captured.ranking, favourites=...)` before retrieval. The script still rolls back and saves nothing.
- [ ] **Step 4: Run** the test, plus ruff and mypy. Expected: PASS.
- [ ] **Step 5: Commit** `chore(favourites): preview_runs --favourite and the dated read template`.

**Ticket 1 done when:** every check in "How the tickets run" passes on `claude/favourites-opener`. A person can declare up to five favourites from guesses or search, pass or swap a guess, and read a true consequence. The next free current Decision Report regenerates with `fav:` citations. The read template exists for the operator. Nothing is pushed.

---

## Ticket 2: Hall of fame

Builds on `claude/favourites-opener`. No migration and no version change: shelves use ticket 1's tables, `PUT /favourites/declared/{prompt_key}/{app_id}`, anchor and consequence.

### Task 2.1: Shelf read and skip routes

**Files:**
- Modify: `backend/src/hyperion/favourites/service.py`, `backend/src/hyperion/routes/favourites.py`
- Create: `backend/src/hyperion/favourites/shelves.py` (pure)
- Test: `backend/tests/favourites/test_shelves.py`, `backend/tests/routes/test_favourites.py`

**Interfaces:**
- Consumes: `SHELF_KEYS`, `guess_pool`, `load_declared` (ticket 1).
- Produces:
  - `@dataclass(frozen=True) class ShelfSuggestion: app_id: int; name: str; basis: tuple[GuessBasis, ...]; nominated: bool`.
  - `def shelf_dose(answered: AbstractSet[str], skipped: AbstractSet[str], *, size: int = 3) -> tuple[str, ...]`.
  - `def shelf_suggestions(key: str, *, nominations: Sequence[int], declared_top_five: Sequence[int], on_shelves: AbstractSet[int], pool: Sequence[Guess], limit: int = 3) -> tuple[ShelfSuggestion, ...]`. `nominations` is `()` until ticket 3.
  - `GET /favourites/shelves` returns `{answered: [{prompt_key, app_id, name}], skipped: [prompt_key], dose: [{prompt_key, suggestions}]}`.
  - `PUT` / `DELETE /favourites/shelf-skips/{prompt_key}`.

- [ ] **Step 1: Write the failing tests:**
  - `test_dose_is_first_three_open_in_order`.
  - `test_skipped_hidden_from_dose`.
  - `test_answering_skipped_shelf_clears_skip`: a declare on a skipped shelf deletes its skip in the same transaction. This is a service test.
  - `test_suggestion_order`: nominations, then top-five favourites not on a shelf, then pool order, at most three, no duplicates.
  - `test_proudest_prefers_completion_and_took_over_prefers_hours`.
  - `test_top_five_key_rejected_for_skip`: 422.
  - `test_skip_never_bumps_revision`.
  - `test_shelf_routes_require_context_and_csrf`.
- [ ] **Step 2: Run** `python -m pytest tests/favourites/test_shelves.py tests/routes/test_favourites.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `declare`, add: when `prompt_key` is a shelf key, delete that shelf's skip row.
- [ ] **Step 4: Run** the tests, ruff and mypy. Expected: PASS.
- [ ] **Step 5: Commit** `feat(favourites): shelf dose, suggestions and skips`.

### Task 2.2: Shelves on `/dna`

**Files:**
- Create: `frontend/src/components/favourites-shelves.tsx`, `frontend/src/components/favourites-shelves.test.tsx`
- Modify:
  - `frontend/src/lib/favourites.ts` (fill `PROMPTS` with the ten exact prompts of spec §7.8)
  - `frontend/src/lib/favourites-api.ts` (`getShelves`, `skipShelf`, `unskipShelf`)
  - `frontend/src/components/favourites-section.tsx` (render the shelves after the five once a favourite exists)
  - the matching tests

- [ ] **Step 1: Write the failing tests:**
  - It shows three prompts, with their exact text, as suggestion chips plus search.
  - Choosing a chip declares with that shelf key and shows the consequence sentence.
  - "Skip this one" hides the shelf. "Show skipped shelves" lists it again.
  - Answered shelves read "{prompt}: {Game}" with Change and Remove.
  - With every shelf answered or skipped, there are no prompts and no completion message.
  - The section is hidden while no favourite exists.
  - The banned-copy scan covers the new component.
  - `PROMPTS` has exactly the ten `SHELF_KEYS` in order. Assert this against a JSON fixture of the backend constant, or a literal list duplicated in the test with a comment naming `favourites/contracts.py`.
- [ ] **Step 2: Run** `pnpm test -- favourites`. Expected: FAIL.
- [ ] **Step 3: Implement.** Use the same refresh rule as ticket 1: only `/favourites` reads, never a run.
- [ ] **Step 4: Run** `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(frontend): hall of fame shelves`.

**Ticket 2 done when:** checks pass on `claude/favourites-shelves`. A person sees three open shelves at a time, answers or skips each, and each answer shows its consequence. No count of remaining shelves appears anywhere.

---

## Ticket 3: This or that

Builds on `claude/favourites-shelves`. No migration, no version change and no ranking change.

### Task 3.1: Pairs, answers, list order and nominations

**Files:**
- Create: `backend/src/hyperion/favourites/duels.py` (pure)
- Modify:
  - `backend/src/hyperion/favourites/service.py` (`list_favourites` order; `shelves` passes nominations)
  - `backend/src/hyperion/routes/favourites.py`
- Test: `backend/tests/favourites/test_duels.py`, `backend/tests/routes/test_favourites.py`

**Interfaces:**
- Consumes: `guess_pool`, `load_declared`, `shelf_suggestions(nominations=...)` (tickets 1 and 2).
- Produces:
  - `def shortlist(declared: Sequence[DeclaredFavourite], pool: Sequence[Guess], *, cap: int = 8, undeclared_cap: int = 5) -> tuple[int, ...]`.
  - `def pair_order(steam_id: int, shortlist: Sequence[int], *, answered: AbstractSet[tuple[int, int]], blocked: AbstractSet[int], edition_keys: Mapping[int, str], limit: int = 12) -> tuple[tuple[int, int], ...]`. Pairs are `(low, high)`, ordered by `sha256(f"{steam_id}:{low}:{high}")` hex.
  - `def favourite_order(declared: Sequence[DeclaredFavourite], duels: Sequence[DuelAnswer]) -> tuple[int, ...]`, following the §7.9 sort keys.
  - `def nominations(duels: Sequence[DuelAnswer], declared: AbstractSet[int], passed: AbstractSet[int]) -> tuple[Nomination, ...]`, where `Nomination(app_id, over: tuple[int, ...])` covers an undeclared game chosen over at least two distinct games.
  - `GET /favourites/duels` returns `{pairs: [{low, high, low_name, high_name}], nominations: [...]}`.
  - `PUT /favourites/duels/{low_app_id}/{high_app_id}` takes body `{"choice": ...}`.

- [ ] **Step 1: Write the failing tests:**
  - `test_pairs_stable_and_hashed`: the same input gives the same order, and the order equals sorting by the sha256 hex.
  - `test_pairs_exclude_answered_not_for_me_passed_and_same_edition`.
  - `test_shortlist_caps`: all declared favourites, plus five undeclared games, up to eight in total.
  - `test_withdrawn_favourite_is_skipped_everywhere`: Review Focus 3. A withdrawn favourite is in no pair.
  - `test_favourite_order_by_wins_then_losses_then_declared_at`.
  - `test_neither_counts_for_nobody`.
  - `test_nomination_needs_two_distinct_wins`: one win, or two wins over the same game, gives no nomination.
  - `test_duel_put_validates_order_and_choice`: 422 for `low >= high` or an unknown choice. 404 for an unknown game.
  - `test_duel_never_bumps_revision_or_changes_trace`: a generated run before and after an answer has an identical trace and an equal `state_revision`.
  - `test_shelf_suggestions_lead_with_nominations`.
  - `test_duel_routes_require_context_and_csrf`.
- [ ] **Step 2: Run** `python -m pytest tests/favourites/test_duels.py tests/routes/test_favourites.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** A PUT upserts the answer (a later answer replaces an earlier one). Edition keys come from `edition_base_key` over catalog names.
- [ ] **Step 4: Run** the tests, ruff and mypy. Expected: PASS.
- [ ] **Step 5: Commit** `feat(favourites): this-or-that pairs, list order and nominations`.

### Task 3.2: This or that on `/dna`

**Files:**
- Create: `frontend/src/components/favourites-duels.tsx`, `frontend/src/components/favourites-duels.test.tsx`
- Modify:
  - `frontend/src/lib/favourites-api.ts` (`getDuels`, `answerDuel`)
  - `frontend/src/lib/favourites.ts` (duel copy)
  - `frontend/src/components/favourites-section.tsx` (render after the shelves when at least two eligible games exist)
  - the matching tests

- [ ] **Step 1: Write the failing tests:**
  - The heading is "Which meant more to you?" and three pairs appear at a time.
  - The buttons are the two games, then "Can't choose", then "Skip for now". "Skip for now" sends nothing.
  - After a dose, "Three more" appears only when more pairs exist.
  - An answer that reorders the list highlights the moved favourite briefly and shows no number.
  - A nomination shows "You chose {X} over {A} and {B}. Put it on a shelf?", opening the open shelves. "Not now" hides it for the visit.
  - An answer that changes neither the list nor the nominations shows "Kept. Hyperion won't ask about this pair again."
  - The block is hidden with fewer than two eligible games.
  - The banned-copy scan covers the new component.
- [ ] **Step 2: Run** `pnpm test -- favourites`. Expected: FAIL.
- [ ] **Step 3: Implement.** After an answer, refresh only `GET /favourites`, `/favourites/duels` and `/favourites/shelves`.
- [ ] **Step 4: Run** `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(frontend): this or that`.

**Ticket 3 done when:** checks pass on `claude/favourites-duels`. Answers reorder the person's list and nominate games for shelves. Traces and `state_revision` are unchanged by any answer. `CLAUDE.md`'s Favourites paragraph gains one line on duels.
