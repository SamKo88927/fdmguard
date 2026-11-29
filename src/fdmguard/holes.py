"""Printed hole sizes for pins and screws.

FDM holes usually print 0.1-0.3 mm smaller than drawn (vertical holes; the
exact value depends on printer, material, slicer and hole compensation). The
table below gives STARTING POINTS for the diameter to draw in CAD. Calibrate
with your own printer before trusting them for a batch.
"""

from __future__ import annotations

from dataclasses import dataclass

import manifold3d as m3d
import numpy as np
from shapely.geometry import Polygon

from .geometry import check_solid, layer_heights, polygons_of, section, up_axis_transform

# fit type -> (diametral allowance added to the nominal diameter in mm, description)
FITS: dict[str, tuple[float, str]] = {
    "press": (0.10, "light press: a pin pressed into a printed hole"),
    "slip": (0.35, "slip fit: a metal or filament pin slides in by hand (1.75 mm filament -> 2.10 mm)"),
    "peg": (0.40, "printed peg in printed hole: at least 0.4 mm diametral clearance"),
    "screw-clearance": (0.60, "screw passes freely (M3 -> 3.6 mm)"),
    "screw-tap": (-0.20, "screw cuts its own thread in the plastic (M3 -> 2.8 mm pilot)"),
}
TOL = 0.03  # mm; polygonal holes measure slightly under their nominal diameter


def recommend(nominal: float, fit: str) -> float:
    if fit not in FITS:
        raise ValueError(f"fit must be one of {', '.join(FITS)}")
    return round(nominal + FITS[fit][0], 2)


def recommend_table(nominal: float) -> str:
    lines = [f"| fit | draw hole at (mm) for nominal {nominal:g} mm | meaning |", "|---|---|---|"]
    for fit, (_, desc) in FITS.items():
        lines.append(f"| {fit} | {recommend(nominal, fit):.2f} | {desc} |")
    return "\n".join(lines)


@dataclass
class Hole:
    cx: float
    cy: float
    diameter: float  # smallest area-equivalent diameter seen over the hole's layers
    z0: float
    z1: float
    ok: bool | None = None


def find_holes(
    solid: m3d.Manifold, up: str = "z", layer: float = 0.2, circularity: float = 0.9, min_depth: float = 1.0
) -> list[Hole]:
    """Circular holes whose axis is along the up axis, found from layer sections.

    Holes shallower than ``min_depth`` (for example the inside of an engraved "0") are ignored.
    """
    check_solid(solid)
    part = up_axis_transform(solid, up)
    holes: dict[tuple[int, int], Hole] = {}
    for z in layer_heights(part, layer):
        for poly in polygons_of(section(part, z)):
            for ring in poly.interiors:
                p = Polygon(ring)
                if p.length == 0:
                    continue
                circ = 4 * np.pi * p.area / p.length**2
                if circ < circularity:
                    continue
                d = 2 * np.sqrt(p.area / np.pi)
                c = p.centroid
                key = (round(c.x * 10), round(c.y * 10))
                h = holes.get(key)
                if h is None:
                    holes[key] = Hole(c.x, c.y, d, float(z), float(z))
                else:
                    h.diameter = min(h.diameter, d)
                    h.z1 = float(z)
    deep = [h for h in holes.values() if h.z1 - h.z0 + layer >= min_depth - 1e-9]
    return sorted(deep, key=lambda h: (h.cx, h.cy))


def check_holes(
    solid: m3d.Manifold, pin: float, fit: str, up: str = "z", layer: float = 0.2, min_depth: float = 1.0
) -> tuple[float, list[Hole]]:
    need = recommend(pin, fit)
    holes = find_holes(solid, up, layer, min_depth=min_depth)
    for h in holes:
        h.ok = h.diameter >= need - TOL
    return need, holes


def format_holes(need: float, holes: list[Hole], pin: float, fit: str, name: str = "part") -> str:
    lines = [
        f"holes: {name}: pin {pin:g} mm, fit '{fit}' -> draw holes at >= {need:.2f} mm",
        "| hole | centre x,y | measured d (mm) | clearance (mm) | z range | ok |",
        "|---|---|---|---|---|---|",
    ]
    for i, h in enumerate(holes):
        lines.append(
            f"| {i} | {h.cx + 0.0:.2f},{h.cy + 0.0:.2f} | {h.diameter:.3f} | {h.diameter - pin:+.3f} | "
            f"{h.z0:.1f}..{h.z1:.1f} | {'yes' if h.ok else 'NO'} |"
        )
    if not holes:
        lines.append("(no circular holes along the up axis)")
    return "\n".join(lines)
