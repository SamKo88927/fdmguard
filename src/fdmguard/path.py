"""Multi-leg insertion paths: straight moves and rotations about a fixed axis.

A path is a list of legs in ASSEMBLY ORDER. The moving part is given in its SEATED pose, which is where the last leg
ends. Each leg is one of::

    {"translate": {"direction": "-z" | [dx, dy, dz], "distance": 20}}
    {"rotate": {"axis": "z" | [ax, ay, az], "point": [x, y, z], "angle": 90}}

``angle`` is in degrees, right-handed about ``axis`` through ``point`` (fixed-part frame). A bayonet, for example, is
``[{"translate": {"direction": "-z", "distance": 25}}, {"rotate": {"axis": "z", "point": [0, 0, 0], "angle": 90}}]``.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import manifold3d as m3d
import numpy as np

MAX_STEPS = 5000  # per check; keeps a large-radius rotation from hanging an agent call

_NAMED = {"x": (1, 0, 0), "-x": (-1, 0, 0), "y": (0, 1, 0), "-y": (0, -1, 0), "z": (0, 0, 1), "-z": (0, 0, -1)}


def _vec3(v, what: str) -> np.ndarray:
    if isinstance(v, str):
        t = v.strip().lower()
        if t in _NAMED:
            return np.array(_NAMED[t], dtype=float)
        v = [float(x) for x in t.split(",")]
    a = np.asarray(v, dtype=float).reshape(-1)
    if a.shape != (3,) or not np.all(np.isfinite(a)):
        raise ValueError(f"{what} needs 3 finite numbers or x|-x|y|-y|z|-z, got {v!r}")
    return a


def _unit(v, what: str) -> np.ndarray:
    a = _vec3(v, what)
    n = float(np.linalg.norm(a))
    if n == 0:
        raise ValueError(f"{what} must be non-zero")
    return a / n


@dataclass(frozen=True)
class Leg:
    kind: str  # "translate" or "rotate"
    direction: tuple[float, float, float] = (0.0, 0.0, -1.0)  # translate: unit motion direction
    distance: float = 0.0  # translate: mm
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)  # rotate: unit axis
    point: tuple[float, float, float] = (0.0, 0.0, 0.0)  # rotate: a point on the axis
    angle: float = 0.0  # rotate: degrees, right-handed about axis

    @property
    def unit(self) -> str:
        return "mm" if self.kind == "translate" else "deg"

    @property
    def length(self) -> float:
        """Leg length in its own unit (mm or degrees)."""
        return self.distance if self.kind == "translate" else abs(self.angle)

    def matrix(self, s: float) -> np.ndarray:
        """4x4 transform that applies fraction ``s`` (0..1) of this leg."""
        m = np.eye(4)
        if self.kind == "translate":
            m[:3, 3] = np.asarray(self.direction) * self.distance * s
            return m
        k = np.asarray(self.axis)
        th = math.radians(self.angle) * s
        kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
        r = np.eye(3) + math.sin(th) * kx + (1 - math.cos(th)) * (kx @ kx)
        p = np.asarray(self.point)
        m[:3, :3] = r
        m[:3, 3] = p - r @ p
        return m

    def to_dict(self) -> dict:
        if self.kind == "translate":
            return {"translate": {"direction": list(self.direction), "distance": self.distance}}
        return {"rotate": {"axis": list(self.axis), "point": list(self.point), "angle": self.angle}}


def parse_leg(item: dict) -> Leg:
    if not isinstance(item, dict) or len(item) != 1:
        raise ValueError(f"each path leg is {{'translate': {{...}}}} or {{'rotate': {{...}}}}, got {item!r}")
    ((kind, args),) = item.items()
    if not isinstance(args, dict):
        raise ValueError(f"leg {kind!r} needs a mapping of options")  # noqa: TRY004 - bad input, exit 2
    if kind == "translate":
        dist = float(args.get("distance", 0))
        if not math.isfinite(dist) or dist <= 0:
            raise ValueError("translate distance must be > 0 mm")
        return Leg(
            "translate", direction=tuple(_unit(args.get("direction", "-z"), "translate direction")), distance=dist
        )
    if kind == "rotate":
        ang = float(args.get("angle", 0))
        if not math.isfinite(ang) or ang == 0 or abs(ang) > 720:
            raise ValueError("rotate angle must be non-zero degrees, at most 720")
        return Leg(
            "rotate",
            axis=tuple(_unit(args.get("axis", "z"), "rotate axis")),
            point=tuple(_vec3(args.get("point", [0, 0, 0]), "rotate point")),
            angle=ang,
        )
    raise ValueError(f"unknown path leg {kind!r} (use translate or rotate)")


def parse_path(spec) -> list[Leg]:
    """Legs from a list, a {"legs": [...]} mapping, a JSON/YAML string, or a path to a JSON/YAML file."""
    if isinstance(spec, list) and spec and all(isinstance(x, Leg) for x in spec):
        return list(spec)
    if isinstance(spec, (str, Path)):
        text = str(spec).strip()
        if text[:1] not in "[{":
            p = Path(text)
            if not p.exists():
                raise FileNotFoundError(f"{p}: path file not found")
            text = p.read_text(encoding="utf-8")
        try:
            spec = json.loads(text)
        except json.JSONDecodeError:
            import yaml

            spec = yaml.safe_load(text)
    if isinstance(spec, dict):
        spec = spec.get("legs", spec.get("path"))
    if not isinstance(spec, list) or not spec:
        raise ValueError("a path is a non-empty list of legs")
    return [parse_leg(x) for x in spec]


def apply(solid: m3d.Manifold, m: np.ndarray) -> m3d.Manifold:
    return solid.transform(np.asarray(m, dtype=float)[:3, :4])


def start_poses(legs: list[Leg]) -> list[np.ndarray]:
    """Transform from the SEATED pose to the pose at the start of each leg."""
    out: list[np.ndarray] = []
    acc = np.eye(4)  # seated -> start of leg k, built backwards from the last leg
    for leg in reversed(legs):
        acc = np.linalg.inv(leg.matrix(1.0)) @ acc
        out.append(acc.copy())
    return list(reversed(out))


def _radius_max(solid: m3d.Manifold, leg: Leg) -> float:
    v = np.asarray(solid.to_mesh().vert_properties)[:, :3]
    if len(v) == 0:
        return 0.0
    rel = v - np.asarray(leg.point)
    k = np.asarray(leg.axis)
    radial = rel - np.outer(rel @ k, k)
    return float(np.max(np.linalg.norm(radial, axis=1)))


def leg_fractions(solid_at_leg_start: m3d.Manifold, leg: Leg, step: float) -> list[float]:
    """Fractions 0..1 along a leg so that no point of the part moves more than ``step`` mm between samples."""
    if step <= 0:
        raise ValueError("step must be > 0")
    if leg.kind == "translate":
        n = max(1, math.ceil(leg.distance / step - 1e-9))
    else:
        r = _radius_max(solid_at_leg_start, leg)
        if r <= step / 2:
            n = 1
        else:
            dth = 2 * math.asin(min(1.0, step / (2 * r)))  # chord <= step at the largest radius
            n = max(1, math.ceil(math.radians(abs(leg.angle)) / dth - 1e-9))
    if n > MAX_STEPS:
        raise ValueError(f"path needs {n} steps on one leg (> {MAX_STEPS}); use a larger --step")
    return [j / n for j in range(n + 1)]


def grow_rotating(solid: m3d.Manifold, grow: float, leg: Leg, refine: float = 1.0) -> m3d.Manifold:
    """FDM over-size for a part that rotates about ``leg``'s axis.

    The part is grown by ``grow`` radially (towards and away from the axis) and along the axis: the directions
    perpendicular to its motion. It is not grown along the motion (tangentially), so a stop face that the part
    rotates against is not grown, as for straight paths. The radial offset moves every vertex by ``grow`` along its
    own radial direction, after refining edges to ``refine`` mm so flat faces follow the offset.
    """
    if grow <= 0:
        return solid
    k = np.asarray(leg.axis)
    p = np.asarray(leg.point)
    fine = solid.refine_to_length(refine)

    def radial(sign: float):
        def f(v: np.ndarray) -> np.ndarray:
            rel = v - p
            along = rel @ k
            rad = rel - np.outer(along, k)
            r = np.linalg.norm(rad, axis=1)
            safe = np.where(r > 1e-9, r, 1.0)
            new_r = np.maximum(r + sign * grow, r * 0.5) if sign < 0 else r + grow
            scale = np.where(r > 1e-9, new_r / safe, 1.0)
            return p + np.outer(along, k) + rad * scale[:, None]

        return f

    parts = [solid, fine.warp_batch(radial(+1.0)), fine.warp_batch(radial(-1.0))]
    parts += [solid.translate((k * grow).tolist()), solid.translate((-k * grow).tolist())]
    grown = m3d.Manifold.batch_boolean(parts, m3d.OpType.Add)
    _guard(solid, grown)
    return grown


def _guard(original: m3d.Manifold, grown: m3d.Manifold) -> None:
    """A grown part must be a valid solid that contains the original."""
    if grown.status() != m3d.Error.NoError or grown.is_empty():
        raise ValueError(f"growing the moving part failed ({grown.status()}); check the mesh or use --grow 0")
    if grown.volume() < original.volume() - 1e-6:
        raise ValueError("growing the moving part made it smaller; check the mesh")
    lost = original - grown
    if not lost.is_empty() and lost.volume() > 1e-3:
        raise ValueError("the grown moving part does not contain the original; check the mesh")


def local_direction(leg: Leg, centre: np.ndarray, pose: np.ndarray) -> np.ndarray:
    """Motion direction at a point (fixed-part frame) during a leg: tangent for a rotation."""
    if leg.kind == "translate":
        return np.asarray(leg.direction)
    k = np.asarray(leg.axis)
    t = np.cross(k, centre - np.asarray(leg.point)) * (1 if leg.angle > 0 else -1)
    n = float(np.linalg.norm(t))
    return t / n if n > 1e-9 else k
