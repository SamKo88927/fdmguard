"""MCP server: the fdmguard checks as read-only tools.

Every tool returns the same JSON document as ``fdmguard <check> ... --json`` (docs/JSON.md). FAIL, UNVERIFIED and
NOTHING_CHECKED are normal results, not tool errors; bad input returns an ERROR document. No tool changes geometry.
"""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__
from .cli import run_json

INSTRUCTIONS = """\
fdmguard checks 3D-printed (FDM) parts for function before print quality. A part that prints beautifully but cannot
be assembled, or falls over mid-print, is a failed part.

Use these tools BEFORE you choose a print orientation, split or reorient a part, add keels/pins/screws, carve a
pocket for a mating part, or tell a person that a part fits or is ready to print. Run the checks on every option you
compare, including the unchanged original geometry, then call tradeoff and show the person the table; let them
decide. Never change the author's geometry silently.

Meshes are closed STL/OBJ/3MF/PLY files; pass absolute paths. Lengths are mm. Every result has status and pass;
only status PASS is a pass. NOTHING_CHECKED and UNVERIFIED are never passes. Tolerances are starting points for PLA,
not calibrated values. Call guide for the full check order, defaults and anti-patterns.
"""

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

Path_ = Annotated[str, Field(description="Absolute path to a closed mesh file (STL, OBJ, 3MF or PLY).")]
Paths = Annotated[list[str], Field(min_length=1, max_length=50, description="Absolute paths to closed mesh files.")]
Axis = Annotated[str, Field(description="Build direction in the mesh's axes: x, y, z, -x, -y or -z.")]
Mm = Annotated[float, Field(allow_inf_nan=False, gt=0, le=1000)]

mcp = FastMCP("fdmguard", instructions=INSTRUCTIONS)
mcp._mcp_server.version = __version__  # report the package version, not the mcp library's


def _f(v: float) -> str:
    return repr(float(v))


@mcp.tool(annotations=READ_ONLY)
def check_insertion(
    moving: Path_,
    fixed: Paths,
    direction: Annotated[
        str | None,
        Field(
            description="Straight path: motion direction during assembly (x, -x, y, -y, z, -z or 'dx,dy,dz'). Default -z."
        ),
    ] = None,
    travel: Annotated[
        Mm | None, Field(description="Straight path: length before the seated pose; must start outside. Default 20.")
    ] = None,
    path: Annotated[
        list[dict] | None,
        Field(
            max_length=20,
            description="Multi-leg path instead of direction/travel, in assembly order, ending at the seated pose. "
            "Legs: {'translate': {'direction': '-z', 'distance': 25}} or "
            "{'rotate': {'axis': 'z', 'point': [0, 0, 0], 'angle': 90}} (degrees, right-handed).",
        ),
    ] = None,
    step: Annotated[Mm, Field(description="Step along the path.")] = 0.25,
    grow: Annotated[float, Field(allow_inf_nan=False, ge=0, le=2, description="FDM over-size (mm).")] = 0.1,
    grow_mode: Literal["inplane", "full"] = "inplane",
    allow: Annotated[
        list[str],
        Field(max_length=20, description="Intentional snap regions, each 'name:x0,y0,z0,x1,y1,z1' in fixed-part mm."),
    ] = [],  # noqa: B006 - pydantic copies defaults
    max_snap_length: Annotated[Mm, Field(description="Longest overlap allowed inside a snap region.")] = 12.0,
) -> dict:
    """Sweep the moving part (given in its SEATED pose) along its insertion path into the fixed part(s).

    The path is straight (direction, travel) or a list of translate / rotate legs (bayonets, hinges, slide-then-drop).

    Reports the overlap at every step and the seated-pose-only result next to the path result. seated_only_pass
    true with pass false means the part is clear when seated but cannot travel there.
    """
    argv = ["insertion", moving, *fixed, "--step", _f(step)]
    if direction is not None:
        argv.append(f"--direction={direction}")
    if travel is not None:
        argv += ["--travel", _f(travel)]
    if path is not None:
        import json

        argv += ["--path", json.dumps(path)]
    argv += ["--grow", _f(grow), "--grow-mode", grow_mode, "--max-snap-length", _f(max_snap_length)]
    for box in allow:
        argv += ["--allow", box]
    return run_json(argv)


