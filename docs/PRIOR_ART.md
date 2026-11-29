# Prior art

Searched on 2026-11-29 with a few web searches and name checks on PyPI and
GitHub. This is a quick survey, not a full literature review. The "page opened"
column says whether we read the page itself (yes) or only a search-engine
summary of it (no). Rows marked "no" may be inaccurate.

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

Treat this as "a small, focused combination", not as a new algorithm.

## Closest open tools

| Tool | What it does | Overlap with fdmguard | Page opened |
|---|---|---|---|
| [yapCAD collision module](https://yapcad.readthedocs.io/en/stable/api/yapcad.collision.html) (MIT) | Pairwise collision checks for yapCAD assemblies (BREP via pythonocc, trimesh mesh fallback, AABB). Has an `InterfaceRegistry` for expected overlaps such as gears and threads. | Expected-overlap registry is similar in spirit to our snap allow-list. Its docs do not describe swept or path checks. | yes |
| [python-fcl](https://github.com/BerkeleyAutomation/python-fcl) | Python bindings for FCL. Supports continuous collision ("do two models overlap during motion", with time of contact). | A boolean / time-of-contact answer for a motion. It does not give overlap volume per step, FDM grow, or allowed regions. Could be a faster backend later. | yes |
| [@casys/mcp-dfm](https://jsr.io/@casys/mcp-dfm) (MIT) | MCP server for STEP files: envelope, overhangs, sampled inward-normal minimum wall thickness. States that it does not apply FDM/SLA/SLS rules. | Agent-facing DFM checks. No assembly, insertion or hole-fit checks. | yes |
| [FreeCAD Animate workbench collision detector](https://jirivalasek.github.io/Animate/Guide/collision_detector.html) | Third-party FreeCAD workbench; detects collisions between objects during an animation and can show intersection volumes. | Closest open GUI equivalent of a motion sweep. Needs a FreeCAD animation setup; not a CLI/agent check. | no |
| [CadQuery assemblies](https://cadquery.readthedocs.io/en/latest/assy.html) | Assembly constraints and placement. | Modelling only; no interference sweep found. | no |
| [tolerance-test-parametric](https://github.com/argoolsbee/tolerance-test-parametric), [printer-agnostic clearance test gist](https://gist.github.com/glsorre/aecdf84179a1fd6706fed2924907d7bc) | OpenSCAD peg/hole tolerance test prints. | Calibration prints for the hole table. Complementary: use them to tune our defaults. | no |
| [Small-hole calibration notes (2011)](https://softsolder.com/2011/11/25/thing-o-matic-small-hole-calibration/) | Polyholes and +0.2 mm hole compensation in OpenSCAD. | An early public example of the "FDM holes print small" rule of thumb. | no |

## Commercial CAD (for reference, not open)

Interference detection along motion is standard in commercial CAD:
[SolidWorks motion-study interference detection](https://help.solidworks.com/2019/english/SolidWorks/motionstudies/t_detecting_interference_motion.htm),
[Autodesk Inventor collision detection](https://help.autodesk.com/cloudhelp/2014/ENU/Inventor/files/GUID-4499BD14-8D49-4389-A804-1F8668C2418B.htm),
[Onshape interference detection](https://cad.onshape.com/help/Content/View/interference_detection.htm).
These are interactive tools inside a CAD session (documentation pages not
opened; descriptions from search summaries). fdmguard is a scriptable
mesh check that an agent can run and cite.

## Slicers

Slicers have assembly views and object-collision checks, but the ones we found
are about print layout (for example extruder clearance in sequential printing),
not about whether printed parts can be assembled:
[PrusaSlicer 2.9.1 release notes summary](https://newreleases.io/project/github/prusa3d/PrusaSlicer/release/version_2.9.1-alpha1),
[OrcaSlicer assembly tools](https://www.orcaslicer.com/wiki/print_prepare/prepare_assembly_tools).
No third-party slicer plugin for mating-part fit checks was found. (Pages not
opened; from search summaries.)

## Literature

Insertion-path planning and "step-and-check" vs "swept solid" methods are
classic assembly-planning topics, for example Joskowicz and Taylor,
[interference-free insertion of a solid body into a cavity](https://cris.huji.ac.il/en/publications/interference-free-insertion-of-a-solid-body-into-a-cavity-an-algo/).
fdmguard does not plan paths. It checks one given straight path.

## Not verified

- [cadclaw on PyPI](https://pypi.org/project/cadclaw/0.8.0/): a search summary
  described "validation gates" for agent-driven CadQuery edits. The page did
  not load when fetched, so we cannot say what it checks.

## Name check (2026-11-29)

| Name | PyPI | GitHub repos with that name |
|---|---|---|
| fdmguard | free (404) | none found |
| assyguard | free | none found |
| insertguard | free | none found |
| fitguard | free | several small repos |
| printguard | taken | several |
| fitcheck | taken | several |
