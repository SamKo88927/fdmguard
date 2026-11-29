# Changelog

All notable changes are recorded here. Versions follow
[semantic versioning](https://semver.org/); before 1.0, minor versions may
change CLI flags and output formats.

## Unreleased

- Dockerfile that runs the MCP server over stdio (for MCP directories such as Glama).

## 0.4.1 - 2026-11-29

### Added

- Real-model example (#2): the BOSL2 "Basic hinge" (BSD-2-Clause) in
  `examples/real/bosl2_hinge`, with its licence, source commit, a script that
  reproduces the STLs, and checked results. The default 1.75 mm pin hole
  passes an exact CAD check but fails fdmguard's FDM checks; `pin_diam=2.1`
  passes.
- Calibration print for issue #3 in `examples/calibration`: a numbered
  three-part print and a results sheet.

### Fixed

- `holes` counted the inside of engraved text (for example a "0") as a pin
  hole. Round recesses shallower than `--min-depth` (default 1 mm) are now
  ignored; also available in the MCP `check_holes` tool.

## 0.4.0 - 2026-11-29

### Added

- Rotation and multi-leg insertion paths (#1): `insertion --path` takes legs
  in assembly order (`translate` and `rotate` about a fixed axis), ending at
  the seated pose. Works in the MCP `check_insertion` tool (`path`), in
  `tradeoff` check specs (`path:` list or file) and in `swept_volume`.
- On a rotation leg the part is grown radially and along the axis (not along
  its motion); see DESIGN.md D7.
- Synthetic bayonet (seated-only recess, swept L-channel, mirrored channel)
  and hinge (lip inside the swing, lip beyond it) cases; example path files
  `examples/bayonet_path.yaml` and `examples/hinge_path.yaml`.
- JSON: insertion results have `path`, and each step has `leg` and `unit`
  (added keys; `schema_version` stays 1).

### Fixed

- `insertion --warn-snap-depth` was ignored by the CLI; it is now used.
- `tradeoff` insertion specs now honour `grow_mode` and `max_snap_length`.

## 0.3.0 - 2026-11-29

### Added

- MCP server: `fdmguard serve` (stdio). Read-only tools `check_insertion`,
  `check_necks`, `check_strips`, `check_holes`, `check_stability`,
  `tradeoff` and `guide`. Each returns the same document as `--json`.
  Listed in the MCP Registry as `io.github.SamKo88927/fdmguard`.
- `mcp` is now a dependency.

### Fixed

- `--json` output is strict JSON: non-finite numbers (for example the
  height / contact width of a part with no bed contact) are `null`, not
  `Infinity` or `NaN`.
- `docs/PRIOR_ART.md`: claims about cadclaw, FreeCAD Animate and Onshape
  narrowed to what their pages state.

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

- `docs/PRIOR_ART.md`: linked pages were opened and the table corrected (the
  SolidWorks page did not render and stays unverified); cadclaw added as the
  closest tool in purpose. From its README, it checks the placed assembly and
  does not describe an insertion-path check.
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
