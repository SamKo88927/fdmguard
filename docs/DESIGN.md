# fdmguard design document

| Field | Value |
|---|---|
| Status | Draft (describes v0.4.1, alpha) |
| Author | Sam Ko |
| Created | 2026-11-29 |
| Last updated | 2026-11-29 (0.4.1) |
| Discussion | GitHub issues (after the repository is public) |

## 1. Summary

fdmguard is a Python CLI, a library and a coding-agent skill. It checks
whether a part that will be printed on an FDM printer will still *work* after
someone changes it to print better. It runs six checks on closed triangle
meshes: an insertion-path sweep, thin-neck detection, thin-strip detection,
hole-fit sizing, a bed-contact stability screen, and a trade-off table. The
trade-off table gates options on function before it ranks them on print
metrics.

The governing rule:

> A part that prints beautifully but cannot be assembled (or falls over
> mid-print) is a failed part. Function first, print quality second.

## 2. Motivation

AI coding agents are now asked to prepare CAD parts for printing. When they
are told to "make it print better", they optimise metrics they can measure,
such as support volume, flat faces and print time. They do not check
assembly, because nothing tells them to and no light-weight tool does it.

The project comes from five real failures. They happened while an
open-source hobby robot was adapted for PLA printing. Every failure passed the
checks in use at the time:

| # | Failure | Why existing checks missed it |
|---|---|---|
| F1 | Filament-pin holes drawn at 1.85-1.9 mm for 1.75 mm filament; pins did not fit. | Nominal CAD dimensions looked correct; FDM holes print 0.1-0.3 mm small. |
| F2 | A split left a 0.5 x 0.9 mm strip joining two regions; it snapped in handling. | No check looked for thin joins created by splitting. |
| F3 | A 1.76 mm plate was 51% strips of 1.6-1.8 mm width and 13% below 1.6 mm. | A wall-thickness check measures through the plate, not across each layer. |
| F4 | A one-piece part was split and given a keel to print flat. Its pocket was clear at the seated pose but a 20-24 mm long, 0.4-0.7 mm rim blocked the insertion path. | Only the seated pose was checked. |
| F5 | A 54 mm tall part was oriented "diagonally" for the least support (2.8%). Bed contact was 0.5 mm². | Orientation was chosen by support percentage only. |

F4 is the central case. Every local metric improved, and the part became
impossible to assemble.

## 3. Goals

- G1. Detect assembly-path interference that a seated-pose check misses (F4).
- G2. Detect thin joins and thin per-layer strips created by edits (F2, F3).
- G3. Give printed hole sizes for common fits, and flag holes that are too small (F1).
- G4. Screen print orientations for toppling and poor bed contact (F5).
- G5. Make the trade-off explicit. Every comparison includes the unchanged
  original. Function gates come before print metrics. A human makes the final
  choice.
- G6. Be usable by an agent without supervision: deterministic output, exit
  codes that cannot be misread, and no interactive steps.

## 4. Non-goals

- N1. Not a slicer. fdmguard does not compute toolpaths, real support volume or print time.
- N2. Not a print simulation. Warping, thermal shrinkage, bed adhesion and
  nozzle forces are not modelled.
- N3. Not a path planner. It checks a path given by the user (straight moves and rotations). It does not search for one.
- N4. No automatic repair. fdmguard reports problems and does not change
  geometry. The one exception is the `swept_volume` helper, which a caller can
  use to cut a pocket explicitly.
- N5. No structural analysis. Snap fits are judged by overlap size, not by stress or deflection.
- N6. No calibrated tolerances. The defaults are starting points for PLA and
  are not measured values for any printer.
- N7. No B-rep / STEP input in v0.x. Only meshes are accepted.

## 5. Users and use cases

| User | Use case |
|---|---|
| Coding agent (Claude Code or similar) | Before it proposes a reorientation, split or pocket, it runs the checks listed in the skill and pastes the trade-off table. |
| Hobbyist adapting someone else's model | Checks that a remix still assembles with the original mating parts. |
| Designer of multi-part prints | Uses `insertion` in a script or CI job to catch regressions when it changes a pocket. |

User story (F4): *As a person who asked an agent to make a part print
without supports, I want the agent to show me that the split version can be
assembled, and how it compares with the original. Then I do not find out after
four hours of printing.*

