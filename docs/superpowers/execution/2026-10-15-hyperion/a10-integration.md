# A10 integration evidence — 2026-10-15

Selected clean integration base: 236e6c3339b59a79de40a82456df12bf041b20bf in X:\Projects\Hyperion-worktrees\private-release, branch codex/hyperion-private-release.

Reviewed source 01e307275c3aea7804621aa7d6cd92334349b684 integrated as 1a7d4de; scoped reviewed fix 40d98b714bdc46b2f6586250b95807e8b2758509 integrated as c49dc13. Both cherry-picks applied without conflicts. Exact git diff of all eight original prefix paths against reviewed fix head returned exit0; the only product integration changes are the reviewed prefix and bounded non-ASCII CSRF fix. Independent task review is PASS through the fix, with downstream routes/client rollout excluded. Parent exact-commit scans reported zero findings; no same-content SQL test repetition was warranted.

No uncommitted durable-sync worker files were picked. Original source, user/untracked files and ignored private baseline artifacts were not copied, removed or modified. R1 is in independent review: reported final299passes +1Windows setup error and focused1pass. D1b continues durable-sync implementation. Two minor baseline-test compatibility fixes remain pending. This is producer-prefix integration evidence, not private-release completion.
