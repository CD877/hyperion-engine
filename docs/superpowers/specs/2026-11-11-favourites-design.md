# Favourites: name the games that matter, and see what changes

Status: design v1, 2026-11-11. A side session wrote it for the coordinator. Dennie approved going ahead without a question round, so every design call below is marked **my call**, and the questions only Dennie can answer are collected in §12. No product code, migration or live read was made for this document. The build plan is `docs/superpowers/plans/2026-11-11-favourites.md`.

## 1. Intent

Hyperion knows what someone played, for how long, and what their unlocks say. It does not know which games mattered to them. Today the only ways a person can speak are per-game state (status, enjoyment, exclusion), facet weights and the Quick check. None of these say "this one is mine".

The favourites section lets a person say so in a few taps, and shows them at once what that changed. It has three parts, in this order:

1. **The opener (guess and correct).** Hyperion shows five games its evidence points at, each with the observed fact behind it. The person keeps a game ("Yes, a favourite"), sets it aside ("Not one of mine"), or swaps in another game they choose.
2. **The hall of fame.** Ten prompt shelves such as "The story that stayed with you". Each answer is one game plus the prompt it answered. Shelves come three at a time and each can be skipped.
3. **This or that.** Two games the person played: "Which meant more to you?" Three pairs at a time. Answers order the person's own favourites list and suggest games for shelves. They never move ranking.

## 2. Where this starts

- Taste anchors come only from observed play (`profile/affinity.py project_affinity`): one lifetime anchor, up to eight interest anchors (observed facets first, then tags by support × IDF), and one recent anchor. Weights are observed support (`log1p` minutes). A "Not for me" answer removes a game from the anchors.
- Explicit testimony already reaches retrieval in one place. The interest channel (`recommender/channels.py:478-485`) queries each facet the person weighted above 1, and cites `pref:{revision}:{facet}`. The reason claim `explicit_interest` (`decision/evidence_rules.py:67`) is the only testimony-based claim.
- `user_game_states.enjoyment = enjoyed` exists but changes nothing in ranking. It is a per-game report, not a "this is one of mine".
- The Quick check (`decision/quick_check.py`, spec `2026-11-05-play-pattern-feedback-loop-design.md`) is the model for asking. Observed facts choose what to ask, the answer is testimony, and only testimony acts.

## 3. Goals

- A person can name up to five favourites in under a minute, starting from a guess they correct rather than a blank search box.
- Every answer has an immediate, visible and true consequence on the same page. Examples: the property a favourite now shapes suggestions through, a real count of catalog games that share it, a reordered list, or a shelf suggestion.
- A declared favourite reaches suggestions through the same explicit-testimony path facet preferences use, and every pick it touches cites it as the person's own words.
- Every interaction comes in a small dose (five guesses, three shelves, three pairs) and can be skipped or put away.

## 4. Non-goals (out of scope)

Tier lists, a desert-island mode, a gaming-life timeline, RetroAchievements or any other new provider, and wishlists. No public sharing of favourites. No favourites for titles outside the catalog in v1 (§7.2 keeps a seam).

## 5. Anti-goals

- No points, streaks, badges, completion meters, progress counts ("4 of 10"), reminders, notifications or nagging. A finished section simply shows what was said.
- No claim of love, and no favourite, inferred from playtime. The guess is worded as what was observed ("Played for about 120 hours"). A game becomes a favourite only when the person confirms it.
- A declared favourite is a user report. It never alters an immutable observation, profile snapshot or observed weight, and it is never shown as an observation.
- Nothing score-like is shown: no percentages, ranks, numbers of wins or match strengths.
- Nothing user-visible says dropped, bounced, abandoned, gave up or barely started.

## 6. Constraints carried from the project

- Server session chooses identity. New private routes need the captured `X-Account-Incarnation`, and mutations also need CSRF (`require_account_context`, `require_private_csrf`).
- Account-owned rows use `AccountOwned` + `account_fk` (cascade on the account foreign key), are listed in `privacy/tables.py` `EXPORT_COLUMNS`/`EXPORT_KEYS`, and are covered by `tests/data/test_privacy_coverage.py`.
- Migrations are explicit and never run at startup. The next number is 0025.
- Ordering scores are internal. Strength comes from cited facts and the distinct-title rule. Anchor weights stay observed support.
- A UI refresh after an answer never spends quota or forces a run. The next free current read regenerates through the revision in `GenerationKey`.
- Ranking changes need a dated top-20 factual inspection (`backend/scripts/preview_runs.py`, rollback only).
- Frozen offline evaluation (`generate_ranked_run_from_repository`) must be unchanged when there are no favourites.

