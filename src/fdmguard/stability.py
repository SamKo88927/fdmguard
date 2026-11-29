"""Print-orientation stability: will the part stay on the bed?

The mesh is taken in PRINT orientation (``up`` is the build direction). The
part is dropped so its lowest point is at z = 0. Measured:

- first-layer contact area: the section at z = 0.1 mm (also reported at 0.3 and 0.5);
- part height;
- contact width: the short side of the minimum rotated rectangle around the
  first-layer contact (how wide the base is in its narrowest direction);
- slenderness: height / contact width;
- centre of mass (uniform density) and whether it lies over the contact
  footprint (convex hull), with the tip angle atan(margin / COM height).

FAIL when (defaults, conservative and configurable):
- contact area < 20 mm^2, or
- height / contact width > 10, or
- the centre of mass is not over the contact footprint.
WARN (still PASS) when height / contact width > 5: use a brim or check adhesion.

This is a geometric screen, not a physics or adhesion simulation. Nozzle
forces, bed adhesion, brims and supports that touch the bed are not modelled.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d as m3d
import numpy as np
from shapely.geometry import Point

from .geometry import check_solid, section, up_axis_transform

CONTACT_Z = (0.1, 0.3, 0.5)


@dataclass
class StabilityResult:
    up: str
    height: float
    contact: dict[float, float]  # z -> section area (mm^2)
    contact_width: float
    slenderness: float
    com: tuple[float, float, float]
    com_over_base: bool
    tip_margin: float  # mm from COM projection to the footprint edge (negative = outside)
    tip_angle_deg: float
    min_contact: float
    max_slenderness: float
    warn_slenderness: float
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def first_layer(self) -> float:
        return self.contact[CONTACT_Z[0]]

    @property
    def passed(self) -> bool:
        return not self.failures


def center_of_mass(solid: m3d.Manifold) -> np.ndarray:
    mesh = solid.to_mesh()
    v = np.asarray(mesh.vert_properties, dtype=float)[:, :3]
    t = np.asarray(mesh.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0  # signed tetra volumes from the origin
    total = vol.sum()
    return ((a + b + c) / 4.0 * vol[:, None]).sum(axis=0) / total


def check_stability(
    solid: m3d.Manifold,
    up: str = "z",
    min_contact: float = 20.0,
    max_slenderness: float = 10.0,
    warn_slenderness: float = 5.0,
) -> StabilityResult:
    check_solid(solid)
    part = up_axis_transform(solid, up)
    bb = part.bounding_box()
    part = part.translate([0.0, 0.0, -bb[2]])
    height = float(bb[5] - bb[2])
    contact = {z: float(section(part, z).area) for z in CONTACT_Z}
    base = section(part, CONTACT_Z[0])
    com = center_of_mass(part)

    if base.is_empty:
        width, hull_margin, over = 0.0, -float("inf"), False
    else:
        rect = base.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        sides = [np.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(len(xs) - 1)]
        width = float(min(s for s in sides if s > 0)) if any(s > 0 for s in sides) else 0.0
        hull = base.convex_hull
        p = Point(com[0], com[1])
        over = hull.contains(p)
        d = hull.exterior.distance(p) if hull.geom_type == "Polygon" else 0.0
        hull_margin = d if over else -d
    slender = height / width if width > 0 else float("inf")
    angle = float(np.degrees(np.arctan2(hull_margin, com[2]))) if np.isfinite(hull_margin) else -90.0

    res = StabilityResult(
        up=up,
        height=height,
        contact=contact,
        contact_width=width,
        slenderness=slender,
        com=tuple(float(x) for x in com),  # type: ignore[arg-type]
        com_over_base=over,
        tip_margin=float(hull_margin) if np.isfinite(hull_margin) else float("nan"),
        tip_angle_deg=angle,
        min_contact=min_contact,
        max_slenderness=max_slenderness,
        warn_slenderness=warn_slenderness,
    )
    if res.first_layer < min_contact:
        res.failures.append(f"first-layer contact {res.first_layer:.1f} mm^2 < {min_contact:g} mm^2")
    if slender > max_slenderness:
        res.failures.append(f"height / contact width = {slender:.1f} > {max_slenderness:g}")
    if not over:
        res.failures.append("centre of mass is not over the contact footprint: the part leans out of its base")
    if not res.failures and slender > warn_slenderness:
        res.warnings.append(
            f"height / contact width = {slender:.1f} > {warn_slenderness:g}: add a brim or check bed adhesion"
        )
    return res


def format_result(res: StabilityResult, name: str = "part") -> str:
    c = res.contact
    lines = [
        f"stability: {name}: up axis {res.up}",
        f"  height                 : {res.height:.1f} mm",
        f"  bed contact z=0.1/0.3/0.5 : {c[0.1]:.1f} / {c[0.3]:.1f} / {c[0.5]:.1f} mm^2  (min {res.min_contact:g})",
        f"  contact width          : {res.contact_width:.2f} mm",
        f"  height / contact width : {res.slenderness:.1f}  (warn > {res.warn_slenderness:g}, fail > {res.max_slenderness:g})",
        (
            f"  centre of mass         : z {res.com[2]:.1f} mm, over base: {'yes' if res.com_over_base else 'NO'}, "
            f"tip angle {res.tip_angle_deg:.1f} deg"
        ),
        f"  -> {'PASS' if res.passed else 'FAIL'}",
    ]
    lines += [f"  FAIL: {f}" for f in res.failures]
    lines += [f"  WARNING: {w}" for w in res.warnings]
    return "\n".join(lines)
