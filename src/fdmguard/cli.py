"""Command line: ``fdmguard <check> ...`` or ``python -m fdmguard <check> ...``.

Exit codes: 0 = PASS, 1 = FAIL (or nothing passes), 2 = bad input.
"""

from __future__ import annotations

import argparse
import json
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


def _vec(text: str) -> list[float]:
    named = {"x": [1, 0, 0], "-x": [-1, 0, 0], "y": [0, 1, 0], "-y": [0, -1, 0], "z": [0, 0, 1], "-z": [0, 0, -1]}
    t = text.strip().lower()
    if t in named:
        return [float(v) for v in named[t]]
    vals = [float(v) for v in t.split(",")]
    if len(vals) != 3:
        raise argparse.ArgumentTypeError("direction is x|-x|y|-y|z|-z or 'dx,dy,dz'")
    return vals


def cmd_insertion(a) -> int:
    from .geometry import load_mesh
    from .insertion import Box, check_insertion, format_table, to_dict

    moving = load_mesh(a.moving)
    fixed = {Path(p).stem: load_mesh(p) for p in a.fixed}
    allowed = [Box.parse(b) for b in a.allow]
    r = check_insertion(
        moving,
        fixed,
        a.direction,
        a.travel,
        a.step,
        a.grow,
        allowed,
        a.grow_mode,
        a.max_snap_length,
        not a.no_start_check,
    )
    if a.json:
        print(json.dumps(to_dict(r), indent=2))
    else:
        print(f"insertion: {Path(a.moving).name} -> {', '.join(Path(p).name for p in a.fixed)}")
        print(format_table(r, full=a.full))
    return EXIT_PASS if r.passed else EXIT_FAIL


def cmd_necks(a) -> int:
    from .geometry import load_mesh
    from .necks import check_necks, format_result

    worst = EXIT_PASS
    for p in a.meshes:
        r = check_necks(load_mesh(p), a.radius, a.pitch, a.min_chunk)
        if a.json:
            print(json.dumps({"mesh": Path(p).name, "status": r.status, **vars(r)}, indent=2, default=str))
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return worst


def cmd_strips(a) -> int:
    from .geometry import load_mesh
    from .strips import check_strips, format_result

    worst = EXIT_PASS
    for p in a.meshes:
        r = check_strips(load_mesh(p), a.width, a.layer, a.up, a.band, a.min_region)
        if a.json:
            d = {
                "mesh": Path(p).name,
                "pass": r.passed,
                "thin_fraction": r.thin_fraction,
                "marginal_fraction": r.marginal_fraction,
                "worst": [vars(w) for w in r.worst],
            }
            print(json.dumps(d, indent=2))
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return worst


def cmd_holes(a) -> int:
    from .holes import check_holes, format_holes, recommend, recommend_table

    if not a.meshes:
        if a.json:
            fits = [a.fit] if a.fit else ["press", "slip", "peg", "screw-clearance", "screw-tap"]
            print(json.dumps({"pin": a.pin, "recommended": {f: round(recommend(a.pin, f), 3) for f in fits}}, indent=2))
            return EXIT_PASS
        print(recommend_table(a.pin))
        if a.fit:
            print(f"\n{a.fit}: draw the hole at {recommend(a.pin, a.fit):.2f} mm")
        return EXIT_PASS
    from .geometry import load_mesh

    fit = a.fit or "slip"
    worst = EXIT_PASS
    for p in a.meshes:
        need, holes = check_holes(load_mesh(p), a.pin, fit, a.up, a.layer)
        status = "NOTHING_CHECKED" if not holes else ("FAIL" if any(not h.ok for h in holes) else "PASS")
        if a.json:
            d = {
                "mesh": Path(p).name,
                "status": status,
                "pass": status == "PASS",
                "fit": fit,
                "pin": a.pin,
                "need_diameter": need,
                "holes": [vars(h) for h in holes],
            }
            print(json.dumps(d, indent=2, default=_plain))
        else:
            print(format_holes(need, holes, a.pin, fit, Path(p).name))
            if status == "NOTHING_CHECKED":
                print("NOTHING CHECKED: no round holes found along --up. Check --up; this is not a pass.")
        if status != "PASS":
            worst = EXIT_FAIL
    return worst


def cmd_stability(a) -> int:
    from .geometry import load_mesh
    from .stability import check_stability, format_result

    worst = EXIT_PASS
    for p in a.meshes:
        r = check_stability(load_mesh(p), a.up, a.min_contact, a.max_slenderness, a.warn_slenderness)
        if a.json:
            d = {"mesh": Path(p).name, "pass": r.passed, **vars(r), "first_layer_contact": r.first_layer}
            d["contact"] = {f"{z:g}": v for z, v in r.contact.items()}
            print(json.dumps(d, indent=2, default=_plain))
        else:
            print(format_result(r, Path(p).name))
        if not r.passed:
            worst = EXIT_FAIL
    return worst


def cmd_tradeoff(a) -> int:
    from .tradeoff import decide, load_options

    opts, limits, metrics = load_options(a.options)
    d = decide(opts, limits, metrics)
    if a.json:
        out = {
            "pass": d.recommended is not None,
            "recommended": d.recommended.name if d.recommended else None,
            "reason": d.reason,
            "passing": [o.name for o in d.passing],
            "options": [
                {
                    "name": o.name,
                    "original": o.original,
                    "geometry_change": o.geometry_change,
                    "extra_hardware": o.extra_hardware,
                    "function_gates": o.gate_status(limits),
                    "gates": o.gates,
                    "metrics": o.metrics,
                    "notes": o.gate_notes,
                }
                for o in opts
            ],
            "table": d.table,
        }
        print(json.dumps(out, indent=2, default=_plain))
        return EXIT_PASS if d.recommended else EXIT_FAIL
    print(d.table)
    print()
    print("Recommendation: " + (d.recommended.name if d.recommended else "none"))
    print(d.reason)
    return EXIT_PASS if d.recommended else EXIT_FAIL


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
    s.add_argument(
        "--direction", "-d", type=_vec, default=[0.0, 0.0, -1.0], help="insertion motion direction (default -z)"
    )
    s.add_argument("--travel", "-t", type=float, default=20.0, help="path length in mm before seated (default 20)")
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
    return p


def main(argv: list[str] | None = None) -> int:
    from .geometry import MeshError
    from .tradeoff import TradeoffError

    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (MeshError, TradeoffError, ValueError, FileNotFoundError, KeyError) as e:
        print(f"fdmguard: error: {e}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
