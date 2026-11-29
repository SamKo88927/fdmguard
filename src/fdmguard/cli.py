"""Command line: ``fdmguard <check> ...`` or ``python -m fdmguard <check> ...``.

Exit codes: 0 = PASS, 1 = FAIL (or nothing passes), 2 = bad input.
"""

from __future__ import annotations

import argparse
import contextlib
import contextvars
import json
import math
import sys
from pathlib import Path

from . import __version__

EXIT_PASS, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


def _plain(o):
    """json.dumps default: numpy scalars and arrays to plain Python values."""
    if hasattr(o, "tolist"):
        return o.tolist()
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def _strict(o):
    """Recursively make a value strict-JSON safe: numpy to Python, NaN and +-Infinity to None."""
    if isinstance(o, dict):
        return {str(k): _strict(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_strict(v) for v in o]
    if hasattr(o, "tolist"):  # numpy arrays and scalars
        return _strict(o.tolist())
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if o is None or isinstance(o, (bool, int, float, str)):
        return o
    return str(o)


def _vec(text: str) -> list[float]:
    named = {"x": [1, 0, 0], "-x": [-1, 0, 0], "y": [0, 1, 0], "-y": [0, -1, 0], "z": [0, 0, 1], "-z": [0, 0, -1]}
    t = text.strip().lower()
    if t in named:
        return [float(v) for v in named[t]]
    vals = [float(v) for v in t.split(",")]
    if len(vals) != 3:
        raise argparse.ArgumentTypeError("direction is x|-x|y|-y|z|-z or 'dx,dy,dz'")
    return vals


SCHEMA_VERSION = 1

# When set (by run_json), documents are collected here instead of printed.
_SINK: contextvars.ContextVar[list | None] = contextvars.ContextVar("fdmguard_json_sink", default=None)


def make_doc(check: str, code: int, results: list[dict], **extra) -> dict:
    """The one JSON document for an invocation (see docs/JSON.md), already strict-JSON safe."""
    status = {EXIT_PASS: "PASS", EXIT_FAIL: "FAIL"}.get(code, "ERROR")
    doc = {
        "schema_version": SCHEMA_VERSION,
        "tool": "fdmguard",
        "version": __version__,
        "check": check,
        "status": status,
        "pass": code == EXIT_PASS,
        "exit_code": code,
        **extra,
        "results": results,
    }
    return _strict(doc)


def _emit(check: str, code: int, results: list[dict], **extra) -> int:
    """Print (or collect, see run_json) the JSON document and return the exit code."""
    doc = make_doc(check, code, results, **extra)
    sink = _SINK.get()
    if sink is not None:
        sink.append(doc)
    else:
        print(json.dumps(doc, indent=2, allow_nan=False))
    return code


def run_json(argv: list[str]) -> dict:
    """Run one check like ``fdmguard <argv> --json`` and return its document instead of printing it.

    Used by the MCP server, so the CLI and the server share one contract. Anything a library prints goes to
    stderr, never stdout. Bad input, including bad arguments, returns an ERROR document.
    """
    check = argv[0] if argv else "unknown"
    sink: list = []
    token = _SINK.set(sink)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            try:
                main([*argv, "--json"])
            except SystemExit as e:  # argparse rejected the arguments
                if not sink:
                    sink.append(make_doc(check, EXIT_USAGE, [], error=f"invalid arguments (exit {e.code}); see stderr"))
    finally:
        _SINK.reset(token)
    return sink[-1] if sink else make_doc(check, EXIT_USAGE, [], error="no result")


def cmd_insertion(a) -> int:
    from .geometry import load_mesh
    from .insertion import Box, check_insertion, format_table, to_dict

    moving = load_mesh(a.moving)
    fixed = {Path(p).stem: load_mesh(p) for p in a.fixed}
    allowed = [Box.parse(b) for b in a.allow]
    if a.path is not None and (a.direction is not None or a.travel is not None):
        raise ValueError("use either --path or --direction/--travel, not both")
    r = check_insertion(
        moving,
        fixed,
        a.direction if a.direction is not None else [0.0, 0.0, -1.0],
        a.travel if a.travel is not None else 20.0,
        a.step,
        a.grow,
        allowed,
        a.grow_mode,
        a.max_snap_length,
        not a.no_start_check,
        a.warn_snap_depth,
        path=a.path,
    )
    code = EXIT_PASS if r.passed else EXIT_FAIL
    if a.json:
        d = {"moving": Path(a.moving).name, "fixed": [Path(p).name for p in a.fixed]}
        d.update(to_dict(r))
        d["status"] = "PASS" if r.passed else "FAIL"
        return _emit("insertion", code, [d])
    print(f"insertion: {Path(a.moving).name} -> {', '.join(Path(p).name for p in a.fixed)}")
    print(format_table(r, full=a.full))
    return code


def cmd_necks(a) -> int:
    from .geometry import load_mesh
    from .necks import check_necks, format_result

    worst, results = EXIT_PASS, []
    for p in a.meshes:
        r = check_necks(load_mesh(p), a.radius, a.pitch, a.min_chunk)
        if a.json:
            results.append({"mesh": Path(p).name, "status": r.status, "pass": r.passed, **vars(r)})
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return _emit("necks", worst, results) if a.json else worst


def cmd_strips(a) -> int:
    from .geometry import load_mesh
    from .strips import check_strips, format_result

    worst, results = EXIT_PASS, []
    for p in a.meshes:
        r = check_strips(load_mesh(p), a.width, a.layer, a.up, a.band, a.min_region)
        if a.json:
            results.append(
                {
                    "mesh": Path(p).name,
                    "status": "PASS" if r.passed else "FAIL",
                    "pass": r.passed,
                    "width": r.width,
                    "band": r.band,
                    "layer": r.layer,
                    "up": r.up,
                    "thin_fraction": r.thin_fraction,
                    "marginal_fraction": r.marginal_fraction,
                    "worst": [vars(w) for w in r.worst],
                    "notes": r.notes,
                }
            )
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return _emit("strips", worst, results) if a.json else worst


def cmd_holes(a) -> int:
    from .holes import check_holes, format_holes, recommend, recommend_table

    fits = [a.fit] if a.fit else ["press", "slip", "peg", "screw-clearance", "screw-tap"]
    recommended = {f: round(recommend(a.pin, f), 3) for f in fits}
    if not a.meshes:
        if a.json:
            return _emit("holes", EXIT_PASS, [], pin=a.pin, recommended=recommended)
        print(recommend_table(a.pin))
        if a.fit:
            print(f"\n{a.fit}: draw the hole at {recommend(a.pin, a.fit):.2f} mm")
        return EXIT_PASS
    from .geometry import load_mesh

    fit = a.fit or "slip"
    worst, results = EXIT_PASS, []
    for p in a.meshes:
        need, holes = check_holes(load_mesh(p), a.pin, fit, a.up, a.layer, a.min_depth)
        status = "NOTHING_CHECKED" if not holes else ("FAIL" if any(not h.ok for h in holes) else "PASS")
        if a.json:
            results.append(
                {
                    "mesh": Path(p).name,
                    "status": status,
                    "pass": status == "PASS",
                    "fit": fit,
                    "need_diameter": need,
                    "holes": [vars(h) for h in holes],
                }
            )
        else:
            print(format_holes(need, holes, a.pin, fit, Path(p).name))
            if status == "NOTHING_CHECKED":
                print("NOTHING CHECKED: no round holes found along --up. Check --up; this is not a pass.")
        if status != "PASS":
            worst = EXIT_FAIL
    return _emit("holes", worst, results, pin=a.pin, recommended=recommended) if a.json else worst


def cmd_stability(a) -> int:
    from .geometry import load_mesh
    from .stability import check_stability, format_result

    worst, results = EXIT_PASS, []
    for p in a.meshes:
        r = check_stability(load_mesh(p), a.up, a.min_contact, a.max_slenderness, a.warn_slenderness)
        if a.json:
            d = {"mesh": Path(p).name, "status": "PASS" if r.passed else "FAIL", "pass": r.passed, **vars(r)}
            d["contact"] = {f"{z:g}": v for z, v in r.contact.items()}
            d["first_layer_contact"] = r.first_layer
            results.append(d)
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return _emit("stability", worst, results) if a.json else worst


def cmd_tradeoff(a) -> int:
    from .tradeoff import decide, load_options

    opts, limits, metrics = load_options(a.options)
    d = decide(opts, limits, metrics)
    code = EXIT_PASS if d.recommended else EXIT_FAIL
    if a.json:
        results = [
            {
                "name": o.name,
                "original": o.original,
                "status": o.gate_status(limits),
                "pass": o.gate_status(limits) == "PASS",
                "geometry_change": o.geometry_change,
                "extra_hardware": o.extra_hardware,
                "gates": o.gates,
                "metrics": o.metrics,
                "notes": o.gate_notes,
            }
            for o in opts
        ]
        return _emit(
            "tradeoff",
            code,
            results,
            recommended=d.recommended.name if d.recommended else None,
            reason=d.reason,
            print_metrics=metrics,
            table=d.table,
        )
    print(d.table)
    print()
    print("Recommendation: " + (d.recommended.name if d.recommended else "none"))
    print(d.reason)
    return code


def cmd_skill(a) -> int:
    """Print the bundled agent skill, or install it as <dir>/fdmguard/SKILL.md."""
    from importlib.resources import files

    text = files("fdmguard").joinpath("skill/SKILL.md").read_text(encoding="utf-8")
    if not a.install:
        print(text, end="")
        return EXIT_PASS
    target = Path(a.install).expanduser() / "fdmguard" / "SKILL.md"
    if target.exists() and target.read_text(encoding="utf-8") != text and not a.force:
        print(f"fdmguard: {target} exists and differs; use --force to overwrite", file=sys.stderr)
        return EXIT_USAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"installed {target}")
    return EXIT_PASS


