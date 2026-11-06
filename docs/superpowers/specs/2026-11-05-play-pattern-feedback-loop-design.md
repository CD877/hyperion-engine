# Play patterns in ranking: observe, ask, then act only on testimony

Status: design v2, approved by Dennie on 2026-11-05. The `claude/bug-sweep` prerequisite is merged and deployed as `ba02007`. v1 of this spec was written on Sonnet 5.5; an Opus subagent reviewed it on 2026-11-05 and its main findings were checked against the code before this rewrite. Review verdict: approve with changes, mostly cuts.

## 1. Where this starts

Play patterns today are descriptive only. `profile/trajectory.py` turns unlock order, spans, hours against HLTB length and provider-reported PlayStation sessions into five per-game shapes plus player-level facts. Nothing under `recommender/` reads them. `session_analysis.py` states that unlock timestamps do not measure sessions, so median session length and the binge score are inert.

The project has already ruled on the obvious next step, "penalise genres the player drops":

- `trustworthy-hyperion-design.md` §184: "Inactive >90 days and >2h proves bounce" is a rejected claim. "Inactivity is observed; dislike/drop requires explicit or independently validated evidence."
- `play-trajectory-profiling-design.md` §141: no archetype is called `dropped`, `bounced` or `abandoned`.
- `recommender/policy.py` line 1: "No observed inactivity, duration or dislike heuristic."

So observed playtime may not move a score. It may only decide which question to ask. The user's answer is testimony, and testimony is already honoured.

## 2. What the live library says (read-only probe, 2026-11-05)

- Explicit labels: `user_game_states` holds 1 row (an exclusion), `recommendation_feedback` 0, `user_preferences` 0.
- Steam only, 96 played of 126 owned: 14 are at or under 2 h and idle 90+ days. PlayStation and GOG hours were not merged in this probe.
- The flagged set already contains non-dislikes: FINAL FANTASY VII (a few minutes on Steam, very likely played on another platform), "Street Fighter V NEW CFN Beta" (a beta client), CHRONO TRIGGER and DOOM (565 and 3,584 days idle, may be played elsewhere).

Conclusion: low hours plus idleness is a good question generator and an unproven classifier. With one user and about 14 flags there is also no sample to prove it on. v1 therefore never promotes it; it only asks.

## 3. Design

### 3.1 Flag (observation, no ranking effect)

A game is flagged `barely_started` when all hold:

- Merged total hours are known and `0 < hours <= 2`. Reuse the trajectory module's `hours_total` (the larger of Steam and the summed consoles, the same rule as taste weights, so PlayStation PC telemetry is not double counted with Steam). Unknown hours never flag. Zero hours is `unplayed`, a different state, never flagged.
- Last played is known and at least 90 days ago.
- If HLTB main length is known, `hours < 0.5 x HLTB main`, so short games are not flagged for being short.
- No completion signal exists for the game.
- No `user_game_states` row exists for it (this also makes every answer permanent).
- It is not in the current report's picks, so the page never says "Play next: X" beside a question about whether X is for the user.
- It is not an uncertain join (`uncertain_app_ids`) or an unjoined native source, which cannot hold a state anyway (catalog foreign key).
- Its name does not look like a beta, demo, playtest, server or tool. There is no catalog type column, so this is a name/tag rule and best-effort; the "Not really a game" answer catches the rest.

Prerequisite: the fixes on `claude/bug-sweep`, which label Xbox hours correctly and feed Xbox achievements into trajectories. Absent Xbox MinutesPlayed needs no separate fix: it stays 0.0 in `_minutes`, and `hours_total` reads zero as unknown, so those titles never flag.

No other bands (sampled, engaged, deep) and no per-facet rates in v1: nothing consumes them, and the trajectory module already emits `hours_per_main`.

### 3.2 Ask

A "Quick check" card on the Decision Report. At most 3 games per visit, in a stable order seeded by hashing steam_id and app_id, so the choice of what to ask is not steered toward likely dislikes. A new small component (the existing `GameStateEditor` is a full form with a Save button) calling `updateGameState`. Neutral copy: no "dropped", "bounced", "gave up" or "barely started" anywhere the user can see; the neutral question is something like "You've played {game} for about {hours}. How would you describe it?". Buttons, with Not for me last:

