# Console title metadata: real-library read (2026-11-08)

Operator-filled after the real run. Status: **not run.** No IGDB credentials existed when
this was built, so nothing below has been measured; every section is a heading to fill.
Spec: `docs/superpowers/specs/2026-11-08-console-title-metadata-design.md` (section 6.3).
Runbook: `docs/runbooks/console-title-metadata.md`.

Before filling anything, redact: no secrets, tokens, account ids or Steam ids. Provider title
names, IGDB names and IGDB URLs are public game metadata and may appear.

## 1. Setup

- Source revision / image deployed:
- Migration 0023 applied (date, backup file name):
- Catalog version before / after the real run:
- Owner projection before the run (the probe in the runbook): `joined`, `native`,
  `native_tagless`, `xbox_matched_by_name`, `xbox_matched_by_igdb`, `xbox_tagged_native`,
  `xbox_untagged_native`:

## 2. Command report

`console-metadata --dry-run` first, then the real run. Paste the full report (one line per
title: family, provider name, resolution, basis, IGDB name, IGDB URL, tags) and the JSON
summary.

| | Titles |
| --- | --- |
| Considered | |
| Matched by IGDB name | |
| Matched by IGDB alternative name | |
| Aliased (reviewed alias confirmed) | |
| Joined to a Steam row (probe `xbox_matched_by_igdb`) | |
| Ambiguous | |
| No match | |

## 3. Probe after the run

`native_tagless` before and after (expected: from 77 to the handful IGDB cannot identify):

## 4. `backend/scripts/preview_runs.py` before and after

Rollback-only, snapshot built in session (recipe: CLAUDE.md "Analysis loop"). Per mode
(`similar`, `playstyle`, `mood`) and scope (`library`, `discovery`), before and after:

| Mode / scope | Anchors before | Anchors after | Top picks before | Top picks after |
| --- | --- | --- | --- | --- |
| | | | | |

## 5. Reading

Which anchors and picks only console play explains (shooters, the Xbox 360 fighting-game run,
Fable and Mass Effect RPGs), and whether the Steam-supported anchors were displaced. Plain
words; nothing is calibration or efficacy.

## 6. Wrong identities found

Every identity that is not the game the owner played (provider name, IGDB name and URL, what
was changed: alias removed, alias corrected, rule tightened). A wrong identity is fixed before
the alias list is kept.