def cmd_serve(a) -> int:
    from .server import serve

    serve()
    return EXIT_PASS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fdmguard",
        description="Function-first checks for 3D-printed parts. A part that prints well but cannot be assembled has failed.",
    )
    p.add_argument("--version", action="version", version=f"fdmguard {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("insertion", help="sweep a moving part along its insertion path into fixed part(s)")
    s.add_argument("moving", help="moving part mesh, in its SEATED pose")
    s.add_argument("fixed", nargs="+", help="fixed part mesh(es)")
    s.add_argument("--direction", "-d", type=_vec, default=None, help="insertion motion direction (default -z)")
    s.add_argument("--travel", "-t", type=float, default=None, help="path length in mm before seated (default 20)")
    s.add_argument(
        "--path",
        metavar="FILE_OR_JSON",
        help="multi-leg path (translate / rotate legs in assembly order, ending seated): a YAML/JSON file or inline "
        "JSON. Replaces --direction and --travel.",
    )
    s.add_argument("--step", type=float, default=0.25, help="step in mm (default 0.25)")
    s.add_argument("--grow", type=float, default=0.1, help="FDM over-size of the moving part in mm (default 0.1)")
    s.add_argument("--grow-mode", choices=["inplane", "full"], default="inplane")
    s.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="NAME:X0,Y0,Z0,X1,Y1,Z1",
        help="allowed snap region box (repeatable)",
    )
    s.add_argument("--max-snap-length", type=float, default=12.0, help="longest overlap allowed in a snap region (mm)")
    s.add_argument("--warn-snap-depth", type=float, default=1.0, help="warn when a snap overlap is deeper (mm)")
    s.add_argument(
        "--no-start-check", action="store_true", help="allow a start pose inside a fixed part's bounding box (warns)"
    )
    s.add_argument("--full", action="store_true", help="print every step")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_insertion)

    s = sub.add_parser("necks", help="erosion test for thin necks between regions")
    s.add_argument("meshes", nargs="+")
    s.add_argument("--radius", "-r", type=float, default=0.7, help="erosion radius in mm (default 0.7)")
    s.add_argument("--pitch", type=float, default=0.05, help="voxel size in mm (default 0.05)")
    s.add_argument("--min-chunk", type=float, default=0.5, help="ignore chunks below this volume in mm^3")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_necks)

    s = sub.add_parser("strips", help="per-layer opening test for strips narrower than a width")
    s.add_argument("meshes", nargs="+")
    s.add_argument("--width", "-w", type=float, default=1.6, help="minimum strip width in mm (default 1.6)")
    s.add_argument("--layer", type=float, default=0.2, help="layer height in mm (default 0.2)")
    s.add_argument("--up", default="z", help="build direction axis in the mesh: x, y, z, -x, -y, -z (default z)")
    s.add_argument("--band", type=float, default=0.2, help="marginal band above the width (default 0.2)")
    s.add_argument("--min-region", type=float, default=0.5, help="ignore thin regions below this area in mm^2")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_strips)

    s = sub.add_parser("holes", help="recommend printed hole size; optionally check holes in meshes")
    s.add_argument("meshes", nargs="*")
    s.add_argument("--pin", type=float, required=True, help="nominal pin or screw diameter in mm")
    s.add_argument("--fit", choices=["press", "slip", "peg", "screw-clearance", "screw-tap"])
    s.add_argument("--up", default="z", help="hole axis / build direction (default z)")
    s.add_argument("--layer", type=float, default=0.2)
    s.add_argument(
        "--min-depth", type=float, default=1.0, help="ignore round holes shallower than this, e.g. engraved text (mm)"
    )
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_holes)

    s = sub.add_parser("stability", help="bed contact and toppling screen for a mesh in print orientation")
    s.add_argument("meshes", nargs="+", help="mesh(es) in PRINT orientation")
    s.add_argument("--up", default="z", help="build direction axis in the mesh (default z)")
    s.add_argument("--min-contact", type=float, default=20.0, help="minimum first-layer contact in mm^2 (default 20)")
    s.add_argument("--max-slenderness", type=float, default=10.0, help="fail above height / contact width (default 10)")
    s.add_argument("--warn-slenderness", type=float, default=5.0, help="warn above height / contact width (default 5)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_stability)

    s = sub.add_parser("tradeoff", help="compare print options: function gates first, then print metrics")
    s.add_argument("options", help="YAML or JSON options file")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_tradeoff)

    s = sub.add_parser("skill", help="print the bundled agent skill (SKILL.md) or install it")
    s.add_argument(
        "--install",
        metavar="DIR",
        help="skills directory, e.g. ~/.claude/skills or .claude/skills; writes DIR/fdmguard/SKILL.md",
    )
    s.add_argument("--force", action="store_true", help="overwrite a different existing SKILL.md")
    s.set_defaults(func=cmd_skill)

    s = sub.add_parser("serve", help="run the MCP server (stdio) that exposes the checks as tools")
    s.set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    from .geometry import MeshError
    from .tradeoff import TradeoffError

    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (MeshError, TradeoffError, ValueError, FileNotFoundError, KeyError) as e:
        print(f"fdmguard: error: {e}", file=sys.stderr)
        if getattr(args, "json", False):
            return _emit(args.cmd, EXIT_USAGE, [], error=str(e))
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
