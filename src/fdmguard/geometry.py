"""Mesh loading, Manifold conversion and layer sections.

All lengths are millimetres. All volumes are mm^3.
"""

from __future__ import annotations

from functools import reduce
from pathlib import Path

import manifold3d as m3d
import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

AXES = {"x": 0, "y": 1, "z": 2}


class MeshError(ValueError):
    """Raised when a mesh cannot be used as a closed solid."""


def to_manifold(vertices: np.ndarray, faces: np.ndarray, name: str = "mesh") -> m3d.Manifold:
    """Convert vertex/face arrays to a Manifold and refuse anything that is not a valid solid.

    A failed conversion gives an empty Manifold. Every intersection with an empty
    Manifold is zero, so a check would silently PASS. That is why this raises.
    """
    mesh = m3d.Mesh(
        vert_properties=np.ascontiguousarray(vertices, dtype=np.float32),
        tri_verts=np.ascontiguousarray(faces, dtype=np.uint32),
    )
    solid = m3d.Manifold(mesh)
    check_solid(solid, name)
    return solid


def check_solid(solid: m3d.Manifold, name: str = "mesh") -> None:
    if solid.status() != m3d.Error.NoError:
        raise MeshError(f"{name}: not a closed manifold solid ({solid.status()})")
    if solid.is_empty() or solid.volume() <= 0:
        raise MeshError(f"{name}: empty or zero-volume solid")


def load_mesh(path: str | Path) -> m3d.Manifold:
    """Load STL/OBJ/PLY/3MF (anything trimesh reads) as a Manifold."""
    import trimesh

    path = Path(path)
    if not path.exists():
        raise MeshError(f"{path}: file not found")
    loaded = trimesh.load(path, force="mesh", process=True)
    if not isinstance(loaded, trimesh.Trimesh) or len(loaded.faces) == 0:
        raise MeshError(f"{path.name}: no triangles found")
    loaded.merge_vertices()
    return to_manifold(np.asarray(loaded.vertices), np.asarray(loaded.faces), path.name)


def save_mesh(solid: m3d.Manifold, path: str | Path) -> None:
    import trimesh

    mesh = solid.to_mesh()
    tm = trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tm.export(path)


def up_axis_transform(solid: m3d.Manifold, up: str) -> m3d.Manifold:
    """Rotate so that the given axis ('x', 'y', 'z', optionally '-x' etc.) becomes +Z (build direction)."""
    up = up.lower().strip()
    sign = -1.0 if up.startswith("-") else 1.0
    axis = up.lstrip("+-")
    if axis not in AXES:
        raise ValueError(f"up axis must be x, y or z (got {up!r})")
    if axis == "z":
        return solid if sign > 0 else solid.rotate([180.0, 0.0, 0.0])
    if axis == "x":
        return solid.rotate([0.0, -90.0 * sign, 0.0])
    return solid.rotate([90.0 * sign, 0.0, 0.0])


def section(solid: m3d.Manifold, z: float) -> BaseGeometry:
    """Horizontal cross-section at height z as a shapely (Multi)Polygon.

    Rings are combined even-odd, which is correct for the non-overlapping
    contours of a valid solid (islands inside holes included).
    """
    rings = solid.slice(float(z)).to_polygons()
    polys = [Polygon(np.asarray(r)) for r in rings if len(r) >= 3]
    polys = [p if p.is_valid else p.buffer(0) for p in polys]
    if not polys:
        return Polygon()
    return reduce(lambda a, b: a.symmetric_difference(b), polys)


def layer_heights(solid: m3d.Manifold, layer: float) -> np.ndarray:
    """Mid-layer z values from the bottom of the part, like a slicer."""
    bb = solid.bounding_box()
    zmin, zmax = bb[2], bb[5]
    n = max(1, int(np.floor((zmax - zmin) / layer + 1e-9)))
    return zmin + layer * (np.arange(n) + 0.5)


def polygons_of(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon) and not g.is_empty]


def voxelize(solid: m3d.Manifold, pitch: float) -> tuple[np.ndarray, np.ndarray]:
    """Occupancy grid from layer sections sampled at voxel centres.

    Returns (grid[z, y, x] bool, origin xyz of voxel (0,0,0) centre). One empty
    voxel border is kept on every side so erosion sees the outside.
    """
    bb = np.asarray(solid.bounding_box(), dtype=float)
    lo, hi = bb[:3] - pitch, bb[3:] + pitch
    xs = np.arange(lo[0] + pitch / 2, hi[0], pitch)
    ys = np.arange(lo[1] + pitch / 2, hi[1], pitch)
    zs = np.arange(lo[2] + pitch / 2, hi[2], pitch)
    gx, gy = np.meshgrid(xs, ys)
    grid = np.zeros((len(zs), len(ys), len(xs)), dtype=bool)
    for k, z in enumerate(zs):
        sec = section(solid, z)
        if sec.is_empty:
            continue
        grid[k] = shapely.contains_xy(sec, gx, gy)
    return grid, np.array([xs[0], ys[0], zs[0]])


def manifold_components(solid: m3d.Manifold, min_volume: float = 0.0) -> list[m3d.Manifold]:
    return [p for p in solid.decompose() if p.volume() > min_volume]