## 6. User-facing design

The CLI has one subcommand per check. Every subcommand uses the same exit-code
contract:

| Exit code | Meaning |
|---|---|
| 0 | PASS |
| 1 | FAIL, or nothing was checked |
| 2 | Bad input (missing file, open or empty mesh) |

Every subcommand also accepts `--json`. It prints exactly one JSON document
per call, with a versioned envelope (`schema_version`, `check`, `status`,
`pass`, `exit_code`, `results`) whose decision always matches the exit code.
The format is specified in [JSON.md](JSON.md). `fdmguard skill` prints or
installs the bundled agent skill. `fdmguard serve` runs an MCP server (stdio)
whose read-only tools return the same documents, so the CLI and the server
share one contract; a FAIL is a normal tool result, not a tool error.

"Nothing checked" and bad input are never reported as a pass. This rule is
the most important property for agent use. An agent that only reads exit
codes must not be able to turn "no evidence" into "verified".

Typical agent flow:

```sh
fdmguard insertion moving_seated.stl fixed.stl --direction=-z --travel 20
fdmguard necks part.stl
fdmguard strips part.stl --up z
fdmguard holes --pin 1.75 --fit slip part.stl
fdmguard stability part_oriented.stl
fdmguard tradeoff options.yaml      # paste the table, ask the human
```

The README gives the full options and real outputs on synthetic examples.

## 7. Technical design

### 7.1 insertion

- Input: the moving mesh in its seated pose, one or more fixed meshes, a
  direction, a travel length and a step, or a path of legs (straight moves
  and rotations about fixed axes) in assembly order.
- The moving part is translated from `seated - direction * travel` to the
  seated pose. The exact seated pose is always the last step. With a path,
  the pose at the start of each leg is found by undoing the later legs from
  the seated pose; each leg boundary is tested once. Rotation steps are sized
  from the largest vertex distance to the axis so that the chord is at most
  `step`. A check is capped at 5000 steps.
- FDM over-size: by default (`inplane`) the moving part is the union of copies
  translated by `grow` in 8 directions perpendicular to travel. This does not
  grow the stop face, so a seated part that rests on a floor does not report
  contact. `full` is a true Minkowski sum with an octahedron (experimental).
- Overlap volume is computed for each fixed part with exact booleans
  (manifold3d). It is split into the volume outside and inside the declared
  allowed (snap) regions.
- PASS requires all three conditions:
  1. The start pose is outside every fixed part's bounding box (for a path:
     only when the first leg is a straight move).
  2. At every step, the overlap outside the allowed regions is 0, with a noise floor of 1e-3 mm³.
  3. Each connected piece of overlap inside the allowed regions is no longer than `--max-snap-length`.
- The seated-only result is always printed beside the path result, so the
  F4 pattern ("seated PASS, path FAIL") is visible in the output.

### 7.2 necks

Each body is eroded by radius `r` on a voxel grid (pitch 0.05 mm). The tool
then counts the connected chunks above 0.5 mm³. A body that splits into more
than one chunk has a join thinner than about `2r` (NECK). A body that vanishes
completely is reported as THIN, not as a pass.

### 7.3 strips

For each mid-layer section P, the tool computes the opening `(P ⊖ w/2) ⊕ w/2`
with mitre joins (shapely). Material outside the opening is narrower than `w`.
The marginal band `w .. w + band` is reported separately, because F3 passed
at 1.6 mm while most of the plate was marginal.

### 7.4 holes

The tool uses a fit table (press, slip, peg, screw-clearance, screw-tap) with
diametral offsets. Mesh mode finds round holes whose axis is along `--up`,
from layer sections with circularity ≥ 0.9. It compares each hole with the
recommended size.

### 7.5 stability

The mesh must be in print orientation. The tool drops it to z = 0 and reports:

- first-layer contact area at z = 0.1, 0.3 and 0.5 mm;
- the contact width, which is the short side of the minimum rotated rectangle
  around the first-layer contact;
- the height divided by the contact width;
- whether the centre of mass is over the contact footprint, assuming uniform density.

It fails below 20 mm² of contact, above a height / contact width ratio of 10,
or when the centre of mass is outside the footprint. It warns above a ratio
of 5.

