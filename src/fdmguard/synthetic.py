"""Synthetic geometry that reproduces real FDM failure modes, plus a fixed version of each.

Everything here is generated in code with manifold3d. No third-party or product
meshes are used. Dimensions are chosen to match the failure, not any product.
"""

from __future__ import annotations

import manifold3d as m3d

from .insertion import Box, grow_solid, swept_volume


def box(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> m3d.Manifold:
    return m3d.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cylinder_z(cx: float, cy: float, z0: float, z1: float, d: float, segments: int = 96) -> m3d.Manifold:
    return m3d.Manifold.cylinder(z1 - z0, d / 2, d / 2, segments).translate([cx, cy, z0])


# --- 1. filament-pin hole -------------------------------------------------


def pin_block(hole_d: float) -> m3d.Manifold:
    """12 x 12 x 8 mm block with one vertical through-hole for a 1.75 mm filament pin."""
    return box(-6, -6, 0, 6, 6, 8) - cylinder_z(0, 0, -1, 9, hole_d)


# --- 2. neck left by a split ---------------------------------------------


def split_part(neck_thickness: float, neck_width: float) -> m3d.Manifold:
    """Two 10 x 10 x 4 mm blocks joined by a flat strip on the split face (z = 0)."""
    a = box(0, 0, 0, 10, 10, 4)
    b = box(14, 0, 0, 24, 10, 4)
    y0 = 5 - neck_width / 2
    neck = box(9.5, y0, 0, 14.5, y0 + neck_width, neck_thickness)
    return a + b + neck


# --- 3. thin flat strip plate --------------------------------------------


def strip_plate(frame_w: float, cross_w: float | None = None, thickness: float = 1.76) -> m3d.Manifold:
    """Flat plate: 40 x 30 mm frame of strips, one cross strip, a solid pad and a free 12 mm arm.

    ``frame_w`` is the frame strip width; ``cross_w`` (default = frame_w) is the
    cross strip and free arm width.
    """
    t = thickness
    w = frame_w
    c = frame_w if cross_w is None else cross_w
    frame = box(0, 0, 0, 40, 30, t) - box(w, w, -1, 40 - w, 30 - w, t + 1)
    cross = box(20 - c / 2, 0, 0, 20 + c / 2, 30, t)
    pad = box(4, 10, 0, 14, 20, t)
    arm = box(40, 15 - c / 2, 0, 52, 15 + c / 2, t)  # free arm sticking out 12 mm
    return frame + cross + pad + arm


# --- 4. block into pocket -------------------------------------------------
# Socket: 40 x 30 x 20 block with a pocket open at the top, floor at z = 6.
# Insert: block that drops straight down (-Z) into the pocket.

POCKET = (-13.0, -7.0, 6.0, 13.0, 7.0, 21.0)
SIDE_CLEAR = 0.25  # per side, seated pocket clearance for FDM
INSERT_DIR = (0.0, 0.0, -1.0)
INSERT_TRAVEL = 20.0
SNAP_TAB_BOX = Box((-5.0, 6.5, 5.0), (5.0, 8.5, 21.0), "tab")
RIM_BOX = Box((-12.0, 6.5, 5.0), (12.0, 8.5, 21.0), "rim")


def _socket_blank() -> m3d.Manifold:
    return box(-20, -15, 0, 20, 15, 20) - box(*POCKET)


def _insert_body(clear: float = SIDE_CLEAR) -> m3d.Manifold:
    x0, y0, z0, x1, y1, _ = POCKET
    return box(x0 + clear, y0 + clear, z0, x1 - clear, y1 - clear, 30)


def _side_feature(x_half: float, z0: float = 7.0, z1: float = 10.0, out: float = 0.9) -> m3d.Manifold:
    """Feature sticking out of the insert's +Y face by ``out`` mm (a keel/rim or a snap tab)."""
    y_face = POCKET[4] - SIDE_CLEAR
    return box(-x_half, y_face, z0, x_half, y_face + out, z1)


def _seated_recess(feature: m3d.Manifold, margin: float = 0.3) -> m3d.Manifold:
    """Recess carved around the feature at its SEATED pose only (the bad habit)."""
    b = feature.bounding_box()
    return box(b[0] - margin, b[1] - margin, b[2] - margin, b[3] + margin, b[4] + margin, b[5] + margin)


def insert_with_rim() -> m3d.Manifold:
    """Insert with a 22 mm long, 0.9 mm deep rim (the keel added for a support-free split)."""
    return _insert_body() + _side_feature(11.0)


def socket_seated_only() -> m3d.Manifold:
    """BAD: pocket + rim recess carved only at the seated pose (+0.3 mm). Seated check passes."""
    return _socket_blank() - _seated_recess(_side_feature(11.0))


def socket_swept() -> m3d.Manifold:
    """FIXED: pocket cut by the insert's swept volume along the insertion path, grown 0.25 mm in-plane."""
    sweep = swept_volume(insert_with_rim(), INSERT_DIR, INSERT_TRAVEL, step=0.25)
    return socket_seated_only() - grow_solid(sweep, 0.25, INSERT_DIR)


def insert_with_snap_tab() -> m3d.Manifold:
    """Original-style insert: plain block plus one small intentional snap tab (8 mm wide, 2 mm tall)."""
    return _insert_body() + _side_feature(4.0, 7.0, 9.0)


def socket_snap() -> m3d.Manifold:
    return _socket_blank() - _seated_recess(_side_feature(4.0, 7.0, 9.0))


def insert_zero_clearance() -> m3d.Manifold:
    """Seat faces with zero clearance (as drawn in CAD). FDM over-size makes this jam."""
    return _insert_body(clear=0.0)


def socket_plain() -> m3d.Manifold:
    return _socket_blank()


# --- 5. print orientation stability --------------------------------------


def _drop(solid: m3d.Manifold) -> m3d.Manifold:
    b = solid.bounding_box()
    return solid.translate([0.0, 0.0, -b[2]])


def bearing_post() -> m3d.Manifold:
    """54 mm tall post, 16 x 14 mm, with an 8 mm bearing bore along its long axis."""
    return box(-8, -7, 0, 8, 7, 54) - cylinder_z(0, 0, -1, 55, 8.0)


def post_face_down() -> m3d.Manifold:
    """Printed standing on its 16 x 14 face: bore axis vertical, so the bore prints round."""
    return bearing_post()


def post_on_edge() -> m3d.Manifold:
    """Printed tilted 45 degrees, balanced on one edge: least support, almost no bed contact."""
    return _drop(bearing_post().rotate([45.0, 0.0, 0.0]))


def insert_on_edge() -> m3d.Manifold:
    """The snap-tab insert tilted 45 degrees onto an edge (a 'minimum support' orientation)."""
    return _drop(insert_with_snap_tab().rotate([45.0, 0.0, 0.0]))


# --- 6. rotation paths: bayonet (slide, then twist) and hinge (swing) -----
# Bayonet: a plug with one radial lug goes down a tube (-Z) with the lug at 0 deg (+X), then twists +90 deg about Z
# so the lug ends at +Y. Hinge: a 30 mm leaf swings +90 deg about the Z axis from pointing -Y to pointing +X.

BAYONET_PATH = [
    {"translate": {"direction": "-z", "distance": 25.0}},
    {"rotate": {"axis": "z", "point": [0.0, 0.0, 0.0], "angle": 90.0}},
]
HINGE_PATH = [{"rotate": {"axis": "z", "point": [0.0, 0.0, 0.0], "angle": 90.0}}]


def _bayonet_tube() -> m3d.Manifold:
    return cylinder_z(0, 0, 0, 20, 24.0) - cylinder_z(0, 0, -1, 21, 16.0)


def _bayonet_lug(margin: float = 0.0) -> m3d.Manifold:
    """The lug at its SEATED angle (+Y): 3 mm wide, radially 7.5-10 mm, z 5-8; grown by ``margin``."""
    return box(-1.5 - margin, 7.5 - margin, 5.0 - margin, 1.5 + margin, 10.0 + margin, 8.0 + margin)


def bayonet_plug() -> m3d.Manifold:
    """Plug (seated): a 15.4 mm cylinder in a 16 mm bore (0.3 mm radial clearance) plus one lug."""
    return cylinder_z(0, 0, 0, 20, 15.4) + _bayonet_lug()


def bayonet_socket_seated_only() -> m3d.Manifold:
    """BAD: the lug recess is carved only at the seated pose (+0.3 mm). No channel to get there."""
    return _bayonet_tube() - _bayonet_lug(0.3)


def bayonet_socket_swept(angle: float = 90.0) -> m3d.Manifold:
    """FIXED: the L-shaped channel is cut by the lug (+0.3 mm) swept along the real path.

    ``angle=-90`` cuts the circumferential channel on the wrong side (a mirrored mistake); it must fail.
    """
    path = [BAYONET_PATH[0], {"rotate": {"axis": "z", "point": [0.0, 0.0, 0.0], "angle": angle}}]
    cutter = _bayonet_lug(0.3)  # the recess stays at the seated lug; only the channel side follows ``angle``
    return _bayonet_tube() - swept_volume(cutter, path=path, step=0.25)


def hinge_leaf() -> m3d.Manifold:
    """A 30 mm long, 2 mm thick leaf, seated along +X, hinged on the Z axis."""
    return box(0.5, -1.0, 0, 30.0, 1.0, 10)


def _hinge_back_wall() -> m3d.Manifold:
    return box(0, 1.3, 0, 32, 5, 10)


def hinge_frame_lip() -> m3d.Manifold:
    """BAD: a front lip at x 24-32 mm, 0.3 mm in front of the closed leaf. Clear when closed; the leaf's end hits it."""
    return _hinge_back_wall() + box(24, -4, 0, 32, -1.3, 10)


def hinge_frame_clear() -> m3d.Manifold:
    """FIXED: the lip starts beyond the leaf's swing radius (30.02 mm)."""
    return _hinge_back_wall() + box(30.6, -4, 0, 34, -1.3, 10)


def all_examples() -> dict[str, m3d.Manifold]:
    """Every synthetic mesh by file stem."""
    return {
        "pin_block_d1.90": pin_block(1.90),
        "pin_block_d2.10": pin_block(2.10),
        "split_neck_0.5x0.9": split_part(0.5, 0.9),
        "split_neck_1.6x2.0": split_part(1.6, 2.0),
        "plate_strips_1.7_1.2": strip_plate(1.7, 1.2),
        "plate_strips_2.4": strip_plate(2.4),
        "insert_rim": insert_with_rim(),
        "socket_seated_only": socket_seated_only(),
        "socket_swept": socket_swept(),
        "insert_snap_tab": insert_with_snap_tab(),
        "socket_snap": socket_snap(),
        "insert_zero_clearance": insert_zero_clearance(),
        "socket_plain": socket_plain(),
        "post_face_down": post_face_down(),
        "post_on_edge": post_on_edge(),
        "insert_on_edge": insert_on_edge(),
        "bayonet_plug": bayonet_plug(),
        "bayonet_socket_seated_only": bayonet_socket_seated_only(),
        "bayonet_socket_swept": bayonet_socket_swept(),
        "bayonet_socket_mirrored": bayonet_socket_swept(-90.0),
        "hinge_leaf": hinge_leaf(),
        "hinge_frame_lip": hinge_frame_lip(),
        "hinge_frame_clear": hinge_frame_clear(),
    }