@mcp.tool(annotations=READ_ONLY)
def check_necks(
    meshes: Paths,
    radius: Annotated[Mm, Field(le=10, description="Erosion radius; catches joins thinner than about 2r.")] = 0.7,
    pitch: Annotated[Mm, Field(le=1, description="Voxel size.")] = 0.05,
) -> dict:
    """Find thin necks: erode each body by radius; a body that splits (NECK) or vanishes (THIN) fails."""
    return run_json(["necks", *meshes, "--radius", _f(radius), "--pitch", _f(pitch)])


@mcp.tool(annotations=READ_ONLY)
def check_strips(
    meshes: Paths,
    width: Annotated[Mm, Field(le=50, description="Minimum strip width per printed layer.")] = 1.6,
    layer: Annotated[Mm, Field(le=2, description="Layer height.")] = 0.2,
    up: Axis = "z",
    band: Annotated[float, Field(allow_inf_nan=False, ge=0, le=5, description="Marginal band above width.")] = 0.2,
) -> dict:
    """Find strips narrower than width on each printed layer (mesh in print orientation), plus the marginal band."""
    return run_json(["strips", *meshes, "--width", _f(width), "--layer", _f(layer), "--up", up, "--band", _f(band)])


@mcp.tool(annotations=READ_ONLY)
def check_holes(
    pin: Annotated[Mm, Field(le=100, description="Nominal pin or screw diameter, e.g. 1.75 filament or 3 for M3.")],
    fit: Literal["press", "slip", "peg", "screw-clearance", "screw-tap"] | None = None,
    meshes: Annotated[list[str], Field(max_length=50, description="Optional meshes to check round holes in.")] = [],  # noqa: B006
    up: Axis = "z",
    min_depth: Annotated[
        float, Field(allow_inf_nan=False, ge=0, le=100, description="Ignore round holes shallower than this (mm).")
    ] = 1.0,
) -> dict:
    """Recommend the printed hole size for a fit; with meshes, also flag round holes (axis along up) that are too small."""
    argv = ["holes", "--pin", _f(pin), "--up", up, "--min-depth", _f(min_depth)]
    if fit:
        argv += ["--fit", fit]
    return run_json([*argv, *meshes])


@mcp.tool(annotations=READ_ONLY)
def check_stability(
    meshes: Annotated[list[str], Field(min_length=1, max_length=50, description="Meshes in PRINT orientation.")],
    up: Axis = "z",
    min_contact: Annotated[Mm, Field(description="Minimum first-layer bed contact (mm^2).")] = 20.0,
    max_slenderness: Annotated[Mm, Field(description="Fail above height / contact width.")] = 10.0,
    warn_slenderness: Annotated[Mm, Field(description="Warn above height / contact width.")] = 5.0,
) -> dict:
    """Screen a print orientation for toppling: bed contact, height / contact width, centre of mass over the base."""
    argv = ["stability", *meshes, "--up", up, "--min-contact", _f(min_contact)]
    argv += ["--max-slenderness", _f(max_slenderness), "--warn-slenderness", _f(warn_slenderness)]
    return run_json(argv)


@mcp.tool(annotations=READ_ONLY)
def tradeoff(
    options: Annotated[str, Field(description="Absolute path to a YAML or JSON options file (see the guide).")],
) -> dict:
    """Compare print options: function gates first, then print metrics. Show the returned table to a person.

    The file must include the unchanged original (original: true). A gate that is missing or unknown is UNVERIFIED.
    """
    return run_json(["tradeoff", options])


@mcp.tool(annotations=READ_ONLY)
def guide() -> str:
    """The full fdmguard agent guide: when to check, check order, tolerance defaults, anti-patterns and limits."""
    from importlib.resources import files

    return files("fdmguard").joinpath("skill/SKILL.md").read_text(encoding="utf-8")


def serve() -> None:
    """Run the server on stdio."""
    mcp.run("stdio")
