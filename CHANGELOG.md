# Changelog

All notable changes are recorded here. Versions follow
[semantic versioning](https://semver.org/); before 1.0, minor versions may
change CLI flags and output formats.

## 0.1.0 - 2026-11-29

First public release (alpha).

- Checks: `insertion` (insertion-path sweep with FDM grow and snap allow-list),
  `necks`, `strips`, `holes`, `stability` (bed contact and toppling screen),
  and `tradeoff` (function gates before print metrics; the original geometry
  is always an option).
- `--json` on every subcommand. Exit codes: 0 PASS, 1 FAIL or nothing
  checked, 2 bad input.
- Claude Code skill in `skills/fdmguard/`.
- Synthetic examples and tests for five real failure cases.
- Design document: `docs/DESIGN.md`.
