# Hyperion

**A game recommendation engine that tells you what to play next, and shows its evidence.**

Hyperion builds a player profile from what you have actually done across Steam, PlayStation, Xbox and GOG, ranks candidates against it, and returns decisions rather than a feed: play this next, buy or wishlist that, wait on this one, you already played that elsewhere. Every pick carries the facts that support it. Anything the data cannot support is shown as unknown, not guessed.

[![ci](https://github.com/CD877/hyperion-engine/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CD877/hyperion-engine/actions/workflows/ci.yml)
[![security](https://github.com/CD877/hyperion-engine/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/CD877/hyperion-engine/actions/workflows/security.yml)

Python 3.12 · FastAPI · SQLAlchemy async · PostgreSQL 16 + pgvector · Redis · sentence-transformers · Next.js 15 · React 19 · TypeScript

![The decision report: one lead pick, with the evidence behind it](docs/images/decision-report.jpg)

![The profile page: play history across three platforms and the strongest interests drawn from it](docs/images/profile.jpg)

## Why it exists

Storefront recommenders optimise for what you might buy. Hyperion is for the other problem: you own more games than you will ever finish, and you want a defensible answer to "what should I actually play tonight?". That needs a profile grounded in behaviour across every platform you play on, not a purchase history from one store, and it needs honesty about what the data can and cannot show.

## What is in the box

**Cross-platform history, one profile.** Steam imports run through a durable sync worker with leases, checkpoints and bounded retries, so a partial or private response never corrupts what was already known. PlayStation trophies and play history connect through a sealed token and already feed profiles and recommendations. Xbox (Microsoft OAuth, plus a public gamertag mode, including Xbox 360 history) and GOG (public profile, no credential stored) are imported and displayed, and kept out of ranking until their evidence is wired in, with one exception: an Xbox achievement that shows a game was finished keeps that game out of the picks. Titles are matched across platforms through a game-identity layer.

**An evidence-first profile.** The profile builder produces a versioned profile with per-source contributions and keeps immutable snapshots. Unlock timestamps are stored as observations, never turned into invented play sessions. A play-trajectory layer adds rule-based "how you play" observations with auditable rule firing; it is displayed, and deliberately not yet consumed by ranking.

**Decisions, not a list.** Retrieval is a pgvector nearest-neighbour search over about 19k catalogue titles embedded with a pinned, byte-verified MiniLM encoder. Three modes (Similar: anchor cosine; Playstyle: tag and facet overlap; Mood: recent play) and three scopes (My library, Discover, Either) run through one pipeline: explicit preferences first, then ordering, then diversity, then factual reasons. Each run is saved immutably with its full inputs, so any recommendation can be replayed and audited later.

**Users own their data.** Opaque server-side sessions, CSRF on every mutation, account-context fencing on newer routes. `GET /me/export` streams a complete owner-scoped export. `DELETE /me` is backed by two durable erasure journals written before the database commit, and restores stay quarantined until the journals are reconciled.

**Evaluation that resists self-deception.** A frozen baseline exporter, a candidate-repository port for offline replay, and measurement tooling for latency and storage. Every ranking change ends with a dated human read of the real top 20, because green unit tests have been wrong about this product before.

## Architecture

```mermaid
flowchart LR
  subgraph sources ["Sources"]
    S["Steam Web API"]
    P["PlayStation"]
    X["Xbox Live"]
    G["GOG"]
  end
  subgraph catalog ["Catalogue pipeline (offline)"]
    SS["SteamSpy seed"] --> EMB["MiniLM 384-d embeddings"] --> TAGS["Tags, HLTB, IGDB ids"]
  end
  W["Durable sync worker<br/>leases, checkpoints, retries"]
  DB[("PostgreSQL 16 + pgvector")]
  R[("Redis<br/>sessions, leases, quota")]
  PB["Profile builder<br/>versioned evidence profile"]
  RK["Ranking pipeline<br/>retrieve, mode, preferences, diversity, reasons"]
  RUN[("Immutable saved run")]
  API["FastAPI"]
  UI["Next.js<br/>/dna, /recommend, /decision-report"]
  J[("Erasure journals, two copies")]
  S --> W
  P --> W
  X --> W
  G --> W
  W --> DB
  TAGS --> DB
  DB --> PB --> RK --> RUN --> API --> UI
  API <--> R
  API --> J
```

API and worker are two processes of one application sharing Postgres and Redis; there is no separate broker. Schema migrations (22 so far) are explicit and never run at startup.

## The bug that shaped the project

Early versions inferred a lot: session length from achievement-timestamp clustering, difficulty appetite, completion curves. The unit tests were green. The product was wrong. The genre fingerprint kept only the five heaviest tags, which silently dropped 1,370 hours of fighting games, and a hard-coded 45-minute session constant was standing in for real behaviour.

The response was structural, not a patch. Every inference that could not be evidenced from the data was removed and now returns unknown. Claims in the UI must cite a stored fact. Scores are internal; what the user sees is evidence. The behavioural layer is being rebuilt on top of dated observations (the play-trajectory work above), with a design document, a real-library read and the rule changes it forced recorded before anything reaches ranking. "Tests prove the math, not the product" is a written rule in the handoff document.

## How it was built

One developer, since April 2026, directing AI coding agents (Claude Code and OpenAI Codex) through written specifications, test-first plans, independent review passes and evidence gates. Agents did not get merge authority: a coordinator role selected accepted heads and owned integration. The record is in the repository:

- `docs/superpowers/specs/` design documents, including the trustworthy-Hyperion redesign.
- `docs/superpowers/plans/` test-first execution plans.
- `docs/superpowers/reviews/` and `docs/superpowers/execution/` review findings and dated verification evidence.
- [`docs/SECURITY.md`](docs/SECURITY.md) threat model, implemented defences with their test paths, and an explicit list of what is not yet proven.

Security choices were made deliberately rather than by default. Steam OpenID verification is hand-written and tested against hostile fixtures (forged signatures, replayed nonces, claimed-id bypasses, duplicated fields). Secrets live in a sops+age encrypted file with a drift-detecting pre-commit hook. The packaged release runs read-only, capability-dropped containers with a byte-verified model and no runtime downloads.

## By the numbers

| | |
|---|---|
| Commits since 2026-04-14 | about 400 |
| Backend tests | 155 files; 1,948 passing in the CI run of 2026-11-06 |
| Frontend tests | 30 files; 338 passing in the same run |
| Browser journeys | 30 Playwright tests against the real application with a synthetic provider |
| Source | about 31k lines of Python and 9k of TypeScript, with 30k and 9k of tests |
| Schema migrations | 22 |
| Design, plan, review and evidence documents | 173 |
| Catalogue | about 19k titles, all embedded and tagged |

## Status, honestly

This is a **private validation build** with one real user. Engineering tests and scripted browser journeys establish capability, not human outcomes. What is and is not proven is tracked as gates in [`docs/PM_BRIEF.md`](docs/PM_BRIEF.md):

- Technical acceptance of the private release: pending final evidence.
- Personal efficacy (does it change what the owner actually plays): not yet assessed. The honest target is three recommendations acted on.
- Friend testers: designed for, not started.
- Public exposure: closed, behind the gate in [`docs/SECURITY.md`](docs/SECURITY.md) §7.

An LLM narration path exists in the codebase and is disabled in this build; it returns 503 until it has an evaluation of its own. Xbox and GOG evidence is displayed but does not yet shape ranking; the exception is that an Xbox achievement showing a game was finished removes it from the picks.

## Running it

Development runs the datastores in Docker and the API and web app on the host. Prerequisites and the secrets workflow are in [`docs/secrets.md`](docs/secrets.md); the packaged release is in [`docs/private-operations.md`](docs/private-operations.md).

```bash
just bootstrap      # verify tooling, create and encrypt .env, split per-tier env files
just edit-secrets   # Steam API key and ID, datastore passwords, encoder and journal paths
just bootstrap
just dev            # Postgres + Redis in Docker, API on :8000 with reload
just frontend       # Next.js on :3000, in a second terminal
```

The backend refuses to download its model: `ENCODER_DIRECTORY` must point at the verified MiniLM snapshot. Login fails closed without the two erasure journals. Both are deliberate.

Ports `8000` (API), `3000` (web), `5432` (Postgres) and `6379` (Redis), all on 127.0.0.1, must be free. The compose project is fixed: it is named `hyperion` and its containers are `hyperion-postgres` and `hyperion-redis`, so `just dev` will collide with, or reuse, an existing stack that uses those names or their host ports. If you move the API off `8000`, also change `NEXT_PUBLIC_API_URL`, `STEAM_OPENID_REALM` and `XBOX_REDIRECT_URI` to match.

### First run: encoder snapshot and erasure journals

Neither is created for you by `just bootstrap`; both must exist before login and recommendations work.

**Encoder.** `ENCODER_DIRECTORY` is the absolute path of a directory holding exactly the 11 files of the public `sentence-transformers/all-MiniLM-L6-v2` snapshot at revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf` (file list and sizes in [`docs/superpowers/execution/2026-10-15-hyperion/encoder-artifact-preflight.md`](docs/superpowers/execution/2026-10-15-hyperion/encoder-artifact-preflight.md)): no extra files, no symlinks. The code verifies it against a pinned manifest hash (`MANIFEST_SHA256` in `backend/src/hyperion/catalog/encoder.py`) and never downloads. The repository does not ship the model and has no download script, so you fetch those 11 files yourself from Hugging Face (the pinned revision, not `main`), copy them into one clean directory, then check it:

```bash
cd backend
uv run python -c "from hyperion.catalog.encoder import verify_artifact; print(verify_artifact(r'/absolute/path/to/model'))"   # must print True
```

**Erasure journals.** `ERASURE_JOURNAL_PATH` and `ERASURE_JOURNAL_COPY_PATH` are two journal file paths in two different, not yet existing directories whose parent already exists (for example `/data/hyp-a/journal` and `/data/hyp-b/journal`), ideally on separate storage and outside any database backup. In that example the file is called `journal`, its directory (`hyp-a`, `hyp-b`) must not exist yet and `/data` must; any other shape makes the initialise step fail with `privacy_unavailable`. Set both with `just edit-secrets`, run `just bootstrap` so they reach `backend/.env`, then initialise them once:

```bash
cd backend
uv run python -m hyperion.privacy initialize --quarantined --empty-backup-set-confirmed
```

This refuses to touch paths that already exist. Never re-run it to "fix" a missing journal on a stack that holds data; see [`docs/runbooks/private-data-lifecycle.md`](docs/runbooks/private-data-lifecycle.md).

Then apply the schema once with `just migrate` (migrations never run at startup) and start with `just dev` and `just frontend`.

## Repository map

```
backend/src/hyperion/
  auth/ security/ privacy/              sessions, CSRF, rate limits, export, erasure journals
  ingestion/ sync/                      Steam import and the durable worker
  psn/ xbox/ gog/                       platform connectors
  catalog/                              seed, embed, enrich, tag, canonical ids, verified encoder
  profile/                              evidence profile, play trajectory
  recommender/ decision/                retrieval, ranking pipeline, verdicts, factual reasons
  recommendation_runs/ recommendation_events/   immutable saved runs, attributable events
  evaluation/                           frozen baseline and offline replay
frontend/src/                           Next.js app: onboarding, /dna, /recommend, /decision-report
infra/                                  Compose files, pinned images, private overlay
scripts/                                bootstrap, backup and restore, private package operations
docs/                                   SECURITY.md, PM_BRIEF.md, runbooks, specs, plans, evidence
```

Internal build status in the project's own gate vocabulary: [`docs/private-build-status.md`](docs/private-build-status.md). Development handoff for agents and humans: [`CLAUDE.md`](CLAUDE.md).

## Security

Please report vulnerabilities privately through GitHub's **Report a vulnerability** button; see [`.github/SECURITY.md`](.github/SECURITY.md). The full posture, with each defence and its tests, is in [`docs/SECURITY.md`](docs/SECURITY.md).

## License

Source-visible, all rights reserved. The code is published so it can be read and evaluated; it is not open source, and copying, modifying, redistributing or running it as a service requires written permission. See [`LICENSE`](LICENSE). Third-party dependencies keep their own licences.