### 7.6 tradeoff

The input is a YAML or JSON list of options. Each gate (insertion, necks,
strips, stability) is `pass`, `fail`, `unknown`, or a check spec that
fdmguard runs. Ranking rules:

1. A gate that is missing or `unknown` is UNVERIFIED, never a pass.
2. Only options that pass every gate are ranked on print metrics.
3. By default, the suggestion is the passing option with the least change.
   Another option replaces it only if it Pareto-dominates the default. It must
   be no worse on geometry change and extra hardware, no worse on every print
   metric, and strictly better on at least one.
4. The file must contain an option with `original: true`.
5. The full table is always printed. The output asks a human to decide.

## 8. Key decisions

Each decision uses the format of an architecture decision record (ADR):
context, decision, consequence.

**D1. Use a discrete sweep with exact booleans, not continuous collision detection.**
Context: continuous collision detection (for example FCL) answers only "do the
parts touch, and when". F4 needs to know *how much* overlap there is and
*where*, so that a real undercut can be told apart from a declared snap.
Decision: translate the part in fixed steps and compute exact boolean overlap
volumes at each step. Consequence: the check is slower (O(steps) booleans),
but each step gives a volume and a location. A feature shorter than one step
can be missed. The default step of 0.25 mm is a trade-off between speed and
this risk.

**D2. Grow the part in-plane by default.**
Context: a full Minkowski grow also grows the stop face, so every correctly
seated part reports contact with its floor. Decision: grow only perpendicular
to travel by default. Keep `full` as an opt-in. Consequence: the check misses
over-size along the travel axis. This axis seldom causes jams on a straight
path.

**D3. Limit snap regions by length, not only by box.**
Context: an agent can make any overlap pass by drawing a large "allowed" box
around it. Decision: measure each connected piece of allowed overlap
perpendicular to travel, and fail above 12 mm. Consequence: a long rigid rim
fails even inside an allowed box, or inside several small boxes placed side by
side.

**D4. Treat unknown as unverified and gate before ranking.**
Context: agents tend to report "no failures found" when nothing was checked.
Decision: an `unknown` or missing gate never counts as a pass. Exit code 1
covers "nothing checked". Consequence: the output is more often UNVERIFIED.
This is intended.

**D5. Suggest the least-change option by default.**
Context: the original author's geometry carries design intent that metrics do
not capture. Decision: suggest the least-change passing option, unless another
option Pareto-dominates it. Consequence: fdmguard is conservative. It can
recommend the original when a split option has fewer supports.

**D7. On a rotation leg, grow radially and along the axis, not tangentially.**
Context: D2 does not grow the stop face along a straight path. For a rotation
the motion at each point is tangential, so the matching rule is to grow
perpendicular to the tangent: radially (towards and away from the axis) and
along the axis. Moving only mesh vertices radially under-grows the middle of
a wide flat face (to about 0.77 x grow in the flat-face test). Decision: refine
edges to 1 mm, offset every vertex by `grow` along its own radial direction
(inwards and outwards), add copies shifted by `grow` along the axis, and take
the union. The grown part must be valid and contain the original, or the
check returns an error. Consequence: a face the part rotates against (a
tangential stop) is not grown, as in D2. Tests at the clearance boundary
(0.08 mm fails and 0.12 mm passes with a 0.1 mm grow) cover a round pin in a
bore, a square pin and a wide flat face. `--grow-mode full` still uses a
Minkowski sum for every leg.

**D6. Synthetic examples first; real models only with a redistributable licence.**
Context: the failures happened on third-party geometry whose licence does not
allow redistribution. Decision: every failure case, test and figure is
generated in code (`synthetic.py`). Real models are added only when their
licence allows redistribution and modification, with the licence file, the
source commit and a script that reproduces the meshes. The first is the BOSL2
hinge (BSD-2-Clause) in `examples/real/bosl2_hinge`. Consequence: no licensing
problems, every case can be reproduced, and at least one result is on a model
people actually print.

## 9. Alternatives considered

