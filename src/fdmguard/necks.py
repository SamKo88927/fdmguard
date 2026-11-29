"""Thin-neck check by inward erosion.

Erode the solid by ``r`` (default 0.7 mm) on a voxel grid and count the chunks
that are left. If a part falls apart into more chunks than it had components,
two regions are joined only by something thinner than about ``2 r``. That is
the neck that snaps when you handle the print.

Accuracy: distances are measured between voxel centres, so the result is
good to about +-pitch/2 (0.025 mm at the default 0.05 mm pitch).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d as m3d
import numpy as np
from scipy import ndimage

from .geometry import check_solid, manifold_components, voxelize


@dataclass
class NeckResult:
    radius: float
    pitch: float
    components: int  # bodies in the input mesh (volume > min_chunk)
    chunks: int  # bodies left after erosion (volume > min_chunk)
    chunk_volumes: list[float]
    chunk_bboxes: list[tuple[float, ...]]
    chunks_per_body: list[int]
    notes: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if not self.chunks_per_body:
            return "THIN"  # nothing above min_chunk at all
        if any(n > 1 for n in self.chunks_per_body):
            return "NECK"  # a body falls apart into several chunks
        if any(n == 0 for n in self.chunks_per_body):
            return "THIN"  # a body is thinner than 2r everywhere: eroded to nothing
        return "PASS"

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


def _eroded_chunks(body: m3d.Manifold, radius: float, pitch: float, min_chunk: float):
    grid, origin = voxelize(body, pitch)
    # distance from each inside voxel centre to the nearest outside voxel centre
    dist = ndimage.distance_transform_edt(grid, sampling=pitch)
    # the surface lies about pitch/2 beyond the last inside voxel centre
    core = dist > radius + pitch / 2
    labels, n = ndimage.label(core)  # 6-connectivity: diagonal-only contact is not a connection
    vols, bboxes = [], []
    if n:
        counts = np.bincount(labels.ravel())[1:]
        for c, sl in zip(counts, ndimage.find_objects(labels)):
            v = float(c) * pitch**3
            if v <= min_chunk:
                continue
            lo = origin[::-1] + np.array([s.start for s in sl]) * pitch
            hi = origin[::-1] + np.array([s.stop - 1 for s in sl]) * pitch
            vols.append(v)
            bboxes.append((lo[2], lo[1], lo[0], hi[2], hi[1], hi[0]))
    return vols, bboxes


def check_necks(solid: m3d.Manifold, radius: float = 0.7, pitch: float = 0.05, min_chunk: float = 0.5) -> NeckResult:
    check_solid(solid)
    if pitch <= 0 or radius <= 0:
        raise ValueError("radius and pitch must be > 0")
    comps = manifold_components(solid, min_chunk)
    # Erode each body on its own, so one body vanishing cannot cancel another splitting.
    vols, bboxes, per_body = [], [], []
    for body in comps:
        v_b, bb_b = _eroded_chunks(body, radius, pitch, min_chunk)
        vols += v_b
        bboxes += bb_b
        per_body.append(len(v_b))
    res = NeckResult(radius, pitch, len(comps), len(vols), vols, bboxes, per_body)
    if len(comps) > 1:
        res.notes.append(f"input has {len(comps)} separate bodies; check that this is intended")
    if res.status == "NECK":
        res.notes.append(
            f"eroding {radius:g} mm splits a body into several chunks: some region is joined only by a "
            f"section thinner than ~{2 * radius:g} mm"
        )
    elif res.status == "THIN":
        res.notes.append(f"some or all material is thinner than ~{2 * radius:g} mm everywhere (eroded to nothing)")
    return res


def format_result(res: NeckResult, name: str = "part") -> str:
    lines = [
        f"necks: {name}: erosion r={res.radius:g} mm, pitch {res.pitch:g} mm",
        (
            f"  bodies in mesh: {res.components}   chunks after erosion: {res.chunks} "
            f"(per body: {', '.join(map(str, res.chunks_per_body))})   -> {res.status}"
        ),
    ]
    for v, b in zip(res.chunk_volumes, res.chunk_bboxes):
        lines.append(
            f"  chunk {v:8.2f} mm^3  bbox x {b[0]:.2f}..{b[3]:.2f}  y {b[1]:.2f}..{b[4]:.2f}  z {b[2]:.2f}..{b[5]:.2f}"
        )
    lines += [f"  note: {n}" for n in res.notes]
    return "\n".join(lines)
