# Hyperion — PM Brief

> **Purpose.** This document gives a PM agent the context to direct and steer Hyperion: the mission, the staged business model with its hard gates, where reality currently sits against the plan, and the specific drift risks to guard against. It is a *steering* document. For engineering state-of-the-world, read [`CLAUDE.md`](../CLAUDE.md) (the session handoff, source of truth for code). For the full product thesis, read [`docs/specs/2026-04-14-hyperion-design.md`](specs/2026-04-14-hyperion-design.md). For security posture, [`docs/SECURITY.md`](SECURITY.md) is authoritative.

**Owner:** Dennie Charles (solo dev). **Today:** 2026-06-09. **Current stage:** A (personal tool), feature-complete and slightly ahead of plan.

---

## 1. Mission in one paragraph

Hyperion builds a deep gamer profile from Steam data (owned games, playtime, achievements, play rhythm) and predicts what to play next. The differentiator is **playstyle-first** recommendation: it models *how* a person plays — completionist vs. grazer, marathon vs. short-burst, difficulty-seeker vs. comfort-player — and weights those "how-you-play" signals at **80%** against **20%** taste similarity, producing cross-genre surprises justified by structured "Why?" explanations. Steam-only for v1, architected so other providers (PSN/Xbox/GOG/Epic) plug in later without touching the profile or recommender.

**The one sentence to keep everyone honest:** *the product is not "if you liked X you'll like Y" — it's "this fits how you play, even though it's a genre you've never tried."*

---

## 2. The staged model and its gates

Three stages, each with a **concrete gate and a money model**. The spec is explicit: gates are honest — a failed validation is a reason to stop or pivot, **not to push on**. This is the single most important thing for a PM to enforce.

| Stage | What it is | Gate to advance | Money |
|---|---|---|---|
| **A — Personal tool** (Months 0–3) | One user (the author). Full engine, all 3 modes, structured Why?, polished Gamer DNA card. Local-only. | **Author personally acted on ≥3 recommendations** (bought or played) they wouldn't have found otherwise. Not user counts, not revenue. | $0 in, ~$15/mo out. Pure cost center, expected. |
| **B — Public consumer launch** (Months 4–9) | Public web app, Steam OAuth, free + Pro ($4–5/mo) via Stripe, LLM Taste Narrative, Sale Radar, affiliate links, catalog expanded ~20k → ~80k. | Targets (not promises): 5k–15k free users, 2–4% Pro conversion, $500–2k/mo gross. Breaks even on infra at ~20 Pro users. | Pro subs primary; affiliate compounds with traffic. $40–80/mo infra out. |
| **C — B2B / data layer** (Month 10+) | Same backend exposes paid APIs, sells aggregate playstyle insights to publishers, embedded rec widgets. Only if B works. | One $2k/mo API customer + insight sales by month 15+. Upper band $5k–15k/mo by year 2 if stages compound. | API + data revenue. |

**The Stage A gate is a user action, not a code task.** No amount of engineering moves it. The PM's job in Stage A is to push the author toward *using the product and acting on picks*, and to resist building more engine as a substitute for hitting the gate.

---

## 3. Where we actually are (vs. the 12-week Stage A plan)

Stage A's build order (spec §8) ran Weeks 1–12. **All engineering blocks are done, and one Stage B feature shipped early.** Status against each done-bar:

| Weeks | Block | Status |
|---|---|---|
| 1–2 | Foundation + Gamer DNA card (polish benchmark) | ✅ Stack scaffolded, Steam login live, DNA card on `/dna` |
| 3–4 | Ingestion + catalog seed (~20k, tags, achievements, covers, HLTB) | ✅ 19,219 games, 100% embeddings/tags/covers, 60% HLTB |
| 5–6 | PlayerProfile computation (traits, embeddings) | ✅ Full trait set + behavioural traits from 12.9 yrs of achievement timestamps |
| 7–8 | Recommender (3 modes, MMR, explanations, `POST /recommend`) | ✅ Similar + Playstyle + Mood all live, structured Explanation traces |
| 9–10 | Recommendation UI + structured Why? | ✅ `/recommend` 3-tab UI, rec card, profile/DNA pages |
| 11–12 | Polish + **self-validation + ship gate** | ⏳ **The gate is the only open Stage A deliverable** |

**Shipped ahead of plan (was Stage B):** Pro-tier LLM Taste Narrative (`POST /recommend/narrate`, `claude-opus-4-7`, prompt-cached, deployment-gated by API key). The spec explicitly lists LLM narration as "NOT in Stage A." See §6 — this is the main scope-discipline flag.

**Test/quality state:** 277 backend tests passing, 4 skipped, 2 known-unrelated failures. Frontend lint + typecheck clean.

---

## 4. Gate status — the one thing that matters right now

The A→B gate needs **≥3 acted-on recommendations** the author wouldn't otherwise have found.

