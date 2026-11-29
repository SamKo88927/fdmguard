"""Each real failure mode must be caught, and each fixed version must pass."""

from __future__ import annotations

import manifold3d as m3d
import pytest

from fdmguard import synthetic as s
from fdmguard.geometry import MeshError, check_solid
from fdmguard.holes import check_holes, recommend
from fdmguard.insertion import Box, _step_offsets, check_insertion
from fdmguard.necks import check_necks
from fdmguard.stability import check_stability
from fdmguard.strips import check_strips


def sweep(moving, fixed, allowed=None, travel=s.INSERT_TRAVEL, **kw):
    return check_insertion(moving, {"socket": fixed}, s.INSERT_DIR, travel, 0.25, 0.1, allowed, **kw)


# --- 4. insertion path ---------------------------------------------------


def test_seated_only_pocket_passes_seated_but_fails_path():
    r = sweep(s.insert_with_rim(), s.socket_seated_only())
    assert r.seated_pass, "the bad pocket must look fine at the seated pose (that is the trap)"
    assert not r.passed
    worst = max(st.outside_total for st in r.steps)
    assert worst > 10.0


def test_swept_pocket_passes():
    r = sweep(s.insert_with_rim(), s.socket_swept())
    assert r.seated_pass and r.passed
    assert max(st.outside_total for st in r.steps) < 1e-3


def test_snap_tab_needs_allowed_region():
    assert not sweep(s.insert_with_snap_tab(), s.socket_snap()).passed
    r = sweep(s.insert_with_snap_tab(), s.socket_snap(), [s.SNAP_TAB_BOX])
    assert r.passed
    assert r.snaps[0].max_length == pytest.approx(8.2, abs=0.05)
    assert r.snaps[0].max_depth == pytest.approx(0.75, abs=0.05)


def test_long_rim_is_not_a_snap_even_inside_allowed_box():
    r = sweep(s.insert_with_rim(), s.socket_seated_only(), [s.RIM_BOX])
    assert all(st.outside_total < 1e-3 for st in r.steps)  # box swallowed all the overlap...
    assert r.snaps[0].too_long  # ...but the overlap is 22 mm long
    assert not r.passed


def test_long_rim_split_across_tiled_boxes_still_fails():
    tiles = [Box((-12.0, 6.5, 5.0), (0.0, 8.5, 21.0), "a"), Box((0.0, 6.5, 5.0), (12.0, 8.5, 21.0), "b")]
    r = sweep(s.insert_with_rim(), s.socket_seated_only(), tiles)
    assert all(st.outside_total < 1e-3 for st in r.steps)
    assert any(rep.too_long for rep in r.snaps) and not r.passed


def test_full_grow_mode_runs_and_grows_the_stop_face():
    r = sweep(s.insert_with_rim(), s.socket_swept(), grow_mode="full")
    assert not r.seated_pass  # full grow also grows into the pocket floor: documented behaviour
    assert all(st.outside_total < 1e-3 for st in r.steps[:-1])


def test_zero_seat_clearance_fails_even_seated():
    r = sweep(s.insert_zero_clearance(), s.socket_plain())
    assert not r.seated_pass and not r.passed


def test_full_clearance_plain_block_passes():
    from fdmguard.synthetic import _insert_body

    assert sweep(_insert_body(), s.socket_plain()).passed


def test_start_pose_inside_fixed_part_is_not_a_pass():
    r = sweep(s.insert_with_rim(), s.socket_swept(), travel=5.0)
    assert not r.start_clear and not r.passed
    assert any("start pose" in w for w in r.warnings)


def test_seated_pose_always_tested():
    offs = _step_offsets(20.1, 0.25)
    assert offs[0] == pytest.approx(20.1) and offs[-1] == 0.0
    assert _step_offsets(1.0, 0.25) == [1.0, 0.75, 0.5, 0.25, 0.0]


def test_empty_mesh_is_an_error_not_a_pass():
    with pytest.raises(MeshError):
        check_solid(m3d.Manifold(), "empty")
    with pytest.raises(MeshError):
        check_insertion(m3d.Manifold(), {"socket": s.socket_plain()})


def test_box_parse():
    b = Box.parse("tab:5,8,21,-5,6.5,5")
    assert b.name == "tab" and b.lo == (-5, 6.5, 5) and b.hi == (5, 8, 21)


# --- 2. necks ------------------------------------------------------------


def test_thin_neck_splits_into_two_chunks():
    r = check_necks(s.split_part(0.5, 0.9))
    assert r.components == 1 and r.chunks == 2 and r.status == "NECK"


def test_neck_1p6_survives():
    r = check_necks(s.split_part(1.6, 2.0))
    assert r.passed and r.chunks == 1


def test_all_thin_part_reports_thin_not_pass():
    r = check_necks(s.box(0, 0, 0, 10, 10, 1.0))
    assert r.status == "THIN" and not r.passed


