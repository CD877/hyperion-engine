# Hyperion-owned game identities

## Intent and authorization
The user approved Hyperion-owned permanent game and release IDs for every listed game, proper Steam/PlayStation links, preserved history/trophies/recommendations, and distinct remakes/editions. Implement and update the existing private instance. Unlimited testing refreshes must remain enabled.

## Identity model
- A permanent opaque UUID-backed `hyp_g_<uuid>` identifies a Hyperion game. A `hyp_r_<uuid>` identifies one release/edition/platform version. Names and provider IDs are attributes, never the permanent Hyperion key.
- Use normalized public game/release/provider-reference tables with constraints. Retain numeric catalog app_id and existing catalog_id as compatibility keys; do not re-key any existing history, feedback, achievements, profile, feature or report row.
- Every existing catalog row gets a durable Hyperion game identity and its appropriate release(s). All production insert/publication paths must create identities for future rows. Backfill is transactional and rerunnable; renaming, repeated publication and restart cannot rotate IDs.
- Existing reviewed Steam/PlayStation equivalences may share a game identity, but Steam and PlayStation releases retain separate IDs. PS4/PS5 releases and named base/Complete/Director's Cut editions are distinct. Remakes stay separate games; no fuzzy-title or IGDB-only automatic merges. Same name does not establish sameness.
- Provider references are typed and constrained by provider/namespace/external ID. Distinguish actual Steam app IDs, Sony title IDs and trophy-set IDs from the curated PlayStation catalog alias. Never claim an internal slug is a Sony ID.
- Where existing source aliases represent related editions, share only the proven parent game; retain the original source edition name and release identity. Never stamp source ownership of the PC edition.
- Imported PSN games that cannot safely join a catalog edition still receive stable source identities. Keep unresolved/conflicting relationships explicit and excluded from false ownership claims; no forced joins. Non-game media gets no game identity.
- Trophy sets and earned trophies keep original provider IDs and data. Bind to a release only when the source relationship supports it; ambiguous trophy relationships remain unresolved rather than guessing. Preserve all raw evidence, dates and account fences.

## Compatibility and use
- Hyperion IDs must be usable through a resolver API, not just unused columns. Provide a read-only authenticated catalog resolver by Hyperion game ID with associated releases, provider references and legacy catalog keys.
- Recommendation responses expose additive live `catalog_identities` metadata keyed by decimal legacy app_id. This is outside immutable `run` content, like cited_titles. Old report hashes and old feature/profile hashes must stay identical; do not mutate saved reports to add IDs.
- PSN game/trophy response rows expose nullable Hyperion game/release IDs from account-scoped bindings. Raw trophy/history payloads remain unchanged. Existing ranking continues through compatibility keys; identity mapping must not drop evidence or change ownership certainty.
- Normal recommendation cards remain simple. Show IDs/release links only under the existing Advanced details section; old responses without identity metadata remain valid. ID lookup must never fabricate a Steam URL for a native game.
- Add identity associations to private export only with correct ownership scoping if private binding columns/tables are introduced. Erasure must remove private bindings while preserving public metadata as appropriate.
- Default implementation choice: no external services, new credentials or dependencies. Use existing Python/SQLAlchemy/PostgreSQL/Next.js stack. Assignment/lookup must be bounded and transactional; no network calls during migration or recommendation reads.

## Verification and private rollout
- Preserve a read-only pre-change baseline: catalog keys, feature/profile/report fingerprints, PSN evidence/trophy counts and payload fingerprints, membership/correction references, history source coverage and reported hours.
- Verify additive migration against populated old schema, rerun/idempotency, rename stability, future inserts, concurrent assignment, collision/ref reassignment refusal, Steam/PS links, remake/edition boundaries, unmatched/media handling, trophy provenance, account isolation and saved-report compatibility.
- Fresh backend affected/full integration checks as appropriate; frontend suite/types/lint/build; one independent final review. Fix concrete failures before release.
- Commit clean source, build pinned images, stop app writers for a verified backup, apply additive migration and explicit idempotent backfill in the selected private stack, restart and smoke check. No historical deletion, migration downgrade, public deployment or pushes.
- Live prove all listed catalog games have identities, expected Steam/PS links, stable repeat IDs, intact historical fingerprints and profile totals, new cross-platform recommendations and successful unlimited refresh.

## Builder discretion
Choose normalized table layout, internal UUID storage, migration SQL, publication hooks and efficient query helpers to satisfy these invariants. Prefer a small focused identity module. For ambiguous source relationships keep an explicit unresolved state. Do not redesign ranking, expand the public game catalog or add new account platforms in this change.
