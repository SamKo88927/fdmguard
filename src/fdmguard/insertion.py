"""Insertion-path sweep check.

The moving part is given in its SEATED pose. It travels along ``direction``
(the direction of insertion motion) from ``seated - direction * travel`` to the
seated pose, in steps of ``step``. At every step the moving part, grown by
``grow`` to model FDM over-size, is intersected with each fixed part.

PASS means: every step has (near) zero overlap outside the allowed snap
regions, and the overlap inside each allowed region looks like a small,
flexible snap (short in the plane perpendicular to travel), not a long rigid rim.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d as m3d
import numpy as np

from .geometry import check_solid

EPS_VOLUME = 1e-3  # mm^3; below this an overlap is treated as numerical noise


@dataclass
class Box:
    """Axis-aligned allowed snap region in the fixed parts' frame."""

    lo: tuple[float, float, float]
    hi: tuple[float, float, float]
    name: str = "snap"

    @classmethod
    def parse(cls, text: str) -> Box:
        """Parse ``name:x0,y0,z0,x1,y1,z1`` or ``x0,y0,z0,x1,y1,z1``."""
        name = "snap"
        if ":" in text:
            name, text = text.split(":", 1)
        vals = [float(v) for v in text.split(",")]
        if len(vals) != 6:
            raise ValueError(f"allowed box needs 6 numbers, got {text!r}")
        lo = tuple(min(a, b) for a, b in zip(vals[:3], vals[3:]))
        hi = tuple(max(a, b) for a, b in zip(vals[:3], vals[3:]))
        return cls(lo, hi, name)  # type: ignore[arg-type]

    def solid(self) -> m3d.Manifold:
        size = [h - lo for lo, h in zip(self.lo, self.hi)]
        return m3d.Manifold.cube(size).translate(list(self.lo))


@dataclass
class StepResult:
    index: int
    offset: float  # distance still to travel before seated (0 = seated)
    overlap: dict[str, float]  # total overlap per fixed part
    outside: dict[str, float]  # overlap outside allowed regions per fixed part
    inside: dict[str, float]  # overlap inside allowed regions per fixed part
    leg: int = 0  # path leg (0 for a straight path)
    unit: str = "mm"  # unit of offset: mm, or deg on a rotation leg

    @property
    def outside_total(self) -> float:
        return sum(self.outside.values())


@dataclass
class SnapReport:
    name: str
    max_volume: float = 0.0
    max_length: float = 0.0  # longest in-plane extent of the actual overlap
    max_depth: float = 0.0  # shortest in-plane extent (approx. snap deflection)
    too_long: bool = False


@dataclass
class InsertionResult:
    steps: list[StepResult]
    seated: StepResult
    snaps: list[SnapReport]
    fixed_names: list[str]
    direction: tuple[float, float, float]
    travel: float
    step: float
    grow: float
    start_clear: bool
    max_snap_length: float
    warnings: list[str] = field(default_factory=list)
    path: list[dict] | None = None  # legs, when checked along a multi-leg / rotation path

    @property
    def seated_pass(self) -> bool:
        return self.seated.outside_total <= EPS_VOLUME

    @property
    def path_pass(self) -> bool:
        return all(s.outside_total <= EPS_VOLUME for s in self.steps) and not any(s.too_long for s in self.snaps)

    @property
    def passed(self) -> bool:
        return self.path_pass and self.start_clear

    @property
    def first_fail(self) -> StepResult | None:
        for s in self.steps:
            if s.outside_total > EPS_VOLUME:
                return s
        return None


def _unit(v) -> np.ndarray:
    d = np.asarray(v, dtype=float)
    n = np.linalg.norm(d)
    if n == 0:
        raise ValueError("direction must be non-zero")
    return d / n


