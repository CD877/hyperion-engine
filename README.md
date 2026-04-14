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

Only `docs/` exists right now — the rest lands in stage A week 1.