## 7. Design

### 7.1 Where it lives (my call)

A "Favourites" section on `/dna`, the profile page. It is a `DnaClient` child placed above the connected-account panels, so the person sees taste (DNA card), then their own words, then the accounts behind the observations. Each part is a sub-block: Your five, Hall of fame, This or that. The hall of fame appears only after at least one favourite is declared. This or that appears only when there are at least two eligible games.

"Not now" collapses the whole section for this browser only. A `localStorage` key that includes the account incarnation holds this, and every access is wrapped in try/catch. No server state, no reminder, and nothing brings the section back except the person opening it.

A line under the heading: "Favourites are your own words. They don't change your play history."

Why: `/dna` is where taste is shown, so a favourite's consequence ("shapes suggestions through Metroidvania") is read next to the DNA card it sits beside. A separate route would need navigation and would hide the consequence. The Decision Report is the wrong place, because a question about which games matter, beside "Play next", reads as a sales step.

### 7.2 Eligible games (my call)

A favourite is any catalog row that is not withdrawn (`metadata_status <> 'withdrawn'`): a Steam app, an IGDB-native PlayStation row (negative `app_id`) or a reviewed registry row. All eligibility goes through one function, `favourites.service.resolve_favourite_game(session, app_id)`.

Not eligible in v1: native console titles with no catalog join (most Xbox 360 history, unjoined PlayStation titles) and anything older than the catalog reaches. These are the likely gap for someone whose favourites are pre-2005 console games.

The seam: a later version adds a nullable `console_title_key` to `user_favourites`, with a check that exactly one of `app_id` and `console_title_key` is set, resolved against `console_title_metadata` (migration 0023) to give a tag-only anchor. Only `resolve_favourite_game`, the anchor loader and the search would change. This is not built in v1.

Why: a catalog row carries the tags, facets, vector and lineage that retrieval, reasons and export already understand. A free-text favourite would have nothing to shape suggestions with, which would break "every answer has a true consequence".

### 7.3 Storage (my call)

Migration `0025_favourites.py` (ticket 1) creates four account-owned tables. Each has `steam_id` and `auth_generation`, `account_fk` cascade, a catalog foreign key where it names a game, `EXPORT_COLUMNS`/`EXPORT_KEYS` entries and a privacy-coverage test.

| table | columns | key and checks | what it means |
|---|---|---|---|
| `user_favourites` | `app_id` (FK `catalog_games`), `prompt_key` text, `declared_at`, `source` text default `'user_report'` | PK (`steam_id`, `prompt_key`, `app_id`); check `prompt_key` in `top_five` + the ten shelf keys (§7.8); check `source = 'user_report'`; partial unique (`steam_id`, `prompt_key`) where `prompt_key <> 'top_five'` | the person named this game for this prompt |
| `user_favourite_passes` | `app_id` (FK), `passed_at` | PK (`steam_id`, `app_id`) | "Not one of mine": never guessed again. Not a dislike, no taste effect |
| `user_favourite_shelf_skips` | `prompt_key`, `skipped_at` | PK (`steam_id`, `prompt_key`); same key check | the shelf is shown again only under "Show skipped shelves" |
| `user_favourite_duels` | `low_app_id`, `high_app_id` (both FK), `choice` text, `answered_at` | PK (`steam_id`, `low_app_id`, `high_app_id`); check `low_app_id < high_app_id`; check `choice in ('low','high','neither')` | which of two games meant more, or "Can't choose" |

The service enforces at most five `top_five` rows under `lock_account` (409 `top_five_full`). A shelf holds one game. A PUT to an answered shelf replaces its game in one transaction. One game may sit on several shelves and in the top five.

All four tables are created in ticket 1 so the build makes one migration. Tickets 2 and 3 only use them.