- **Confirmed: 1** — Halo Wars Definitive Edition (author confirmed actionable interest).
- **Fresh, unverified:** five Fighting-genre picks now surfacing in top-20 Playstyle (Mortal Kombat 1 #2, Capcom Fighting Collection #7, Injustice 2 #9, Street Fighter IV #15, MvC Fighting Collection #18). These appeared only after the genre-fingerprint fix; the author hasn't reacted to them yet.
- **Negative signal handled:** the author dismissed several turn-based/RTS picks (DoW III, CoH 3, GalCiv I) as "not interesting" — RTS is a leap they haven't taken. The engine was retuned around the author's self-stated "Civ + Fighters" identity.

**Gate is one good session away.** If any 2 of the fresh fighting picks stick, Stage A is done. **The PM should drive that session, not more feature work.**

---

## 5. Outstanding Stage A items (none are new engine work)

1. **Hit the gate** (user action) — run all 3 modes against the real library, act on picks. Highest priority.
2. **End-to-end browser click-through is unverified.** Routes probe correctly and unit/type/lint are green, but no one has clicked through `/dna`, the "played elsewhere" exclusion flow, undo, and `/profile/snapshots/status` in a logged-in browser. A verification gap, not a feature gap.
3. **Weekly snapshot scheduling** (user action) — wire `just snapshot` to Windows Task Scheduler so forward-looking playtime analytics accrue. Without it the "compounds over months" rationale doesn't start ticking.

---

## 6. Drift risks a PM must actively guard against

This project's stated philosophy is **"ruthless by design"** (spec §8). The failure mode for a solo project at this exact point is *building more engine instead of closing the gate*. Specific watch-items:

- **Scope creep past the gate.** LLM Taste Narrative (a Stage B Pro feature) already shipped during Stage A. It's good work, but it's evidence of the gravitational pull toward "more engine." Every further enhancement before the gate is closed should be challenged: *does this help act on 3 recommendations, or is it avoidance?*
- **Green tests ≠ working product.** A hard-won lesson this project already paid for: the genre fingerprint passed every test while silently omitting half the author's identity (1,370h of fighting games were invisible). Only user pushback caught it. **After any ranking change, inspect the real top-10, not fixtures.** A PM should treat user pushback as a debugging signal, never a complaint to smooth over.
- **Polish is the commercial lever, not decoration** (spec §6). The spec mandates **30–40% of time on UI polish** and that the DNA card be "screenshot-worthy enough a friend says 'cool, can I have one?'" Stage B "launches when the polish is ready, not when the engine is." The unverified browser flows (§5.2) are a polish/verification debt that matters more than it looks.
- **Don't start Stage B before the gate.** No Stripe, no public signups, no LLM-as-default until ≥3 acted-on picks. The money model only works if the engine first proves itself on one real user.
- **Security is the author's #1 priority** and treated as spec, not aspiration. Stage A's perimeter is **Tailscale** (no public ingress). `SECURITY.md` is authoritative and self-policing (code citations must stay accurate in the same PR). Any move toward Stage B re-opens the §7 gate checklist there (public ingress, secrets, audit trail). Don't let "it works locally" leak into a premature public exposure.

---

## 7. Architecture (one screen, for grounding steering conversations)

Python modular backend + Next.js frontend. **One repo, one deploy** — the four modules are boundaries for testability, not microservices.

```
Ingestion ──▶ Profile ──▶ Recommender ──▶ (ranked games + Why?)
(Steam adapter) (traits +    (3 modes over
                 embedding)   shared candidate pool)
        └──────── Catalog + Vector Store (Postgres + pgvector) ────────┘
                          ▲ Web/API (Next.js + FastAPI)
```

- **Ingestion** — Steam Web API adapter; the plug point for PSN/Xbox/GOG later. One interface: `get_player_profile(steam_id)`.
- **Profile** — pure functions → `PlayerProfile` (taste embedding + structured traits). The "story of how they play."
- **Recommender** — `backend/src/hyperion/recommender/`: retrieval (pgvector kNN + filters) → 3 mode scorers → MMR diversify → structured `Explanation`. The Pro narrator reads the same `Explanation` object the free Why? card formats.
- **Catalog + Vector Store** — Postgres 16 + pgvector, ~20k games, refreshed by background jobs not user requests. Redis caches Steam responses.

**Stack:** Python 3.12 / FastAPI / `sentence-transformers` (all-MiniLM-L6-v2, 384-dim, local) / Next.js 15 (App Router) / shadcn-style + Tailwind / Framer Motion. Steam OpenID auth. Docker Compose for datastores; backend + frontend on host.

---

## 8. Commands a PM agent may need to reason about

All via [`Justfile`](../Justfile) (runs through Git Bash on Windows):

| Command | Does |
|---|---|
| `just dev` | Datastores in Docker + backend on host (auto-reload). Runs `bootstrap` (sops secrets) first. |
| `just frontend` | Frontend dev server (second terminal). |
| `just snapshot` | One Steam playtime snapshot → `playtime_snapshots`. **Wire to weekly Task Scheduler.** |
| `just migrate` / `migrate-status` / `migrate-new "msg"` | Alembic. Migrations never auto-run on startup (SECURITY.md SR7). |
| `just check` | Full CI mirror: ruff + mypy (backend), lint + typecheck (frontend), gitleaks. |
| `just backup` / `just restore` | Local Postgres dump/restore (Stage A local-only). |

Backend tests: `cd backend && uv run pytest` (single test: `uv run pytest tests/path::test_name`). Frontend: `pnpm lint`, `pnpm typecheck`. Run the recommender directly against real data without HTTP — snippet in `CLAUDE.md` § "Running the recommender directly."

---

## 9. Recommended PM posture for the next stretch

1. **Drive the gate to closed.** One focused validation session beats any feature. Track acted-on picks explicitly; the fighting picks are the live candidates.
2. **Clear the two user-action items** (Task Scheduler, browser click-through) — cheap, and the second is also a polish-confidence check.
3. **Hold the line on Stage B.** Frame every "wouldn't it be cool if…" against the gate. The spec already pre-cut these items for a reason.
4. **When the gate closes, plan Stage B deliberately** — Stripe + Pro tiers, Sale Radar, affiliate links, catalog 20k→80k, and "no ugly Stage B": the polish bar set by the DNA card applies to the whole public surface. Re-open the SECURITY.md §7 public-launch checklist *before* any public ingress.
5. **Honor the stop option.** If the author can't honestly find 3 picks worth acting on, the spec says rework the profile signals or park the project. Both are legitimate. A PM that protects this option is doing its job.
