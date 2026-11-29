# Changelog

All notable changes are recorded here. Versions follow
[semantic versioning](https://semver.org/); before 1.0, minor versions may
change CLI flags and output formats.

## 0.2.0 - 2026-11-29

### Changed (breaking for `--json` users)

- `--json` now prints exactly one JSON document per call, also with several
  meshes (0.1.0 printed one document per mesh, which did not parse as JSON).
  Every document has the same envelope: `schema_version` (1), `tool`,
  `version`, `check`, `status`, `pass`, `exit_code`, `results`. See
  `docs/JSON.md`.
- Bad input with `--json` prints an `ERROR` document with `error` (exit 2).

### Added

- `fdmguard skill` prints the bundled agent skill; `fdmguard skill --install
  ~/.claude/skills` installs it. The skill is now shipped in the package.
- `docs/JSON.md` (output format), `CONTRIBUTING.md`, issue templates for
  false passes and false fails, Dependabot.

### Docs

- `docs/PRIOR_ART.md`: every linked page was opened and the table corrected;
  cadclaw added as the closest tool in purpose (it checks the assembled pose,
  not the insertion path).
- PyPI install instructions (0.1.0 on PyPI still showed "not published").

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
