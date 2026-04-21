# Hyperion

A Steam-first game recommendation engine that builds a deep gamer profile from
playtime, achievements, and play rhythm — then predicts what to play next, with
structured explanations for every pick.

> Status: **Stage A — personal tool build**. See the design spec for the staged
> A → B → C roadmap.

## Design spec

The full product, architecture, and roadmap live in
[`docs/specs/2026-04-14-hyperion-design.md`](docs/specs/2026-04-14-hyperion-design.md).
Read that before making changes.

## Cross-platform notes

This repo is maintained from both macOS and Windows machines. A few rules keep
switching painless:

- **Line endings:** `.gitattributes` normalizes everything to LF. Do not change
  your local `core.autocrlf` setting — let the attributes file do the work.
- **Indentation / encoding:** `.editorconfig` enforces spaces, UTF-8, final
  newlines. Any editor with EditorConfig support (VS Code out of the box) will
  honour it.
- **Paths in code:** always use `pathlib.Path` in Python and `path.join` /
  `path.resolve` in Node. No hardcoded slashes.
- **Services:** Postgres and Redis run in Docker Compose so the stack is
  identical on both OSes. Docker Desktop required.
- **Tooling versions:** `.python-version` and `.nvmrc` pin the Python and Node
  versions (added in stage-A week 1 when the scaffold lands).

## Layout (in progress)

```
hyperion/
├── docs/
│   └── specs/              # design docs, per-stage specs
├── backend/                # Python / FastAPI (stage-A week 1+)
├── frontend/               # Next.js / shadcn (stage-A week 1+)
├── infra/                  # docker-compose, env templates
└── scripts/                # cross-platform task runner entries
```

## Getting started

Prerequisites: Docker Desktop, [`uv`](https://docs.astral.sh/uv/), Node 20,
[pnpm 9](https://pnpm.io), [`just`](https://just.systems/), [`age`](https://github.com/FiloSottile/age),
[`sops`](https://github.com/getsops/sops), and [`gitleaks`](https://github.com/gitleaks/gitleaks).
See [`docs/secrets.md`](docs/secrets.md) for the one-time secrets setup.

```bash
# One-time: after first clone (and after installing tools above)
just bootstrap             # verifies age+sops, decrypts root .env, splits to per-tier,
                           # installs pre-commit hook. Idempotent; re-run anytime.
just edit-secrets          # fill in STEAM_API_KEY, STEAM_ID, etc.
just bootstrap             # regenerate per-tier files with your real values

# Daily: bring up Postgres + Redis (backend + frontend run on host)
just dev                   # includes bootstrap for free

# Each in its own terminal:
cd backend && uv sync && uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload
cd frontend && pnpm install && pnpm dev

# Sanity-check the wiring
curl http://localhost:8000/readyz    # 200 if Postgres + Redis are both reachable
# open http://localhost:3000 — the "API: ok" pill confirms the stack

# Stop services
just down
```

**Before your first push**: run `just bootstrap` to install the pre-commit hook. Until the CI secret-scan workflow lands, the local hook is the only secret-leak guard between your changes and GitHub.

## Data persistence

Postgres and Redis store data in Docker-managed named volumes (`hyperion_pgdata`, `hyperion_redisdata`). Paths on disk:

- **macOS / Windows (Docker Desktop)**: inside the Docker VM, under `/var/lib/docker/volumes/hyperion_pgdata/_data`. Accessible via `docker volume inspect hyperion_pgdata` or the Docker Desktop UI, not directly from the host filesystem.
- **Linux (native Docker)**: `/var/lib/docker/volumes/hyperion_pgdata/_data` on the host filesystem directly.

Run `just backup` to dump Postgres into the `pgbackups` named volume (`/backups/hyperion-<timestamp>.sql.gz` inside the Postgres container, gzipped, rolling 30-day retention). `just restore --latest` reverses it — refuses to run against a non-empty database unless `FORCE=1` is set. Volumes persist across `just down`; remove them explicitly with `docker volume rm hyperion_pgdata hyperion_pgbackups hyperion_redisdata` if you need a clean slate.

**Before Stage B, retarget `scripts/backup.sh` at off-host storage** (Backblaze B2 / S3 / equivalent) and **test restore end-to-end against a non-production database at least once before any paying user exists.** SECURITY.md §7 gate item: "Backup restore tested at least once on a non-production database." The current Stage A setup keeps backups on the same host as the database — if the host dies, backups die with it. Acceptable for a single-author personal tool, unacceptable for public Pro users.

**Note — the Compose setup is hardened, not deployment-complete.** A real Stage A deployment to Hetzner additionally requires a backend Dockerfile + service entry, a frontend Dockerfile or static-export strategy, TLS via the Tailscale sidecar, and the backup hook (deliverable 8 of the security baseline). Do not mistake "hardened" for "deployable."

## Logs

Backend logs are structured JSON on stderr via `structlog`. Every request produces an `event: request.complete` entry with `method`, `path` (no query string — avoids leaking nonces), `client`, `status_code`, `duration_ms`. Auth successes/failures and rate-limit hits emit their own events (`auth.login.*`, `ratelimit.exceeded`). The `mask_query_string` processor replaces `key=`, `password=`, `token=`, `secret=`, `sig=` query params with `***` on any URL-shaped string.

Container stdout/stderr is captured by Docker's `json-file` driver with rotation: 10 MB per file, 3 files retained (30 MB max per service). Inspect live with `docker logs -f hyperion-postgres` or `docker logs -f hyperion-redis`. Host-side processes (`uvicorn`, `pnpm dev`) log to the terminal they were started in.

Security posture, threat model, and A → B gate: [`docs/SECURITY.md`](docs/SECURITY.md).
Secrets workflow (Mac + Windows): [`docs/secrets.md`](docs/secrets.md).
Per-tier READMEs live in [`backend/`](backend/README.md) and [`frontend/`](frontend/README.md).