def _in_plane_basis(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(d, a)
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    return u, w


def grow_solid(solid: m3d.Manifold, grow: float, direction, mode: str = "inplane", n_dirs: int = 8) -> m3d.Manifold:
    """Approximate FDM over-size.

    ``inplane`` (default): union of the part translated by ``grow`` in ``n_dirs``
    directions perpendicular to travel. The seat stop face along the travel
    direction is not grown, otherwise every seated pose would fail.
    ``full``: true Minkowski sum with a small octahedron (grows in all
    directions, including the stop face; slower).
    """
    if grow <= 0:
        return solid
    d = _unit(direction)
    if mode == "full":
        r = grow
        pts = np.array([[r, 0, 0], [-r, 0, 0], [0, r, 0], [0, -r, 0], [0, 0, r], [0, 0, -r]], dtype=float)
        return solid.minkowski_sum(m3d.Manifold.hull_points(pts))
    if mode != "inplane":
        raise ValueError("grow mode must be 'inplane' or 'full'")
    u, w = _in_plane_basis(d)
    parts = [solid]
    for k in range(n_dirs):
        t = 2 * np.pi * k / n_dirs
        off = grow * (np.cos(t) * u + np.sin(t) * w)
        parts.append(solid.translate(off.tolist()))
    return m3d.Manifold.batch_boolean(parts, m3d.OpType.Add)


def _extent_in_plane(solid: m3d.Manifold, d: np.ndarray) -> tuple[float, float]:
    """(longest, shortest) extent of a solid's vertices in the plane perpendicular to d."""
    mesh = solid.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    if len(v) == 0:
        return 0.0, 0.0
    u, w = _in_plane_basis(d)
    a, b = v @ u, v @ w
    # Use axis-aligned axes when d is axis-aligned so lengths match the user's CAD axes.
    ax = int(np.argmax(np.abs(d)))
    if abs(abs(d[ax]) - 1.0) < 1e-9:
        others = [i for i in range(3) if i != ax]
        a, b = v[:, others[0]], v[:, others[1]]
    ea, eb = float(np.ptp(a)), float(np.ptp(b))
    return max(ea, eb), min(ea, eb)


def _aabb_disjoint(a: m3d.Manifold, b: m3d.Manifold, tol: float = 1e-6) -> bool:
    ba, bb = a.bounding_box(), b.bounding_box()
    return any(ba[i + 3] <= bb[i] + tol or bb[i + 3] <= ba[i] + tol for i in range(3))


def _owner_box(piece: m3d.Manifold, boxes: list[Box]) -> int:
    """Index of the allowed box that contains the centre of a piece's bounding box (nearest if none)."""
    b = piece.bounding_box()
    c = np.array([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2])
    best, best_d = 0, float("inf")
    for i, box in enumerate(boxes):
        lo, hi = np.array(box.lo), np.array(box.hi)
        dist = float(np.linalg.norm(np.maximum(0, np.maximum(lo - c, c - hi))))
        if dist < best_d:
            best, best_d = i, dist
    return best


def _step_offsets(travel: float, step: float) -> list[float]:
    if step <= 0:
        raise ValueError("step must be > 0")
    n = int(np.floor(travel / step + 1e-9))
    offs = [travel - k * step for k in range(n + 1)]
    if offs[-1] > 1e-9:
        offs.append(0.0)  # always test the exact seated pose
    offs[-1] = 0.0
    return offs


def _measure(moved: m3d.Manifold, fixed: dict[str, m3d.Manifold], allowed: m3d.Manifold | None, boxes, d, snaps):
    """Overlap of the moved part with each fixed part. ``d`` is the motion direction, or a function of a point."""
    overlap, outside, inside = {}, {}, {}
    for name, f in fixed.items():
        inter = moved ^ f
        vol = inter.volume() if not inter.is_empty() else 0.0
        ins = 0.0
        if allowed is not None and vol > EPS_VOLUME:
            in_allowed = inter ^ allowed
            ins = in_allowed.volume() if not in_allowed.is_empty() else 0.0
            # Judge each CONNECTED piece of in-allowed overlap, so tiling several small
            # boxes over one long rim cannot make it look like several short snaps.
            for piece in in_allowed.decompose():
                pv = piece.volume()
                if pv <= EPS_VOLUME:
                    continue
                if callable(d):
                    b = piece.bounding_box()
                    dd = d(np.array([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]))
                else:
                    dd = d
                length, depth = _extent_in_plane(piece, dd)
                rep = snaps[_owner_box(piece, boxes)]
                rep.max_volume = max(rep.max_volume, pv)
                rep.max_length = max(rep.max_length, length)
                rep.max_depth = max(rep.max_depth, depth)
        overlap[name] = vol
        inside[name] = ins
        outside[name] = max(0.0, vol - ins)
    return overlap, outside, inside


def check_insertion(
    moving: m3d.Manifold,
    fixed: dict[str, m3d.Manifold],
    direction=(0.0, 0.0, -1.0),
    travel: float = 20.0,
    step: float = 0.25,
    grow: float = 0.1,
    allowed: list[Box] | None = None,
    grow_mode: str = "inplane",
    max_snap_length: float = 12.0,
    require_clear_start: bool = True,
    warn_snap_depth: float = 1.0,
    path=None,
) -> InsertionResult:
    """Sweep ``moving`` (SEATED pose) into ``fixed``. With ``path`` (legs, see fdmguard.path), direction and travel
    are ignored and the part follows the legs in assembly order, ending at the seated pose."""
    check_solid(moving, "moving")
    for name, f in fixed.items():
        check_solid(f, name)
    if path is not None:
        return _check_path(
            moving, fixed, path, step, grow, allowed, grow_mode, max_snap_length, require_clear_start, warn_snap_depth
        )
    if travel <= 0:
        raise ValueError("travel must be > 0")
    d = _unit(direction)
    boxes = list(allowed or [])
    allowed_solid = m3d.Manifold.batch_boolean([b.solid() for b in boxes], m3d.OpType.Add) if boxes else None
    grown = grow_solid(moving, grow, d, grow_mode)

    warnings: list[str] = []
    # The start pose must be outside every fixed part's bounding box. Otherwise the
    # pocket mouth (where undercuts live) may never be tested.
    start = grown.translate((-d * travel).tolist())
    start_clear = all(_aabb_disjoint(start, f) for f in fixed.values())
    if not start_clear:
        msg = (
            f"start pose (travel {travel:g} mm) is still inside a fixed part's bounding box: increase --travel so "
            "the part starts fully outside, or the pocket mouth may never be tested"
        )
        if require_clear_start:
            warnings.append(msg)
        else:
            warnings.append(msg + " (ignored: require_clear_start=False)")
            start_clear = True

    snaps = [SnapReport(b.name) for b in boxes]
    steps: list[StepResult] = []
    for i, off in enumerate(_step_offsets(travel, step)):
        moved = grown.translate((-d * off).tolist())
        ov, out, ins = _measure(moved, fixed, allowed_solid, boxes, d, snaps)
        steps.append(StepResult(i, off, ov, out, ins))

    _judge_snaps(snaps, max_snap_length, warn_snap_depth, warnings)
    return InsertionResult(
        steps=steps,
        seated=steps[-1],
        snaps=snaps,
        fixed_names=list(fixed),
        direction=tuple(d.tolist()),
        travel=travel,
        step=step,
        grow=grow,
        start_clear=start_clear,
        max_snap_length=max_snap_length,
        warnings=warnings,
    )


def _judge_snaps(snaps: list[SnapReport], max_snap_length: float, warn_snap_depth: float, warnings: list[str]) -> None:
    for rep in snaps:
        rep.too_long = rep.max_length > max_snap_length
        if rep.too_long:
            warnings.append(
                f"allowed region '{rep.name}': overlap is {rep.max_length:.1f} mm long (> {max_snap_length:g} mm). "
                "A long rigid rim is an undercut, not a snap."
            )
        if rep.max_depth > warn_snap_depth:
            warnings.append(
                f"allowed region '{rep.name}': overlap is {rep.max_depth:.2f} mm deep (> {warn_snap_depth:g} mm). "
                "Check that the snap can really flex that far in PLA."
            )


def _grow_for_leg(solid: m3d.Manifold, grow: float, leg, grow_mode: str) -> m3d.Manifold:
    from .path import grow_rotating

    if grow <= 0:
        return solid
    if leg.kind == "translate" or grow_mode == "full":
        return grow_solid(solid, grow, leg.direction, grow_mode)
    return grow_rotating(solid, grow, leg)


def _check_path(moving, fixed, path, step, grow, allowed, grow_mode, max_snap_length, require_clear_start, warn_depth):
    from .path import MAX_STEPS, Leg, apply, leg_fractions, local_direction, parse_path, start_poses

    legs = path if isinstance(path, list) and path and all(isinstance(x, Leg) for x in path) else parse_path(path)
    if grow_mode not in ("inplane", "full"):
        raise ValueError("grow mode must be 'inplane' or 'full'")
    boxes = list(allowed or [])
    allowed_solid = m3d.Manifold.batch_boolean([b.solid() for b in boxes], m3d.OpType.Add) if boxes else None
    snaps = [SnapReport(b.name) for b in boxes]
    warnings: list[str] = []
    starts = start_poses(legs)

    # Grow each leg's part as posed at the start of that leg, relative to that leg's direction or axis.
    grown_at_start = []
    for leg, pose in zip(legs, starts):
        posed = apply(moving, pose)
        grown_at_start.append((posed, _grow_for_leg(posed, grow, leg, grow_mode)))

    # A path that starts with a straight move must start outside every fixed part's bounding box, as for a straight
    # path. A path that starts with a rotation (a hinge) starts next to the fixed part by nature; its start pose is
    # still checked for overlap as step 0.
    start_clear = legs[0].kind != "translate" or all(_aabb_disjoint(grown_at_start[0][1], f) for f in fixed.values())
    if not start_clear:
        msg = (
            "start pose of the path is still inside a fixed part's bounding box: lengthen the first leg so the part "
            "starts fully outside, or the pocket mouth may never be tested"
        )
        if require_clear_start:
            warnings.append(msg)
        else:
            warnings.append(msg + " (ignored: require_clear_start=False)")
            start_clear = True

    plan = []
    for k, (leg, (posed, _)) in enumerate(zip(legs, grown_at_start)):
        fr = leg_fractions(posed, leg, step)
        plan.append(fr if k == 0 else fr[1:])  # leg boundaries are tested once
    if sum(len(f) for f in plan) > MAX_STEPS:
        raise ValueError(f"path needs more than {MAX_STEPS} steps; use a larger --step")

    steps: list[StepResult] = []
    for k, (leg, (_, grown), fracs) in enumerate(zip(legs, grown_at_start, plan)):
        for s in fracs:
            m = leg.matrix(s)
            moved = grown.transform(m[:3, :4])

            def dfun(c, leg=leg, m=m):
                return local_direction(leg, c, m)

            ov, out, ins = _measure(moved, fixed, allowed_solid, boxes, dfun, snaps)
            remaining = leg.length * (1.0 - s)
            steps.append(StepResult(len(steps), remaining, ov, out, ins, leg=k, unit=leg.unit))
    steps[-1].offset = 0.0
    _judge_snaps(snaps, max_snap_length, warn_depth, warnings)
    first = legs[0]
    return InsertionResult(
        steps=steps,
        seated=steps[-1],
        snaps=snaps,
        fixed_names=list(fixed),
        direction=tuple(first.direction) if first.kind == "translate" else None,  # type: ignore[arg-type]
        travel=None,  # type: ignore[arg-type]
        step=step,
        grow=grow,
        start_clear=start_clear,
        max_snap_length=max_snap_length,
        warnings=warnings,
        path=[leg.to_dict() for leg in legs],
    )


def swept_volume(moving: m3d.Manifold, direction=None, travel: float | None = None, step: float = 0.25, path=None):
    """Union of the moving part at every step along the path (seated pose included).

    Exact for faces parallel to the travel direction; elsewhere it leaves
    scallops no larger than ``step``. Use it to cut a pocket that admits the
    part along its real path, not only at the seated pose. With ``path`` (legs),
    direction and travel are ignored.
    """
    if path is not None:
        from .path import apply, leg_fractions, parse_path, start_poses

        legs = parse_path(path)
        parts = []
        for k, (leg, pose) in enumerate(zip(legs, start_poses(legs))):
            posed = apply(moving, pose)
            for s in leg_fractions(posed, leg, step)[(1 if k else 0) :]:
                parts.append(apply(posed, leg.matrix(s)))
        return m3d.Manifold.batch_boolean(parts, m3d.OpType.Add)
    if direction is None or travel is None:
        raise ValueError("swept_volume needs direction and travel, or path")
    d = _unit(direction)
    parts = [moving.translate((-d * off).tolist()) for off in _step_offsets(travel, step)]
    return m3d.Manifold.batch_boolean(parts, m3d.OpType.Add)


def format_table(res: InsertionResult, full: bool = False) -> str:
    """Markdown table of the sweep plus the seated-only comparison."""
    names = res.fixed_names
    head = ["step", "leg", "to go"] if res.path else ["step", "to go (mm)"]
    for n in names:
        head += [f"{n} overlap", f"{n} outside allowed", f"{n} in allowed"]
    head.append("ok")
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]

    def row(s: StepResult) -> str:
        cells = (
            [str(s.index), str(s.leg), f"{s.offset:.2f} {s.unit}"] if res.path else [str(s.index), f"{s.offset:.2f}"]
        )
        for n in names:
            cells += [f"{s.overlap[n]:.3f}", f"{s.outside[n]:.3f}", f"{s.inside[n]:.3f}"]
        cells.append("yes" if s.outside_total <= EPS_VOLUME else "NO")
        return "| " + " | ".join(cells) + " |"

    shown = res.steps
    if not full:
        # first, last, every step with any overlap, collapsed when many in a row
        keep = [s for s in res.steps if s.index in (0, len(res.steps) - 1) or sum(s.overlap.values()) > EPS_VOLUME]
        if len(keep) > 14:
            keep = keep[:6] + [None] + keep[-6:]  # type: ignore[list-item]
        shown = keep
    for s in shown:
        lines.append("| ... |" + " |" * (len(head) - 1) if s is None else row(s))

    out = ["\n".join(lines), ""]
    seated = "PASS" if res.seated_pass else "FAIL"
    path = "PASS" if res.passed else "FAIL"
    worst = max(res.steps, key=lambda s: s.outside_total)
    out.append(f"seated-pose-only check : {seated}  (outside overlap {res.seated.outside_total:.3f} mm^3)")
    if res.path:
        legs = ", ".join(next(iter(leg)) for leg in res.path)
        n_legs = f"{len(res.path)} leg" + ("s" if len(res.path) != 1 else "")
        sweep = f"{len(res.steps)} steps along {n_legs} ({legs}), no point moves more than {res.step:g} mm"
        sweep += f" per step, grow {res.grow:g} mm"
    else:
        sweep = f"{len(res.steps)} steps of {res.step:g} mm, grow {res.grow:g} mm"
    if worst.outside_total <= EPS_VOLUME:
        detail = f"no overlap outside allowed regions at any step; {sweep}"
        if any(r.too_long for r in res.snaps):
            detail += f"; but an allowed region holds an overlap longer than {res.max_snap_length:g} mm"
        if not res.start_clear:
            detail += "; but the start pose is not outside the fixed parts"
    else:
        where = f"on leg {worst.leg} " if res.path else ""
        detail = (
            f"worst step {worst.index} {where}at {worst.offset:.2f} {worst.unit} to go, "
            f"outside overlap {worst.outside_total:.3f} mm^3; {sweep}"
        )
    out.append(f"insertion-path sweep   : {path}  ({detail})")
    if res.seated_pass and not res.passed:
        out.append("NOTE: seated pose is clear but the part cannot travel there. Seated-only clearance is not enough.")
    for rep in res.snaps:
        if rep.max_volume > 0:
            out.append(
                f"allowed region '{rep.name}': max overlap {rep.max_volume:.3f} mm^3, "
                f"length {rep.max_length:.1f} mm, depth ~{rep.max_depth:.2f} mm"
                + ("  -> TOO LONG for a snap" if rep.too_long else "")
            )
    for w in res.warnings:
        out.append(f"WARNING: {w}")
    return "\n".join(out)


def to_dict(res: InsertionResult) -> dict:
    return {
        "pass": res.passed,
        "seated_only_pass": res.seated_pass,
        "start_clear": res.start_clear,
        "direction": res.direction,
        "travel": res.travel,
        "step": res.step,
        "grow": res.grow,
        "path": res.path,
        "steps": [
            {
                "index": s.index,
                "leg": s.leg,
                "to_go": s.offset,
                "unit": s.unit,
                "overlap": s.overlap,
                "outside": s.outside,
                "inside": s.inside,
            }
            for s in res.steps
        ],
        "snaps": [vars(r) for r in res.snaps],
        "warnings": res.warnings,
    }
