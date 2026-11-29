# Prior art

Searched on 2026-11-29 with web searches and name checks on PyPI and GitHub,
then re-checked the same day by opening every linked page. This is a focused
survey, not a full literature review. The "page opened" column says whether
we read the page itself (yes) or only a search-engine summary (no).

## Summary

The individual techniques here are not new. Interference checks along motion,
swept volumes, wall-thickness and thin-feature checks, and FDM tolerance tables
all exist. We did not find an open tool that combines these specific pieces:

- a straight-line insertion sweep on meshes with FDM over-size, an allow-list
  of snap regions that rejects long rigid overlaps, and a seated-only result
  printed beside the path result;
- per-layer 2D opening for thin strips, with a marginal band;
- a trade-off table that gates options on function before ranking them on print
  metrics, and always includes the unchanged original;
- packaging as a skill for coding agents.

The closest tool in purpose is cadclaw (validation gates for agent-driven
CAD). Its README describes interference checks on the placed assembly and a
static kinematics module; it does not describe an insertion-path check. See below.

Treat this as "a small, focused combination", not as a new algorithm.

## Closest open tools

| Tool | What it does | Overlap with fdmguard | Page opened |
|---|---|---|---|
| [yapCAD collision module](https://yapcad.readthedocs.io/en/stable/api/yapcad.collision.html) (MIT) | Pairwise collision checks for yapCAD assemblies (BREP via pythonocc, trimesh mesh fallback, AABB). Has an `InterfaceRegistry` for expected overlaps such as gears and threads. | Expected-overlap registry is similar in spirit to our snap allow-list. Its docs do not describe swept or path checks. | yes |
| [python-fcl](https://github.com/BerkeleyAutomation/python-fcl) | Python bindings for FCL. Supports continuous collision ("do two models overlap during motion", with time of contact). | A boolean / time-of-contact answer for a motion. It does not give overlap volume per step, FDM grow, or allowed regions. Could be a faster backend later. | yes |
| [@casys/mcp-dfm](https://jsr.io/@casys/mcp-dfm) (MIT) | MCP server for STEP files: envelope, overhangs, sampled inward-normal minimum wall thickness. States that it does not apply FDM/SLA/SLS rules. | Agent-facing DFM checks. No assembly, insertion or hole-fit checks. | yes |
| [cadclaw](https://pypi.org/project/cadclaw/) (MIT, 0.10.0) | Validation gates for agent-driven CAD (STEP): inventory, interference ("Solid-solid overlaps. BRep boolean intersection, not just bbox."), adjacency, dimensional, orientation, floating parts, tolerance stacking, disassembly ("Sequenced part removal, radial exploded views, animation frame export.") and others. | **Closest in purpose**: gates that stop a coding agent from breaking a CAD model. Its interference gate checks the placed (assembled) solids. Its kinematics module is "Static analysis only; it does not sweep range of motion or check clearance through travel." Its disassembly gate orders parts and computes radial explosion vectors; its docs do not describe an interference check along a removal or insertion path. It also states that it does not prove the physical build matches the CAD. FDM grow, printed-layer checks (necks, strips), bed stability and a function-first trade-off table are not in its gate list. Complementary. Compared from its PyPI/GitHub README only; the code was not inspected. | yes |
| [FreeCAD Animate workbench collision detector](https://jirivalasek.github.io/Animate/Guide/collision_detector.html) | Third-party FreeCAD workbench that moves objects along trajectories for animations. Its collision detector "is able to find collisions between a set of objects" (bounding-box overlap, zero shape distance or intersection volume) and is run on demand from the tree view. | A pairwise check of every object pair at the current pose. Its guide and README do not say it runs at each animation step. GUI, not a CLI/agent check. | yes |
| [CadQuery assemblies](https://cadquery.readthedocs.io/en/latest/assy.html) | Assembly constraints (point, axis, plane) solved numerically; STEP export. | Modelling only. The page describes no interference or collision check. | yes |
| [tolerance-test-parametric](https://github.com/argoolsbee/tolerance-test-parametric) (GPL-3.0), [printer-agnostic clearance test gist](https://gist.github.com/glsorre/aecdf84179a1fd6706fed2924907d7bc) (licence not stated) | OpenSCAD test prints: pegs and holes printed parallel and perpendicular to the bed; a rotor-in-shell clearance set. Fit is judged by hand. | Calibration prints for the hole table. Complementary: use them to tune our defaults. | yes |
| [Small-hole calibration notes (2011)](https://softsolder.com/2011/11/25/thing-o-matic-small-hole-calibration/) | A printed small-hole calibration plate, measured with drill bits and calipers, to tune a hole-size adjustment. | An early public example of the "FDM holes print small" rule of thumb. | yes |

## Commercial CAD (for reference, not open)

Interference detection is standard in commercial CAD, and some tools document it during driven motion:
[SolidWorks motion-study interference detection](https://help.solidworks.com/2019/english/SolidWorks/motionstudies/t_detecting_interference_motion.htm),
[Autodesk Inventor collision detection](https://help.autodesk.com/cloudhelp/2014/ENU/Inventor/files/GUID-4499BD14-8D49-4389-A804-1F8668C2418B.htm),
[Onshape interference detection](https://cad.onshape.com/help/Content/View/interference_detection.htm).
Inventor's page describes collision detection while driving a constraint:
"If collision is detected, a message displays and the motion stops." Onshape's
page describes interference detection "in a Part Studio or Assembly" and says nothing about motion.
The SolidWorks page did not render without JavaScript, so its details are
unverified. These are interactive tools inside a CAD session. fdmguard is a
scriptable mesh check that an agent can run and cite, and it reports the
overlap volume at each step instead of stopping at the first contact.

## Slicers

Slicers have assembly views and object-collision checks, but the ones we found
are about print layout, not about whether printed parts can be assembled.
PrusaSlicer 2.9.1 detects whether the print head would hit an already printed
object in sequential printing. OrcaSlicer's assembly tools align objects on
the bed and show the hierarchy of a STEP assembly; no fit check is described:
[PrusaSlicer 2.9.1 release notes summary](https://newreleases.io/project/github/prusa3d/PrusaSlicer/release/version_2.9.1-alpha1),
[OrcaSlicer assembly tools](https://www.orcaslicer.com/wiki/print_prepare/prepare_assembly_tools).
No third-party slicer plugin for mating-part fit checks was found.

## Literature

Insertion-path planning and "step-and-check" vs "swept solid" methods are
classic assembly-planning topics, for example L. Joskowicz and R. H. Taylor,
["Interference-free insertion of a solid body into a cavity: an algorithm and a medical application"](https://cris.huji.ac.il/en/publications/interference-free-insertion-of-a-solid-body-into-a-cavity-an-algo/),
International Journal of Robotics Research 15(3), 1996. It computes an
insertion path of small interference-free steps, applied to custom hip
implants. fdmguard does not plan paths. It checks one given straight path.

## Name check (2026-11-29)

| Name | PyPI | GitHub repos with that name |
|---|---|---|
| fdmguard | free (404) | none found |
| assyguard | free | none found |
| insertguard | free | none found |
| fitguard | free | several small repos |
| printguard | taken | several |
| fitcheck | taken | several |