def test_vanished_body_cannot_cancel_a_neck():
    thin_plate = s.box(40, 0, 0, 50, 10, 1.0)  # erodes to nothing
    r = check_necks(s.split_part(0.5, 0.9) + thin_plate)
    assert r.components == 2 and r.chunks == 2  # totals match, but...
    assert r.status == "NECK" and not r.passed


def test_two_bodies_reported():
    r = check_necks(s.box(0, 0, 0, 5, 5, 5) + s.box(8, 0, 0, 13, 5, 5))
    assert r.components == 2 and r.passed
    assert any("separate bodies" in n for n in r.notes)


# --- 3. strips -----------------------------------------------------------


def test_thin_strip_plate_fails_and_reports_marginal_band():
    r = check_strips(s.strip_plate(1.7, 1.2))
    assert not r.passed
    assert 0.08 < r.thin_fraction < 0.2
    assert r.marginal_fraction > 0.5
    widths = sorted(round(w.width, 1) for w in r.worst)
    assert widths and max(widths) < 1.6


def test_wide_strip_plate_passes():
    r = check_strips(s.strip_plate(2.4))
    assert r.passed and r.thin_fraction < 1e-9


def test_square_corners_give_no_false_thin_area():
    r = check_strips(s.box(0, 0, 0, 10, 10, 2) - s.box(3, 3, -1, 7, 7, 3))  # 3 mm frame
    assert r.passed and r.thin_fraction < 1e-6


@pytest.mark.parametrize(
    "solid",
    [
        s.pin_block(2.1),
        m3d.Manifold.cylinder(5, 10, 10, 128),
        m3d.Manifold.cylinder(3, 10, 10, 128) - m3d.Manifold.cylinder(7, 7, 7, 128).translate([0, 0, -1]),
        s.box(0, 0, 0, 20, 10, 2).rotate([0, 0, 30]),
    ],
)
def test_round_and_rotated_parts_have_no_false_thin_area(solid):
    r = check_strips(solid)
    assert r.passed and r.thin_fraction < 1e-6


def test_up_axis_changes_layers():
    plate = s.strip_plate(1.7, 1.2).rotate([90, 0, 0])  # stood on edge: plate normal is now -Y
    assert check_strips(plate, up="-y").thin_fraction == pytest.approx(
        check_strips(s.strip_plate(1.7, 1.2)).thin_fraction, abs=0.02
    )


# --- 1. holes ------------------------------------------------------------


def test_hole_recommendations():
    assert recommend(1.75, "slip") == pytest.approx(2.10)
    assert recommend(3.0, "screw-clearance") == pytest.approx(3.6)
    assert recommend(3.0, "screw-tap") == pytest.approx(2.8)
    assert recommend(2.0, "peg") - 2.0 >= 0.4 - 1e-9


def test_pin_hole_1p9_flagged_2p1_ok():
    _, bad = check_holes(s.pin_block(1.90), 1.75, "slip")
    _, good = check_holes(s.pin_block(2.10), 1.75, "slip")
    assert len(bad) == 1 and not bad[0].ok
    assert len(good) == 1 and good[0].ok


# --- 5. print orientation stability --------------------------------------


def test_tall_part_on_edge_fails():
    r = check_stability(s.post_on_edge())
    assert not r.passed
    assert r.first_layer < 20 and r.slenderness > 10


def test_same_part_on_face_passes():
    r = check_stability(s.post_face_down())
    assert r.passed and r.first_layer > 120 and r.height == pytest.approx(54.0)
    assert r.com_over_base and not r.warnings


def test_stability_up_axis_and_slender_warning():
    lying = s.bearing_post().rotate([90, 0, 0])  # long axis now along -Y
    assert check_stability(lying, up="-y").height == pytest.approx(54.0, abs=1e-3)
    pin = s.box(0, 0, 0, 6, 6, 40)  # 36 mm^2 contact, height/width 6.7: passes with a warning
    r = check_stability(pin)
    assert r.passed and r.warnings


def test_snap_depth_warning():
    r = sweep(s.insert_with_snap_tab(), s.socket_snap(), [s.SNAP_TAB_BOX], warn_snap_depth=0.5)
    assert r.passed and any("deep" in w for w in r.warnings)
    assert not any("deep" in w for w in sweep(s.insert_with_snap_tab(), s.socket_snap(), [s.SNAP_TAB_BOX]).warnings)


def test_holes_ignore_shallow_round_recesses():
    """The inside of an engraved '0' (0.6 mm deep) is not a pin hole; a through hole still is."""
    block = s.pin_block(1.90) - s.cylinder_z(4, 4, 7.4, 9, 1.3)  # shallow round recess on the top face
    _, holes = check_holes(block, 1.75, "slip")
    assert len(holes) == 1 and holes[0].diameter < 2.0
    _, holes0 = check_holes(block, 1.75, "slip", min_depth=0)
    assert len(holes0) == 2
