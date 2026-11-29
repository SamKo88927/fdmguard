"""Thin-strip check on printed layers (2D morphological opening).

For each layer section P (at mid-layer height, in print orientation), compute
the opening  O = (P shrunk by w/2) grown by w/2.  Material in P but not in O
is narrower than ``w`` in that layer. A 3D erosion or wall-thickness check can
miss this on flat plates, because the plate is thick enough in Z while being
made mostly of narrow strips in XY.

Also reported: the "marginal" band, area that is at least ``w`` but narrower
than ``w + band`` (default 0.2 mm). A plate can pass at 1.6 mm and still be
mostly 1.6-1.8 mm strips.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d as m3d
from shapely.geometry.base import BaseGeometry

from .geometry import check_solid, layer_heights, polygons_of, section, up_axis_transform

JOIN = {"join_style": "mitre", "mitre_limit": 10.0}  # mitre joins keep square corners: no false thin area


def opening(poly: BaseGeometry, width: float) -> BaseGeometry:
    r = width / 2 - 1e-6  # a strip exactly ``width`` wide survives
    return poly.buffer(-r, **JOIN).buffer(r, **JOIN)


@dataclass
class Region:
    z: float
    area: float
    bbox: tuple[float, float, float, float]
    width: float  # rough mean width of the region: 2 * area / perimeter


@dataclass
class LayerResult:
    z: float
    area: float
    thin: float
    marginal: float


@dataclass
class StripResult:
    width: float
    band: float
    layer: float
    up: str
    layers: list[LayerResult]
    worst: list[Region]
    min_region: float
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.worst

    @property
    def thin_fraction(self) -> float:
        a = sum(layer.area for layer in self.layers)
        return sum(layer.thin for layer in self.layers) / a if a else 0.0

    @property
    def marginal_fraction(self) -> float:
        a = sum(layer.area for layer in self.layers)
        return sum(layer.marginal for layer in self.layers) / a if a else 0.0


def check_strips(
    solid: m3d.Manifold,
    width: float = 1.6,
    layer: float = 0.2,
    up: str = "z",
    band: float = 0.2,
    min_region: float = 0.5,
    top: int = 5,
) -> StripResult:
    """``min_region``: thin regions smaller than this (mm^2 per layer) are ignored as corner noise."""
    check_solid(solid)
    part = up_axis_transform(solid, up)
    layers: list[LayerResult] = []
    regions: list[Region] = []
    for z in layer_heights(part, layer):
        sec = section(part, z)
        if sec.is_empty:
            continue
        o1 = opening(sec, width)
        thin = sec.difference(o1)
        marginal = o1.difference(opening(sec, width + band))
        layers.append(LayerResult(float(z), sec.area, thin.area, marginal.area))
        for p in polygons_of(thin):
            if p.area >= min_region:
                regions.append(Region(float(z), p.area, tuple(p.bounds), 2 * p.area / p.length))  # type: ignore[arg-type]
    # keep the largest regions, one per distinct XY footprint
    regions.sort(key=lambda r: -r.area)
    worst: list[Region] = []
    for r in regions:
        if any(_same_bbox(r.bbox, w.bbox) for w in worst):
            continue
        worst.append(r)
        if len(worst) >= top:
            break
    res = StripResult(width, band, layer, up, layers, worst, min_region)
    if res.marginal_fraction > 0.25:
        res.notes.append(
            f"{res.marginal_fraction:.0%} of the section area is only {width:g}-{width + band:g} mm wide (marginal)"
        )
    return res


def _same_bbox(a, b, tol: float = 0.05) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def format_result(res: StripResult, name: str = "part") -> str:
    lines = [
        f"strips: {name}: min width {res.width:g} mm, layer {res.layer:g} mm, up axis {res.up}",
        f"  area narrower than {res.width:g} mm : {res.thin_fraction:6.1%}",
        f"  area {res.width:g}-{res.width + res.band:g} mm (marginal): {res.marginal_fraction:6.1%}",
        f"  layers checked: {len(res.layers)}   -> {'PASS' if res.passed else 'FAIL'}",
    ]
    if res.worst:
        lines.append("  worst thin regions (per layer):")
        for r in res.worst:
            b = r.bbox
            lines.append(
                f"    z={r.z:.2f}  {r.area:7.2f} mm^2  x {b[0]:.2f}..{b[2]:.2f}  y {b[1]:.2f}..{b[3]:.2f}"
                f"  (~{r.width:.2f} mm wide)"
            )
    lines += [f"  note: {n}" for n in res.notes]
    return "\n".join(lines)
