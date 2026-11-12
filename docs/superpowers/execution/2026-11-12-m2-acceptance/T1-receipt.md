# T1 receipt: pre-freeze input refresh

Date: 2026-11-12. Ticket T1 of the M2 run sheet (`docs/superpowers/execution/2026-11-12-m2-acceptance/run-sheet.md`
on `refs/heads/claude/m2-run-sheet-8080e6`, sections 3, 5, 5.1, 6, 7).

## Decisions (answered by Dennie in this session, 2026-11-12)

| # | Answer |
| --- | --- |
| D1 | Yes, bump Node to 22.23.5 before the freeze. |
| D2 | Disclose: keep PyPI `tzdata` 2026.5 (IANA 2026e) and record IANA 2026f in `limitations`. |
| D8 | The two real-library reads are finished: commit them after a redaction check. |

## Branch

- Branch `refs/heads/claude/m2-t1-input-refresh`, cut from the engine branch `codex/playstation-ingestion` at
  `66b82e1f0fdb3ec91046c8b8e1a5012ec387e36b`, in its own worktree (`.claude/worktrees/m2-t1-input-refresh`).
- Not pushed. Not merged into the engine branch or main. No image built, nothing deployed, no migration, no command
  against the private stack beyond a read-only container listing.

## Node

Source check, 2026-11-12, `https://nodejs.org/dist/index.json`:

| Version | Date | `security` | LTS |
| --- | --- | --- | --- |
| v22.23.5 | 2026-11-11 | true | Jod |
| v22.23.4 | 2026-10-20 | true | Jod |
| v22.23.3 | 2026-09-23 | false | Jod |

`https://nodejs.org/dist/v22.23.5/SHASUMS256.txt` is published.

Image pin. The existing pin `node:22.23.3-bookworm-slim@sha256:efd0ab5780c2…7562` is a single-platform OCI image
manifest (linux/amd64, config `NODE_VERSION=22.23.3`), not the multi-arch index. The new pin follows the same
convention: the linux/amd64 manifest from the `22.23.5-bookworm-slim` index on Docker Hub, read 2026-11-12.

| | Value |
| --- | --- |
| Tag index digest (`22.23.5-bookworm-slim`) | `sha256:e9f565d32859f0cbfb52125eafe8be39390f24dac302dc3cdf566e8ba3ab21ee` |
| Pinned linux/amd64 manifest | `sha256:47725aca53d3295ec2d3be8f62726599b3033cc262edc2c7e429909b3ac599fc` |
| Its config | `NODE_VERSION=22.23.5`, `YARN_VERSION=1.22.22`, created 2026-11-11T18:43:57Z |

Changed lines (four, no other `22.23.x` reference outside docs and `CLAUDE.md`):

- `frontend/Dockerfile` lines 2 and 12 (`build` stage and runtime stage `FROM`).
- `.github/workflows/ci.yml` lines 72 and 107 (`node-version`).

Line endings unchanged (0 CR bytes before and after in both files). `CLAUDE.md` "Release gates" still describes the
22.23.3 private-loopback qualification; that is history and was not edited by this ticket.

## Python

- The backend base `python:3.12-slim-bookworm@sha256:2ed6491b93cd…179d` is a linux/amd64 manifest with
  `PYTHON_VERSION=3.12.15` (config created 2026-10-06), as Q2 qualified.
- python.org (releases API, 2026-11-12) lists **Python 3.12.16, released 2026-10-25**. 3.12 is in its security-fix
  phase, so 3.12.16 is a newer security patch than the pinned 3.12.15.
- Today's Docker Hub `3.12-slim-bookworm` and `3.12.16-slim-bookworm` both resolve to index
  `sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df`.
- Dennie decided on 2026-11-12, after the first T1 commits: bump before the freeze.
- New pin, same convention as before (tag `3.12-slim-bookworm`, linux/amd64 OCI image manifest):
  `sha256:0f086103b026048cc50cb5da25ec435c023c5241a83fc44daea593377abc61c4`. Its config says linux/amd64,
  `PYTHON_VERSION=3.12.16`, created 2026-11-05T08:01:02Z. It comes from the index above, which both tags shared on
  2026-11-12.
- `actions/python-versions` `versions-manifest.json` lists 3.12.16 as stable with a linux x64 build for Ubuntu 24.04,
  so `setup-python` can install it on `ubuntu-latest`.
- Changed: `backend/Dockerfile` lines 3 and 10 (`dependencies` and `runtime` stages), and `.github/workflows/ci.yml`
  lines 38, 46, 94 and 101 (`python-version` and `uv sync --python`). Line endings unchanged. `backend/.python-version`
  says `3.12` and needed no change.
- This changes backend build inputs. No backend suite was run here: the bump changes no source file, the host venv is
  Python 3.12.13 and not the image runtime, and the database tests need a strict D0 target. T3 (suites) and T5
  (package build, smoke, OS advisory compare) prove the new base on the frozen candidate.

## tzdata (D2)

- `backend/pyproject.toml` pins `tzdata==2026.5`; `backend/uv.lock` has `tzdata` 2026.5 from PyPI.
- Mapping confirmed: `tzdata.IANA_VERSION` in the locked package reports `2026e`.
- Per D2, no bump. IANA 2026f (Cuba stays on -04 past 1 Nov 2026; leap-second table dropped) goes in the report's
  `limitations`. The OS tzdata in the datastore images is separate and does not drive the app.

## The two real-library reads (D8)

- `docs/superpowers/execution/2026-11-08-console-title-metadata/real-library-read.md` (+111/−20)
- `docs/superpowers/execution/2026-11-09-playstation-catalog/real-library-read.md` (+337/−14)

Copied byte-for-byte from the engine worktree and committed on this branch. Redaction check over the added lines:
no Steam ID or 17-digit number, UUID or account incarnation, email, gamertag/XUID/PSN online ID, token, secret,
cookie, `.env`, local path, or play hours. They name owned game titles and aggregate counts, the same kind of content
as the committed analysis-loop and completion-unlocks reads.

Both files are outside the app build contexts (run sheet 5.1: docs carry no new images).

The engine worktree still has both files as uncommitted modifications, byte-identical to what is committed here.
They were not restored there, because this ticket does not merge. Before merging this branch into the engine branch,
run `git checkout -- <both paths>` in the engine worktree (lossless once this branch is merged), or the merge will
refuse to overwrite them.

## Private stack (read-only)

Container labels on 2026-11-12: api, worker and web run images with revision
`2cbcbafcc4981a237d341696a6194803907e8a42`. The go-live of `66b82e1` has not happened. The schema revision was not
queried.

## Frontend checks

Run from `frontend/` in this worktree after `pnpm install --frozen-lockfile` (exit 0). Host runtime: Node v22.19.0,
pnpm 9.15.9. The host Node is not the pinned 22.23.5; these checks prove the source, not the image or CI runtime.

| Command | Exit | Result |
| --- | --- | --- |
| `pnpm test` | 0 | 37 test files, 488 tests passed, none skipped |
| `pnpm typecheck` | 0 | `tsc --noEmit` clean |
| `pnpm lint` | 0 | No ESLint warnings or errors |
| `pnpm format:check` | 0 | All matched files use Prettier code style |
| `pnpm build` | 0 | Compiled successfully, 8 static pages generated |

The Node bump does not touch any file these checks read; they confirm the branch tip is green, not the new runtime.
Backend checks were not run: T1 changes no backend file.

## Open

- Commits on this branch land on the engine branch at the start of the bug-fix window (run sheet 5.1), by whoever
  is told to merge.