| answer | stored as | ranking effect |
|---|---|---|
| Still want to play it | `status=unknown`, note "Quick check: want to play" | none; the row stops further asking |
| Skip | `status=unknown`, note "Quick check: skipped" | none; durable, stops further asking |
| Played it somewhere else | `status=played_elsewhere` | hard exclusion (`reported_played_elsewhere`) |
| Finished it | `status=completed` | hard exclusion (`explicit_completed`); still informs taste |
| Not really a game | `excluded=true` | hidden from candidates; still counts in taste anchors |
| Not for me | `enjoyment=not_for_me` | hidden (`reported_not_for_me`) and removed from taste anchors |

Not `paused` (it adds a "remains available to resume" line to the game and, like any reported state, switches off the observed-completion exclusion) and not `dropped` (it adds nothing beyond `not_for_me` on a hidden game). The write is a full-state replace with `expected_revision` 0; an unchanged write is a no-op, which is why Skip needs a note. After the card closes, refresh the report once: each answer bumps the state revision.

### 3.3 Tally (descriptive only)

A script reports how many games were flagged, the response rate, the answer mix, and the false-positive categories (played elsewhere, finished, not a game). There is no promotion gate. Promoting the flag to "independently validated evidence" needs labels from many users and is a Stage B question. Exclusion rules may be added after reading the tally, but answers already given are not re-scored against the changed rule.

### 3.4 What this actually changes in ranking

Only the user's own testimony, through code that exists:

1. A "Not for me" answer hides that game from candidates and also removes it from the taste anchors (`profile/affinity.py` lines 97-99). A source's weight is `log1p(minutes)`: roughly 3.4 for 30 minutes against 8.7 for 100 hours, so a short game is a small but not negligible anchor in a thin facet. This is the real payoff of v1 and should be stated to the user as "we'll stop treating this as a favourite".
2. "Played elsewhere" and "Finished it" fix state gaps that today surface as already-played picks.

## 4. v1 scope

In: §3.1 (on top of `claude/bug-sweep`), §3.2, §3.3. No ranking code changes, no policy version bump, no new table (observations ride the profile snapshot; answers use `user_game_states`).

Cut after review, with reasons:

- Facet-weight proposals (v1 §3.4.2). About 14 flags across 21 facets (which cover only Fighting, RPG and Strategy) seldom produce three Not-for-me answers in one facet. If revived: suppress when the user has deep play in that facet, propose the editor's existing 0.5 "Prefer less" step (per-weight range is 0.25 to 2.0, not 0.7 or 4), do a full read-modify-write of the weight map, and record where the weight came from.
- The validation gate and promotion. It could not pass with one user, and a "validated" band would only act on unanswered games, the least comparable group.
- The facet-rate penalty on unseen candidates (v1 §3.4.3). It put an observed-playtime heuristic into ranking, which `policy.py` forbids.
- The sampled, engaged and deep bands, the per-facet aggregates, and the `evaluation/runner.py` option (it carries no outcome labels).

## 5. Tests

- Flag rules: 0 h not flagged; unknown hours not flagged; a short game under HLTB not flagged; a completion signal not flagged; an existing state row not flagged; a game in the current report not flagged; FF VII with hours on another platform merges above 2 h and is not flagged; an Xbox title with absent MinutesPlayed is not flagged.
- Ordering: the 3 chosen games are stable across reloads for the same user.
- Mapping: each button produces exactly the `GameStateInput` in the §3.2 table; Skip and Still-want-to write a row that stops further asking; refresh happens once.
- Copy: no dropped/bounced/abandoned/barely-started string in the new component (scoped to new code; the existing editor already labels a status "Dropped").
- Ranking: a Not-for-me answer removes the game from candidates and from the anchors. The other five answers leave the anchors unchanged and change no other game's raw score. Three of them hide the answered game itself, and that can shift normalised scores, so compare raw scores.
- Privacy: answers erase with the account (cascade on the account foreign key).

## 6. Decisions settled at approval

1. Wording. Card heading "Quick check". Question "You've played {game} for about {hours}. How would you describe it?", with hours written as "about 40 minutes" or "about 2 hours". Buttons exactly as in the §3.2 table, Not for me last. After Not for me, say "Got it. We won't suggest this game or count it towards your taste." The other answers just remove the question.
2. "Not really a game" stays in the taste anchors in v1. No `affinity.py` change; the effect is small.
3. Markers stay in the note text ("Quick check: ..."). No column, no migration.

## 7. Implementation constraints

- The profile snapshot carries only the facts that do not depend on the current request. The state-row and current-picks filters run when the report is read, because a snapshot can be older than the latest answer or the latest run.
- Refreshing after the card closes must not spend the daily allowance or create a forced run. Use the path `GameStateEditor` already uses (`onSaved` / `onInputsChanged` in `decision-card.tsx`) rather than a new refresh call.
