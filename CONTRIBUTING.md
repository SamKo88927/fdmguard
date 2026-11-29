# Contributing

Thanks for helping. The most useful contribution is a **real print that
disagrees with fdmguard**: a part that passed but jammed, snapped or toppled,
or a part that failed but worked. Open a "Wrong result" issue with the
command, the output and what the print did.

## Rules for changes

1. **Function first.** A change must not make it easier for a part that cannot
   be assembled to pass. Never turn "not checked" into a pass.
2. **Every check change needs a failing and a passing synthetic case** in
   `src/fdmguard/synthetic.py`, with tests. Do not add third-party meshes
   unless their licence allows redistribution, and say which licence.
3. **Keep the exit-code and JSON contract** (see `docs/JSON.md`). A removed or
   renamed JSON key needs a `schema_version` bump and a changelog entry.
4. **Tolerances are starting points.** If you change a default, explain the
   evidence (prints, printer, material) in the pull request.
5. Bigger changes: open an issue first, and update `docs/DESIGN.md` (goals,
   decisions, alternatives) if the design changes.

## Development

```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest -q
sh examples/run_examples.sh
```

The agent skill exists twice: `skills/fdmguard/SKILL.md` (for readers) and
`src/fdmguard/skill/SKILL.md` (shipped in the package). Edit one and copy it
to the other; a test checks that they match.

## Releases (maintainer)

Bump `version` in `pyproject.toml`, `__version__` in
`src/fdmguard/__init__.py` and both versions in `server.json`, add a
`CHANGELOG.md` entry, then push a tag `vX.Y.Z`. The release workflow tests,
builds and publishes to PyPI with trusted publishing. After PyPI has the
version, run `mcp-publisher publish` to update the MCP Registry.
