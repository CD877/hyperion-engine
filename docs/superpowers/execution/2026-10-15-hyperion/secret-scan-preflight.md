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


## Q2 exact combined implementation delta, 2026-10-16

Selected checkout X:/Projects/Hyperion-worktrees/private-operations; clean source target8f7d2633d18a90cffff3a8a28370ea58a187f3fd, accepted basee8f37a66f7743911aa999aaf9a568647fd42ec09. This contains owned Q2 plus explicitly accepted E1/E2/Q1 merges; it does not scan ignored private runtime/capture/configuration files.

Rechecked official temporary executable C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe SHA25617157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c (8.30.1, archive provenance above). Cleared only process GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML; no baseline/new allowlist/suppression. Executed actual `gitleaks git --log-opts=e8f37a66f7743911aa999aaf9a568647fd42ec09..8f7d2633d18a90cffff3a8a28370ea58a187f3fd --redact=100 --no-banner --no-color --report-format json --report-path C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/q2-delta-8f7d263.json .`.

Actual exit0;24 commits/462131B scanned;0findings/no leaks found. Git independently counted24 nonmerge commits. Protected report SHA25637517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570; bounded log same temporary root/q2-delta-8f7d263.log. Prior actual staged c4a7 scan121493B and1f213 scan4045B each0findings. Process-only PATH enabled the same verified hook tool for commits; hook silence is not substituted for this explicit delta scan. Final report/handoff-only commit receives another explicit delta scan before delivery; its exact resulting hash is delivered in handoff/Git metadata, without a recursive self-hash claim.


### Q2 final executable delta tail

After actual extension-preservation and archive concurrency findings, frozen executable head43d8af783a15b0d5fa903c119eb17b1b20296008 was scanned from the same exact accepted e8f37a66f7743911aa999aaf9a568647fd42ec09 base using the freshly hash-verified identical official8.30.1 executable and `gitleaks git --log-opts=e8f37a66f7743911aa999aaf9a568647fd42ec09..43d8af783a15b0d5fa903c119eb17b1b20296008 --redact=100 --no-banner --no-color --report-format json --report-path C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/q2-delta-43d8af7.json .`. Actual26commits/464610B/exit0/0findings, protected reportSHA37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570; log q2-delta-43d8af7.log. Final handoff commit contains evidence/runbook plus archive-recipe argument/native-shell closure, all staged-scanned by this tool; an explicit final committed delta scan after commit supplies its final SHA/results in handoff without a recursive self-hash claim. No ignored runtime/capture files or real secret material were introduced.


## Q2-R1/R2 fix round1 scoped scan, 2026-10-16

Fix base976a2b2dbef16a1342556c46a56721967d51151d, no upstream move. Verified the same official temporary Gitleaks8.30.1 executable at C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe against SHA25617157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c. Cleared only process GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML; no baseline/new allowlist/suppression. Executed actual `gitleaks git --pre-commit --staged --redact=100 --no-banner --no-color --report-format json --report-path C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/q2-r1r2-staged.json .`:27924B,exit0,0findings/no leaks found. Protected JSON SHA37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570; bounded log q2-r1r2-staged.log.

Scope is canonical-selection existing helper/launch/catalog use, explicit empty-latest refusal, focused synthetic tests and owned runbook/report. No app/image COPY inputs, model, lock, Dockerfile, Compose/D0 guard, real private inputs/resources changed. This scan note is staged and scanned by the same verified hook tool, followed by an explicit final committed scoped-delta scan; exact new commit/range/counters are delivered in postcommit handoff metadata to avoid a self-hash claim. Same-reviewer scoped closure is still required.


## Q2 final adbd runtime evidence scan — 2026-10-16

Runtime/source freeze adbd17e32ee676b92b4218c04654ebee6e59c42f, evidence merge baseae51c162cfcb1762b2806b1b58445abe0ab2d91e. Freshly verified official temporary Gitleaks8.30.1 executable C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe SHA25617157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c (archive provenance above). Cleared only process GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML; no baseline/new allowlist/suppression.

Actual initial staged `gitleaks git --pre-commit --staged --redact=100 --no-banner --no-color --report-format json --report-path <protected-temp>/q2-final-adbd-staged.json .` scanned12938B and stopped with one generic-api-key finding at report197. The candidate was independently confirmed to be the actual Docker container ID from the selected metadata receipt, following an ambiguous service label; no configuration/credential value was introduced. Rephrased the public service/container description, without suppressing the rule. Explicit final staged and committed ae51c162..evidenceHEAD scans follow; their exact counters/head/zero-result SHA are delivered in the final clean handoff to avoid self-hash claims. The scan covers committed documentation only, not ignored protected configs/captures or a full historical-secret audit. App inputs/images/model/locks remain frozen adbd and unchanged by this evidence commit.


## Q2 accepted cb1 package evidence delta scan

Actual application/image source cb1f78ac094ea2e5ed400e001ad1ee08095961b9; evidence merge base d067b77c6c233ef8b806a32ec8706473bf2e6d3d. Reuse the official temporary Gitleaks8.30.1 executable at C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe only after fresh SHA25617157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c verification; original official archive provenance above. Clear process GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML; no baseline/new allowlist/suppression. Exact staged scan `gitleaks git --pre-commit --staged --redact=100 --no-banner --no-color --report-format json --report-path <protected-temp>/q2-final-cb1-staged.json .`, then exact committed `gitleaks git --log-opts=d067b77c6c233ef8b806a32ec8706473bf2e6d3d..HEAD --redact=100 --no-banner --no-color --report-format json --report-path <protected-temp>/q2-final-cb1-committed.json .` are run before handoff. Actual resulting head/counters/report checksum are delivered separately without recursive self-hash claims. Scope is the own evidence-only report/scan note, excluding ignored protected runtime/captures/configs; no whole-history secret audit or app/source change is claimed from this scan.
