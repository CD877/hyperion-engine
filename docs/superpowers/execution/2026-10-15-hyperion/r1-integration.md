# R1 integration evidence — 2026-10-15

Selected clean base1383de7c7a81b47dd1766cd30dd7eb65ed7f7de1 in X:\Projects\Hyperion-worktrees\private-release, codex/hyperion-private-release. Exact independently reviewed sequence:

- aaf24f631698cd15fe4b74873e7df5af8b673119 -> f935687d7d9b1229d5d9032b9d7f9837f56e069a
- a381892a664ae87880d7725aa5d9a95b6c1d5d04 -> f26c6f952c8330832a833cbe85cd998b8888d8be
- dacdc131fe93d28c8d8948ed9e72063966fa78d2 -> 1d60a37f6b445d23895fa34da5b2bcdce058ef7a
- 9c22c08fff9c6719028f2a6f212b2440a52513d3 -> 9e7aac8406d5dd6f8c6baea0f62f3aee1237ce68

All cherry-picks applied without conflicts. Exact git diff against reviewed final source returned exit0 for all24 changed R1 paths (22 backend/config paths plus evidence fixture/report). A10 product/fixture paths remain identical to base1383de7. Independent review PASS closes the sole CLI serialization compatibility finding; focused reviewer2passes, author92pure-profile passes. Earlier final bounded aggregate299passes +1Windows setup error and focused recovery1pass remain recorded, not relabeled green. No same-content suites were repeated.

Original source/user changes and ignored private baseline artifacts were not changed or copied. D2 remains isolated at its own1383de7 base with uncommitted owned implementation work; this integration does not move that task HEAD. D1b continues durable-sync/main.py ownership. Q1 host reliability and final integrated gates remain open.
