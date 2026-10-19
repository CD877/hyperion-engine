# Connected history and recommendation refresh

The user connected PlayStation, then found unchanged suggestions after refreshing and games from another platform labeled absent from their library. Repair the existing private Hyperion app end to end, including related failures in input freshness and provenance. Continue in the selected private-release worktree and deploy to the existing private localhost stack after verification.

## Intended behavior

- PlayStation game history contributes to the existing interest profile, alongside Steam, with its source retained. Confidently matched games appear in My library/history and cannot appear as new discoveries. Sony history is evidence of prior play, not a present license: the card says Played on PlayStation. Unknown/unmatched games must remain visible in the PlayStation panel and matching coverage must be explicit.
- Match unique normalized titles (case, trademark, Unicode, punctuation) and a small versioned explicit alias set for known edition names. No fuzzy matching, sequel truncation, remake conflation, or external credential requirement. Catalog identifiers remain Steam app IDs for this repair; console exclusives lacking catalog entries remain unmatched. One catalog source per canonical match; duplicate regional/console records do not multiply interest strength unchecked. Media apps never contribute gaming interests.
- Retain Steam-specific observational statistics with accurate labels. Add PlayStation observations and provenance; combine positive playtime support for catalog tags/facets and recent last-played support without inventing recent minutes, measured sessions, enjoyment, completion, or difficulty from trophy counts. Trophy summaries and unlock observations can be shown as sourced evidence; trophy semantics are not a ranking pilot.
- PSN writes and disconnect invalidate profile/run identity transactionally using the existing ingestion revision and account incarnation fence. Deploying the changed builder/policy invalidates old snapshots immediately, including already-imported PSN data. Partial imports contribute only available valid evidence.
- Disconnect removes imported provider records from future recommendations; historical reports/profiles remain retained under existing retention rules. Automatic approval review rejected expanding disconnect into permanent deletion of those saved records; the UI must state retention clearly.
- Explicit Refresh suggestions prioritizes eligible alternatives to the latest report in the same scope/mode; ordinary reads remain stable, retrying a request remains idempotent, exclusions still apply. If fewer alternatives exist, reuse is allowed with a truthful note. No random ownership or forced low-quality filler.
- All recommendation surfaces use consistent library/history scope language, platform source labels, and clear Steam-only store actions. No assertion that absence from connected data proves a game is unowned. Current reports regenerate when inputs change; historical reports remain historical.

## Constraints and builder decisions

Use existing Python/SQLAlchemy profile and recommendation contracts, React components, and immutable saved-run architecture. Avoid a schema migration unless investigation proves necessary. No third-party data export, new platform login, new provider credentials, push, merge, or public deployment. Use disposable test databases; preserve live account and credential data. New ranking provenance uses existing JSON explanation/evidence fields. Explicit alias rules and conservative aggregation are implementation decisions, with tests documenting boundaries.

## Verification

Review refinement: recent-game rows show match status and a separate unmatched list
shows up to 100 records, including older imports outside the recent-50 preview.
Per-source recent support is filtered at request time; snapshot caching must not
extend individual source freshness. Finalization rechecks source contributions and
the previous issued report before spending refresh quota.

Regression tests must demonstrate cross-platform discovery suppression (including Horizon Zero Dawn), PSN-only profile support, unknown Steam coverage with positive PSN evidence, account isolation, no media/ambiguous title matches, invalidation after write/disconnect, refresh variation with fallback, unchanged ordinary generation/retry behavior, and source-aware UI labels. Run relevant backend and frontend suites, type/lint/build checks, review the entire change, deploy pinned images, verify real saved runs and UI with the connected account. Report exact live matching coverage and any limits.