Why separate tables: each holds a different statement, with a different key and a different effect. Overloading `user_game_states` notes (as the Quick check did) would make favourites unexportable as a structured record and would tie a favourite to a game-state revision it does not need.

### 7.4 Revision and routes (my call)

**Revision.** Declaring or removing a favourite bumps `user_data_versions.state_revision` through the existing upsert (`preferences/service.py:281-291`). It adds no new column and makes no `GenerationKey` change. The next current read regenerates for free, and the journal recheck reports the existing `game_state_changed`. `state_revision` already covers more than game states, because an "until tomorrow" dismissal bumps it too (`recommendation_events/service.py:139`). Passes, shelf skips and duel answers bump nothing, because they change no ranking input. An unchanged write (the same PUT twice, or a DELETE of an absent row) bumps nothing.

**Routes.** A new router `routes/favourites.py` with prefix `/favourites`. Reads need the account context, and writes need CSRF too. Writes are idempotent PUT/DELETE under `lock_account` and carry no `expected_revision`. Errors go through `correction_error`.

| ticket | method and path | effect |
|---|---|---|
| 1 | `GET /favourites` | declared favourites with each one's shaping property (§7.7) |
| 1 | `GET /favourites/guesses` | up to `5 − declared top five` guesses (§7.5) |
| 1 | `GET /favourites/search?q=` | at least 2 characters, at most 10 non-withdrawn catalog rows, case-insensitive name match with `%`/`_` escaped |
| 1 | `PUT` / `DELETE /favourites/declared/{prompt_key}/{app_id}` | declare or remove; PUT accepts every prompt key, so shelves need no new write route |
| 1 | `PUT` / `DELETE /favourites/passes/{app_id}` | set aside a guess, or undo |
| 2 | `GET /favourites/shelves` | answered shelves, skipped shelves and the next dose of three with suggestions |
| 2 | `PUT` / `DELETE /favourites/shelf-skips/{prompt_key}` | skip a shelf, or bring it back |
| 3 | `GET /favourites/duels` | up to 12 unanswered pairs in their stable order, and nominations |
| 3 | `PUT /favourites/duels/{low_app_id}/{high_app_id}` | body `{"choice": "low" \| "high" \| "neither"}` |

Errors: an unknown or withdrawn game is 404 `unknown_catalog_game`. A game marked Not for me is 409 `favourite_not_for_me`. A sixth top-five game is 409 `top_five_full`. A bad prompt key or `low >= high` is 422. Rate limits: `favourites` 120/60 s for reads (30/60 s as first built; the owner raised it on 2026-11-11 after the browser check, finding 3), `favourites_write` 60/60 s, `favourites_search` 60/60 s.

Paths name their kind (`declared`, `passes`, `shelf-skips`, `duels`) so no literal segment can be read as a prompt key.

### 7.5 Part 1: the guess (my call)

**Inputs.** `profile.service.get_latest_profile_evidence` (the newest matching snapshot; never builds, about 0.3 s), its `game_trajectory` refs (`app_id`, `name`, `hours_total`, `has_completion_record`, `uncertain_join`), and `list_game_states`. This is the Quick check's read. Nothing under `recommender/` is involved.

**Pool.** Catalog games that are not withdrawn and meet at least one of these:

- **E**: reported enjoyment `enjoyed`.
- **C**: a cited completion record, or reported status `completed`.
- **H**: known merged `hours_total` > 0.

**Left out.** Games marked Not for me or excluded, uncertain joins, rows `looks_like_not_a_game` rejects (beta, demo, server, tool, DLC), games already in the top five, and passed games. A played-elsewhere game stays in, because it can still be a favourite. Only one game per `recommender.editions.edition_base_key` is kept: the one with the most hours, then the lowest `app_id`.

**Order.** Each of E, H and C is sorted by hours (descending, unknown last), then `app_id`. Guesses are taken in turn from E, H, C, H, C, … skipping games already taken, until the open slots are filled. The order is deterministic, so a reload shows the same guesses.

**Shown with each guess.** Every observed fact that applies, in this order:

