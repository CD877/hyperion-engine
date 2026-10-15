# Secret-scan tooling preflight — 2026-10-15

This is tooling preparation and evidence for the frozen commit below. It is not final Q3 completion or evidence for later integrations. No product code, original main checkout, global configuration, or private evaluation payload was modified or scanned.

## Target and repository policy

- Integration checkout: `X:\Projects\Hyperion-worktrees\private-release`.
- Frozen target and HEAD before/after scan: `7527a851ff3a826fd7f7de7c62b0c91167df9252` (reviewed D0 + R6a integration).
- Product baseline supplied by controller: `94e5559f1c0a45e275d0f92435c24511aa4da71a`.
- Repository inspection: `.pre-commit-config.yaml`, `.gitleaks.toml`, and `.gitleaksignore` are absent. `scripts/pre-commit.sh` uses `gitleaks protect --staged --verbose`; `justfile` uses `gitleaks detect --source=. --verbose`; `.github/workflows/security.yml` uses `gitleaks/gitleaks-action@v2` with full Git history. None pins the local binary version. `docs/SECURITY.md` includes a last-30-commits scanning gate.
- No executable was found on PATH or in the targeted pre-commit/WinGet/Scoop/Chocolatey cache locations. The existing unavailable-tool qualification is resolved for this task-local tool only.

## Verified temporary tool

- Version output: `8.30.1`.
- Official release: <https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1>.
- Archive: <https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_windows_x64.zip>.
- Published checksum manifest: <https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_checksums.txt>.
- Archive SHA256, matched exactly against its manifest entry before extraction: `d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e`.
- Extracted executable SHA256: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`.
- Safe reuse executable: `C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\tool\gitleaks.exe`.
- Parent temporary directory has inheritance disabled and exactly one access rule granting the current Windows user full control; reports/logs inherit that restriction. No global installation or PATH change occurred. Recheck the executable hash before reuse; temporary files may be cleaned by Windows.

## Exact scan and result

The following command was executed from the integration checkout after checking HEAD equals the frozen target. `GITLEAKS_CONFIG` and `GITLEAKS_CONFIG_TOML` were cleared only in the scan process so the repository/default rules applied. No baseline or added allowlist was used.

```powershell
& 'C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\tool\gitleaks.exe' detect `
  --source='X:\Projects\Hyperion-worktrees\private-release' `
  --log-opts='7527a851ff3a826fd7f7de7c62b0c91167df9252' `
  --redact=100 --no-banner --no-color --report-format=json `
  --report-path='C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\scan-7527a851.json' `
  --gitleaks-ignore-path='X:\Projects\Hyperion-worktrees\private-release' `
  *> 'C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\scan-7527a851.log'
```

- Verified at `2026-10-15T20:54:12Z`.
- Gitleaks exit: **0**; JSON findings: **0**; log confirms `no leaks found`; error/fatal log lines: **0**.
- Gitleaks reports **94 commits scanned**. Git independently reports **97 reachable commits = 94 non-merge + 3 merge commits**. This is normal Git patch-history scanning through the pinned root, not a separate merge-result tree scan.
- Current target tree contains **242 tracked files**. No directory/no-Git mode was used; ignored captures, worktree environment files, untracked data, and private evaluation payloads were outside the scan scope.
- Protected JSON report SHA256: `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`. Detailed report and log remain outside Git at the paths above; only sanitized counters are recorded here.

For Q3, reuse the verified executable with an explicitly frozen final target SHA, distinct protected report/log names, full redaction, and the same committed-Git scope. Record the final SHA and fresh results. This preparation scan does not cover later commits, uncommitted changes, or an exhaustive snapshot scan of every historical merge tree.