| Alternative | Why not chosen |
|---|---|
| Interference detection in a CAD tool (SolidWorks, Inventor, Onshape) | Interactive and commercial; an agent cannot run it in a script or cite its result. |
| FreeCAD Animate collision detector | A GUI check run on demand at the current pose; its docs do not describe checking along a path. Not a CLI gate. |
| cadclaw (agent CAD validation gates) | Checks interference of the placed solids; its docs say its kinematics is static and do not describe a path check. Complementary, not a replacement (compared from its README only). |
| python-fcl continuous collision | Gives a boolean or a time of contact, not an overlap volume per step or allowed regions (see D1). It is a possible faster pre-filter later. |
| Choose the orientation from slicer support estimates | This is the F5 failure mode. Support percentage alone is a print metric, not a function gate. |
| Wall-thickness ray casting for thin features | Misses F3 (strips across a layer) and does not detect topology changes (F2). |
| Fully automatic fix (re-cut pockets, re-orient) | Violates G5. Silent changes are the problem that fdmguard exists to prevent. |

See [PRIOR_ART.md](PRIOR_ART.md) for the survey.

## 10. Drawbacks and risks

| Risk | Mitigation |
|---|---|
| Users treat the default tolerances as calibrated. | The README and the skill call them starting points. PRIOR_ART.md lists open calibration prints. |
| A step size larger than a short feature misses it. | The default is 0.25 mm. The step is configurable. The exact seated pose is always checked. |
| Agents declare large allowed regions to make a check pass. | Length limit per connected overlap (D3), and a depth warning. |
| Booleans fail on non-manifold meshes. | Bad input exits with code 2 and is never reported as a pass. |
| Rotation grow could under-grow and give a false PASS. | D7: radial offset after refining edges to 1 mm, guarded (the grown part must contain the original); tests at the clearance boundary for a round pin, a square pin and a wide flat face. Screw motions are not supported. |
| Stability is geometry-only and can pass a part that detaches. | Documented as a screen. It warns at a lower ratio. Brims and adhesion are out of scope (N2). |

## 11. Test plan

- Unit and CLI tests (74 test functions, 84 test cases, including the MCP server through an in-process client) cover each check, with
  a failing and a passing synthetic case for F1-F5. They also cover the
  exit-code contract (PASS, FAIL, bad input, nothing checked) and the
  trade-off ranking rules.
- `examples/run_examples.sh` builds every synthetic mesh, runs every check
  and asserts the exit codes.
- CI: lint (ruff) and tests on Ubuntu with Python 3.10-3.13, plus macOS with
  Python 3.12.

## 12. Release criteria

| Stage | Criteria |
|---|---|
| 0.1 alpha | Six checks; synthetic reproductions of F1-F5; exit-code contract; skill; CI green on every supported Python version. |
| 0.2 alpha | One versioned JSON document per call on every subcommand (docs/JSON.md); bundled skill with `fdmguard skill --install`; automated PyPI releases. |
| 0.3 alpha | MCP server (`fdmguard serve`) listed in the MCP Registry; strict JSON. |
| 0.4 alpha | Rotation and multi-leg insertion paths (`--path`), with bayonet and hinge cases. |
| 0.4.1 alpha (current) | Real-model example (BOSL2 hinge); calibration print for issue #3; `holes --min-depth`. |
| 0.x beta | ~~at least one public, licensed real-world example~~ (done in 0.4.1: BOSL2 hinge); hole and clearance defaults compared with calibration prints on at least two printers; at least one outside user report. |
| 1.0 stable | Stable CLI flags and JSON schema with a deprecation policy; documented performance limits (mesh size and number of steps). |

## 13. Compatibility

In 0.x, flags and output formats can change between minor versions. [CHANGELOG.md](../CHANGELOG.md)
records them. From 1.0, the exit-code contract, the CLI
flags and the JSON schema follow semantic versioning.

## 14. Unresolved questions

- Q1. Should the stability thresholds scale with the material (PETG, ABS) or
  with the bed surface, or stay as fixed geometric defaults?
- Q2. Is a configuration file (for example `fdmguard.toml`) needed for
  per-printer tolerances, or are CLI flags enough?
- Q3. For tests in the trade-off table, should fdmguard read slicer reports
  (support volume, time) directly, or keep them as user input?
- Q4. Is a B-rep input path (STEP through OCP) worth the dependency weight?

## 15. Future work

- A continuous-collision pre-filter, so that only the steps near contact need exact booleans.
- Snap-fit deflection estimates from cantilever beam formulas.
