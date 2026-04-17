# Hyperion frontend

Next.js 14 (App Router) + Tailwind + shadcn-ready. This is the presentation
layer for Hyperion — see the design spec in [`../docs/specs/`](../docs/specs/)
for how it fits into the broader architecture.

## Prerequisites

- Node 20 (pinned in `.nvmrc`)
- pnpm 9 (installed via `npm i -g pnpm@9` or Corepack)
- The backend API running at `NEXT_PUBLIC_API_URL` (default
  `http://localhost:8000`) so `/healthz` is reachable

## Setup

```bash
cd frontend
pnpm install
cp .env.example .env.local
```

## Run the dev server

```bash
pnpm dev
```

Open http://localhost:3000 — you should see the "Hyperion" heading and an
"API: ok" pill. That pill is the end-to-end smoke test: it calls
`/healthz` via the `apiFetch` helper in [`src/lib/api.ts`](src/lib/api.ts).

## Lint, typecheck, build

```bash
pnpm lint
pnpm typecheck
pnpm build
```