- "You marked it enjoyed"
- "You marked it finished" (reported) or "Your unlocks show you finished it" (cited record)
- "Played for about 120 hours" (the Quick check's `playedFor`)

No other claim appears. The block heading is "Games your history points at".

**Buttons.**

- **Yes, a favourite.** Declares the game for `top_five`.
- **Not one of mine.** Stores a pass and shows "Hyperion won't guess it again" with Undo.
- **Swap in another.** Opens search. Choosing a game declares it for `top_five` and stores a pass for the guess it replaced. A plain declaration would leave that guess first in the list, and it would come straight back.

A slot freed by a removal is filled by the next guess. With no snapshot or an empty pool, the block says "Hyperion has no play history to guess from yet. Search for a game instead." and shows search alone.

**A game with no observed evidence.** Search reaches it. It becomes a favourite like any other, and its anchor comes from catalog features alone. Its reason never says the person played it (§7.6).

### 7.6 How a favourite enters taste (my call)

**Anchor.** Each distinct declared game, whatever its prompt, gets one single-title anchor from one pure function, `favourites.anchor.favourite_anchor(feature, *, tag_idf, expected_encoder_version) -> TasteAnchor | None`, with `source="favourite"`. Its parts:

- `embedding`: the game's vector when it is verified for the expected encoder, else empty.
- `facets`: the game's catalog `facets`.
- `tags`: up to three of its tags with the highest catalog IDF, never a `MODE_TAGS` or `DESCRIPTOR_TAGS` entry, with ties broken by name.

A game with no vector, no facets and no eligible tags gets no anchor, and the person is told so (§7.7). A game marked Not for me, or withdrawn after it was declared, gets no anchor.

**Where it sits.** `retrieve_from_repository` builds the favourite anchors right after `project_affinity`. It loads their features with a new `CandidateRepository.load_apps(app_ids)` (SQL, frozen and test repositories; non-withdrawn rows only) and calls `ensure` for lineage. It stores them on a new field, `AffinityProjection.favourite_anchors` (default `()`), via `dataclasses.replace`.

Observed anchors, the fingerprint, observed weights, `supporting_app_ids`, `project_affinity` itself and the `/profile` projection stay unchanged. A favourite that is also an observed source keeps its observed weight. The favourite anchor is additional.

**Retrieval.** Favourites use the interest channel, the channel that already carries explicit testimony. Each favourite anchor adds one spec, citing `fav:{app_id}`: a vector query when it has an embedding, else an attributes query on its facets, else on its tags. These are the query kinds the familiar channel already builds from an anchor. The interest quota's transfer rules treat "has explicit facets or has favourite anchors" as having interest testimony. The familiar channel is unchanged.

**Scoring.** In Similar mode, the maximum anchor cosine also ranges over favourite anchors. Playstyle (observed tag/facet overlap) and Mood (recent cosine) are unchanged: a favourite is neither observed overlap nor recent play.

A favourite never supports a candidate with its own `edition_base_key`, in retrieval citation or Similar scoring. This stops "Dark Souls Remastered, like Dark Souls" being presented as a discovery. Such a candidate can still be supported by other anchors.

**Support.** The pipeline records `favourite_support_ids` per candidate: the favourites whose spec retrieved it, plus the favourite whose anchor gave its Similar maximum. These are kept apart from `vector_support_ids`, and an observed claim never cites a title that only a favourite supports.

**Eligibility.** A new code, `declared_favourite`, comes after `reported_not_for_me` and before `observed_completed` in `policy.eligibility`. It applies to the exact app only, so editions of a favourite remain candidates (without that favourite's support). It is counted in `exclusions_summary`. It applies unless the reported status is `playing` or `paused` (Dennie, 2026-11-11, question 4): such a favourite stays eligible and can appear in the picks as a resumable game, while every other state keeps its own earlier code or this one (no state, `unknown`, `unplayed` and `dropped` are still excluded as `declared_favourite`). An eligible favourite never supports or cites itself: the exact-app and own-`edition_base_key` rule applies to it as to any edition, and it stays a taste anchor either way.

Why: suggesting someone's own favourite back to them tells them nothing. The exclusion is easy to reverse if Dennie disagrees (§12).

**Reason.**

- **The ref.** `EvidenceRef("fav:{app_id}", "declared_favourite", "user_report", (app_id,) if app_id > 0 else (), None, 1, None, strength, {"name", "prompt_keys", "declared_at", "facet"/"facet_label"/"facet_id" or "tag"})`.
- **The claim.** A new claim, `declared_favourite`, is cited only when the candidate is in `favourite_support_ids`.
- **Claim order.** `explicit_interest`, then a supported observed claim (`played_tag_overlap` over at least two titles), then `declared_favourite`, then the remaining observed claims. The strongest true reason wins. A pick that a favourite alone brought in cites the favourite.
- **Text with a shared property.** "Shares {label} with {Game}, one of the favourites you named." With two or more favourites sharing the property: "Shares {label} with {A} and {B}, favourites you named."
- **Text without a shared property** (Similar cosine only): the aggregate-similarity wording with the favourite named.
- **What the text never does.** It never quotes the shelf prompt, so no difficulty, social, story-quality or soundtrack claim is made about the candidate. It never says the person played the favourite.
- **Strength.** `limited` for one favourite, and `supported` when at least two distinct favourites share the cited property. Classification follows the cited claim, so the badge and the sentence never disagree.

Trace, export and replay validators accept the new kind and code.

**Run inputs.** `RankingInputs.favourites: tuple[DeclaredFavourite, ...] = ()`, where `DeclaredFavourite(app_id, prompt_keys, declared_at)` lives in `favourites/contracts.py`. `recommendation_runs.inputs.load_inputs` loads it next to `completions`. Completions are not persisted with a run's captured inputs, so favourites are not either: the cited `fav:` refs in the trace are the record, as `completion_unlock` refs are. With the default `()`, every existing test and the frozen evaluation produce identical traces.

Why the interest channel and not the familiar one: the familiar channel's anchors stand for observed play and share its quota. Putting testimony there would quietly dilute observed anchors. The interest channel is already the explicit-testimony channel, has its own quota, and is empty for most people (no facet weights), so favourites add without crowding out.

### 7.7 The consequence (my call)

Every PUT/DELETE on `declared` returns `consequence`, worked out in the same request from the anchor function and one count query:

- `shapes`: whether the game now has an anchor.
- `property`: the property the reason would cite. That is the game's first facet in catalog facet order, else its top tag from the anchor, else none.
- `catalog_count`: non-withdrawn catalog games other than this one that carry that property, using the same SQL predicate the attributes query uses.
- `library_count`: how many of those are in the person's current library membership.
- `already`: whether the game was already a favourite before this write.

Copy, all facts and no promises:

| case | text |
|---|---|
| facet | "{Game} now shapes your suggestions through {facet display name}. The catalog has {N} others, {M} of them in your library." |
| tag | "{Game} now shapes your suggestions through games tagged {label}. The catalog has {N} others, {M} of them in your library." |
| vector only | "{Game} now shapes your suggestions through games similar to it." |
| no anchor | "Saved as a favourite. Hyperion has no tags or description for {Game} yet, so it can't shape suggestions." |
| already a favourite | "Already shaping your suggestions through {property}." |
| removed, not elsewhere | "{Game} no longer shapes your suggestions." |
| removed, still on another shelf | "{Game} is still on another shelf, so it still shapes your suggestions." |
| pass | "Hyperion won't guess it again." (Undo) |

Each row of the favourites list keeps a short form ("Shapes suggestions through Metroidvania"). A game later marked Not for me reads "Not shaping suggestions: you marked it Not for me".

One line under the five, shown once a favourite exists: "Your next Decision Report uses these." This is true because the revision bump makes the next current read regenerate. The page never starts a run and never spends the daily allowance.

### 7.8 Part 2: the hall of fame (my call)

The shelves come in a fixed order. `prompt_key` is the stored key, and the text is what the person sees:

| # | prompt_key | prompt |
|---|---|---|
| 1 | `made_me_a_gamer` | The one that made you a gamer |
| 2 | `first_time_again` | The one you'd forget so you could play it for the first time again |
| 3 | `comfort` | The one you go back to when you want something familiar |
| 4 | `story` | The story that stayed with you |
| 5 | `world` | The world you'd move into |
| 6 | `hidden_gem` | The one you wish more people knew about |
| 7 | `took_over` | The one that took over a whole summer |
| 8 | `proudest` | The one you're proudest of beating |
| 9 | `soundtrack` | The soundtrack you still hear in your head |
| 10 | `changed_games` | The one that changed what you thought games could be |

"Best with friends" was left out on purpose. Hyperion has no verified social-capability producer, and a shelf like that invites a social-fit claim. The keys and the check constraint ship in ticket 1, and the copy map ships in ticket 2.

**Dose.** The first three shelves that are neither answered nor skipped, in table order. There is no count of how many remain. Each shelf offers up to three suggestion chips and a search:

- Default chips: duel nominations first (ticket 3), then top-five favourites not already on a shelf, then the guess pool order.
- `proudest` takes chips from the C list first, and `took_over` from the H list first. Each chip shows its observed fact as in §7.5.

**Answers and skips.** Answering is a PUT on `declared`, with the same consequence copy as §7.7. Every shelf game shapes suggestions like a top-five game, and each can be removed from its shelf. "Skip this one" stores a shelf skip. Skipped shelves stay hidden unless the person opens "Show skipped shelves". Answering a skipped shelf deletes its skip.

**The finished state.** Answered shelves are listed as "{prompt}: {Game}", each with Change and Remove. When every shelf is answered or skipped, no prompt is shown and nothing announces it.

### 7.9 Part 3: this or that (my call)

**Shortlist.** The distinct declared favourites, plus up to five undeclared, unpassed games in guess-pool order, capped at eight games.

**Pairs.** All unordered pairs from the shortlist, except these:

- pairs already answered (any choice)
- games marked Not for me
- passed games
- pairs sharing an `edition_base_key`

Pairs are ordered by `sha256("{steam_id}:{low}:{high}")`, the Quick check's stable-hash idea. The GET returns up to 12, and the client shows three at a time. "Three more" appears only after a dose is answered or skipped, and only when more pairs are fetched.

**Buttons.** The two games, then "Can't choose" (stored as `neither`), then "Skip for now" (stores nothing; the pair can come back on a later visit). The heading is "Which meant more to you?"

**What an answer may change.**

- **Favourites list order.** Declared favourites are ordered by the number of games each was chosen over (more first), then fewer times passed over, then `declared_at`, then `app_id`. No number is shown.
- **Nominations.** An undeclared game chosen over at least two different games is nominated: "You chose {X} over {A} and {B}. Put it on a shelf?" This opens the open shelves. "Not now" hides the card for the visit.
- **Nothing else.** Duels never bump `state_revision`, never touch anchors, retrieval, scoring, eligibility or reasons, and never declare a favourite by themselves.

**The visible consequence of an answer:**

- the list reorders, and the moved favourite is briefly highlighted
- or a nomination card appears
- or, when neither changes, "Kept. Hyperion won't ask about this pair again."

Why duels stay out of ranking: a pairwise "meant more" is a statement about memory, not about what to play next. Converting it into weights would move ranking silently, which the coordinator ruled out.

### 7.10 Versions and the top-20 read (my call)

- **Policy version.** `recommender/version.py` moves from `evidence-v1.7.4-anchor-without-self` to `evidence-v1.8.0-declared-favourites` in ticket 1 (new eligibility code, claim, channel spec and Similar input). Saved runs regenerate on their next current read.
- **Builder version.** Unchanged. Favourites are current testimony and never enter a profile snapshot.
- **Tickets 2 and 3.** They change no versions. Shelf answers use ticket 1's write and anchor path unchanged, and duels touch no ranking input.
- **The preview option.** Ticket 1 adds a repeatable `--favourite PROMPT:APP_ID` to `backend/scripts/preview_runs.py`. It injects favourites in memory with `replace(captured.ranking, favourites=...)` before retrieval, so retrieval and ranking both see them. It still writes nothing and rolls back.
- **The dated read.** The operator runs it against live data with the analysis-loop container recipe: `--top 20`, every mode and scope, once without and once with the five favourites Dennie chooses. The evidence goes to `docs/superpowers/execution/2026-11-11-favourites/real-library-read.md`.
- **What the read checks:**
  - no declared favourite appears as a pick
  - no edition of a favourite is cited by that favourite
  - picks that no favourite touched keep their reason and order
  - per mode, how many of the top 20 cite a favourite
  - in Similar, whether favourites crowd out observed anchors

If they crowd them out, the fallback is to drop the Similar-scoring input (one change in `pipeline.py`) and keep retrieval plus reasons. The fallback is a judgement for the read, not a rule set in advance.

## 8. Copy rules

All new user-visible copy lives in `frontend/src/lib/favourites.ts`, and a test scans it with the new components for these banned strings:

- dropped, bounced, abandoned, gave up, barely started
- love, loved
- points, streak, badge, score, progress
- `%`
- any `\d+ of \d+` pattern

Counts appear only in the consequence sentences of §7.7, which say what the catalog holds. The guess never says "favourite" about an undeclared game, except on the button that declares it.

## 9. Tests (headline; the plan lists them per ticket)

- **Storage and privacy.** Owner export contains all four tables. Erasure cascades. A write under a stale incarnation is 409 `account_context_changed`. A mutation without CSRF is 403 `csrf_failed`.
- **Writes.** Idempotent PUT/DELETE. A revision bump only on a real change to `user_favourites`. `top_five_full`, `favourite_not_for_me`, `unknown_catalog_game` for missing and withdrawn rows, and 422 for a bad prompt key. A shelf PUT replaces the shelf's game.
- **Guess.** The pool rules of §7.5, stable order across reloads, edition de-duplication, slot refill after a removal, and the empty-snapshot copy.
- **Anchor.** Verified and unverified vectors, facets, the top-three IDF tags without mode or descriptor tags, and `None` when there is nothing to anchor.
- **Ranking:**
  - With no favourites, every trace is identical to the current output.
  - A favourite adds `fav:` retrieval citations.
  - The favourite itself is excluded as `declared_favourite` (no state, `unknown`, `unplayed`, `dropped`), and its edition is not. A favourite reported `playing` or `paused` is eligible, is not counted in `exclusions_summary`, and never supports or cites itself.
  - An edition is never supported by that favourite.
  - A Not-for-me favourite has no anchor.
  - Observed claims never cite favourite-only titles.
  - Reason text and strength (`limited` with one favourite, `supported` with two sharing a property) are as in §7.6.
- **Consequence.** `catalog_count` equals the attributes-query count on a fixture catalog. The vector-only and no-anchor copy are covered.
- **Shelves.** The dose is three in fixed order, skipped shelves stay hidden until shown, and no progress string appears.
- **Duels.** Stable pair order and the exclusions of §7.9. Answers bump no revision and leave traces identical. The nomination rule is covered.
- **Copy.** The banned-string scan of §8.

## 10. What the builder decides

The exact Pydantic models and TypeScript types. The search and count SQL, reusing the retrieval predicate rather than writing a second one. How the interest-quota transfer reads "has favourite anchors". Whether `lifetime` in `pipeline.py` feeds anything besides Similar. If it does, keep a separate Similar maximum rather than changing the shared value. Fixtures. Where the trace and replay validators register the new kind and code. The privacy-test entries. Strict frontend validation in the `game-state-api.ts` style. Styling, within the existing `/dna` components.

## 11. Risks

- **Similar crowding.** A single-title vector is sharper than a centroid, so in Similar mode favourites may outrank observed anchors. The top-20 read checks this, and §7.10 names the fallback.
- **Catalog reach.** Favourites from before the catalog cannot be named in v1 (§7.2).
- **Shelf favourites shape taste.** A childhood "made me a gamer" game may not reflect current taste. Removal is one tap, and §12 asks Dennie whether only the top five should shape.

## 12. Questions only Dennie can answer

1. Catalog-only v1 means Xbox 360 and pre-2005 console-only favourites cannot be named. Is that acceptable for v1, or should the `console_title_key` seam (§7.2) be built first?
2. Should every shelf answer shape suggestions (my call), or only the top five, with shelves kept as a record?
3. Should one favourite on its own make a pick "supported", or stay "limited" (my call: limited, and supported only when two favourites agree)?
4. Should a declared favourite be excluded from the picks (my call: yes, exact app only)? **Decided 2026-11-11 (Dennie): yes, except while its reported status is `playing` or `paused`, when it stays eligible as a resumable pick.** See §7.6.
5. Which five favourites should the dated top-20 read use, or may the guess stand in for them?
6. Is `/dna` the right home, or should favourites have their own route (my call: `/dna`)?
