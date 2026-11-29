# JSON output (schema version 1)

Every subcommand accepts `--json`. With `--json`, fdmguard prints **exactly one
JSON document** to stdout for each invocation, also when several meshes are
checked. Human-readable text is not printed. Error messages still go to stderr.

The MCP server (`fdmguard serve`) returns the same document from each tool.

The exit code and the document always agree. Read the exit code first; the
document gives the details.

## Envelope

| Key | Type | Meaning |
|---|---|---|
| `schema_version` | int | `1`. Increases when a key is removed or changes meaning. Added keys do not change it. |
| `tool` | string | `"fdmguard"` |
| `version` | string | fdmguard package version |
| `check` | string | `insertion`, `necks`, `strips`, `holes`, `stability` or `tradeoff` |
| `status` | string | `PASS`, `FAIL` or `ERROR` |
| `pass` | bool | `true` only when `status` is `PASS` |
| `exit_code` | int | `0` PASS, `1` FAIL or nothing checked, `2` bad input |
| `error` | string | only when `status` is `ERROR` (missing file, open or empty mesh, bad options file) |
| `results` | list | one object per mesh (per option for `tradeoff`); empty on `ERROR` |

Every object in `results` has `status` and `pass`. `status` can be more
specific than PASS / FAIL:

| Check | Per-result `status` values |
|---|---|
| `insertion` | `PASS`, `FAIL` |
| `necks` | `PASS`, `NECK` (a body splits after erosion), `THIN` (a body erodes to nothing) |
| `strips` | `PASS`, `FAIL` |
| `holes` | `PASS`, `FAIL`, `NOTHING_CHECKED` (no round hole found along `--up`) |
| `stability` | `PASS`, `FAIL` |
| `tradeoff` | `PASS`, `FAIL`, `UNVERIFIED` (a gate is missing or `unknown`) |

Only `PASS` counts as a pass. `NOTHING_CHECKED` and `UNVERIFIED` are never passes.

## Per-check fields

All lengths are in mm, areas in mm², volumes in mm³. The output is strict JSON: a number that is
not finite (for example `slenderness` when nothing touches the bed) is `null`.

**insertion**: `moving`, `fixed` (file names), `seated_only_pass`,
`start_clear`, `direction`, `travel`, `path`, `step`, `grow`, `steps` (list of
`index`, `leg`, `to_go`, `unit`, `overlap`, `outside`, `inside`), `snaps`
(overlap pieces inside allowed regions), `warnings`. For a straight path,
`path` is `null`, every step has `leg` 0 and `unit` `"mm"`. With `--path`,
`path` lists the legs, `travel` is `null`, `direction` is the first leg's
direction (or `null` if it is a rotation), and `to_go` is the distance left on
that step's leg in its `unit` (`"mm"` or `"deg"`). The pattern `seated_only_pass: true,
pass: false` means the part is clear at the seated pose but cannot travel there.

**necks**: `mesh`, `radius`, `pitch`, `components` (bodies in the input),
`chunks` (bodies after erosion), `chunk_volumes`, `chunk_bboxes`,
`chunks_per_body`, `notes`.

**strips**: `mesh`, `width`, `band`, `layer`, `up`, `thin_fraction`,
`marginal_fraction` (fractions of section area), `worst` (thin regions with
their layer and area), `notes`.

**holes**: top level `pin` and `recommended` (fit name to hole diameter).
Per mesh: `mesh`, `fit`, `need_diameter`, `holes` (list of `cx`, `cy`,
`diameter`, `z0`, `z1`, `ok`). Without meshes, `results` is empty and only the
recommendation is given.

**stability**: `mesh`, `up`, `height`, `contact` (section area by height,
keys `"0.1"`, `"0.3"`, `"0.5"`), `first_layer_contact`, `contact_width`,
`slenderness` (height / contact width), `com`, `com_over_base`, `tip_margin`,
`tip_angle_deg`, the thresholds used, `failures`, `warnings`.

**tradeoff**: top level `recommended` (option name or `null`), `reason`,
`print_metrics`, `table` (the same Markdown table as the text output). Per
option: `name`, `original`, `geometry_change`, `extra_hardware`, `gates`
(gate name to PASS / FAIL / UNVERIFIED), `metrics`, `notes` (checks that were run).

## Examples

```console
$ fdmguard holes --pin 1.75 --fit slip --json
{
  "schema_version": 1,
  "tool": "fdmguard",
  "version": "0.4.0",
  "check": "holes",
  "status": "PASS",
  "pass": true,
  "exit_code": 0,
  "pin": 1.75,
  "recommended": {
    "slip": 2.1
  },
  "results": []
}

$ fdmguard stability nope.stl --json
{
  "schema_version": 1,
  "tool": "fdmguard",
  "version": "0.4.0",
  "check": "stability",
  "status": "ERROR",
  "pass": false,
  "exit_code": 2,
  "error": "nope.stl: file not found",
  "results": []
}
```

Reading it from Python:

```python
import json, subprocess

p = subprocess.run(["fdmguard", "stability", "a.stl", "b.stl", "--json"], capture_output=True, text=True)
doc = json.loads(p.stdout)
assert doc["exit_code"] == p.returncode
for r in doc["results"]:
    print(r["mesh"], r["status"])
```

Command-line usage errors found by the argument parser (an unknown option,
for example) exit with code 2 and print only a usage message, not JSON.
