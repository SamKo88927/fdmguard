"""Multi-leg and rotation insertion paths (issue #1)."""

from __future__ import annotations

import json

import numpy as np
import pytest

from fdmguard import synthetic as s
from fdmguard.cli import main, run_json
from fdmguard.geometry import save_mesh
from fdmguard.insertion import check_insertion, swept_volume, to_dict
from fdmguard.path import Leg, apply, grow_rotating, leg_fractions, parse_path, start_poses
from fdmguard.synthetic import box, cylinder_z

ROT90 = [{"rotate": {"axis": "z", "point": [0, 0, 0], "angle": 90}}]


def ring(ri: float, ro: float):
    return cylinder_z(0, 0, 0, 10, 2 * ro) - cylinder_z(0, 0, -1, 11, 2 * ri)


def worst(r) -> float:
    return max(st.outside_total for st in r.steps)


# --- pose maths -------------------------------------------------------------


def test_start_pose_and_last_step_are_exact():
    legs = parse_path(s.BAYONET_PATH)
    starts = start_poses(legs)
    plug = s.bayonet_plug()
    b = apply(plug, starts[0]).bounding_box()  # lug at +X, 25 mm above the seated pose
    assert b[3] == pytest.approx(10.0, abs=1e-6) and b[2] == pytest.approx(25.0, abs=1e-6)
    b1 = apply(plug, starts[1]).bounding_box()  # bottom of the slide, before the twist
    assert b1[3] == pytest.approx(10.0, abs=1e-6) and b1[2] == pytest.approx(0.0, abs=1e-6)
    # every leg applied in order returns to the seated pose
    m = starts[1]
    m = legs[1].matrix(1.0) @ m
    assert np.allclose(m, np.eye(4), atol=1e-9)
    r = check_insertion(plug, {"tube": s.bayonet_socket_swept()}, path=s.BAYONET_PATH)
    assert r.steps[-1].offset == 0.0 and r.steps[-1].leg == 1 and r.steps[0].leg == 0
    assert r.steps[0].offset == pytest.approx(25.0) and r.steps[0].unit == "mm"
    # the leg boundary (bottom of the slide) is tested exactly once, as the last step of leg 0
    assert len([st for st in r.steps if st.leg == 0 and st.offset == 0.0]) == 1
    assert not [st for st in r.steps if st.leg == 1 and st.offset == pytest.approx(90.0)]


def test_rotation_steps_bound_chord_by_step():
    leg = Leg("rotate", axis=(0, 0, 1), point=(0, 0, 0), angle=90)
    part = box(0, -1, 0, 20, 1, 5)  # largest radius ~20.02 mm
    fr = leg_fractions(part, leg, 0.25)
    dth = np.radians(90) * (fr[1] - fr[0])
    assert 2 * 20.03 * np.sin(dth / 2) <= 0.25 + 1e-9
    with pytest.raises(ValueError, match="steps"):
        leg_fractions(part, leg, 0.0001)


# --- FDM grow on rotation legs: never a false pass ---------------------------


@pytest.mark.parametrize(("clear", "ok"), [(0.05, False), (0.08, False), (0.12, True), (0.2, True)])
def test_round_pin_in_bore(clear, ok):
    r = check_insertion(cylinder_z(0, 0, 0, 10, 8.0), {"bore": ring(4.0 + clear, 8)}, path=ROT90, grow=0.1)
    assert r.passed is ok


@pytest.mark.parametrize(("clear", "ok"), [(0.05, False), (0.08, False), (0.12, True)])
def test_square_pin_corners(clear, ok):
    r = check_insertion(box(-4, -4, 0, 4, 4, 10), {"bore": ring(4 * np.sqrt(2) + clear, 10)}, path=ROT90, grow=0.1)
    assert r.passed is ok


@pytest.mark.parametrize(("clear", "ok"), [(0.05, False), (0.08, False), (0.12, True)])
def test_wide_flat_face_is_grown_at_its_middle(clear, ok):
    """Vertices of a wide face are far from its middle; moving only them would grow the middle by ~0.077 mm."""
    path = [{"rotate": {"axis": "z", "angle": 0.001}}]
    r = check_insertion(box(2, -5, 0, 6, 5, 10), {"wall": box(6 + clear, -3, 0, 9, 3, 10)}, path=path, grow=0.1)
    assert r.passed is ok


def test_grown_part_contains_original_and_handles_axis():
    leg = Leg("rotate", axis=(0, 0, 1), point=(0, 0, 0), angle=90)
    pin = cylinder_z(0, 0, 0, 10, 0.1, 32)  # thinner than the grow, on the axis
    g = grow_rotating(pin, 0.1, leg)
    assert g.bounding_box()[3] == pytest.approx(0.15, abs=1e-6)
    assert (pin - g).is_empty() or (pin - g).volume() < 1e-6
    plug = s.bayonet_plug()
    g2 = grow_rotating(plug, 0.1, leg)
    assert g2.volume() > plug.volume() and ((plug - g2).is_empty() or (plug - g2).volume() < 1e-6)


def test_tangential_stop_face_is_not_grown():
    """A leaf that rotates to rest against a stop face (zero gap) must not report contact from the grow."""
    leaf = box(0.5, 0.0, 0, 20, 2, 10)  # seated with its -Y face on y = 0
    stop = box(0.5, -3, 0, 20, 0.0, 10)  # stop below it, touching
    r = check_insertion(leaf, {"stop": stop}, path=[{"rotate": {"axis": "z", "angle": -30}}], grow=0.1)
    assert r.seated_pass and r.passed


# --- bayonet and hinge: seated-only PASS, path FAIL ---------------------------


def test_bayonet_seated_only_fails_on_path():
    r = check_insertion(s.bayonet_plug(), {"tube": s.bayonet_socket_seated_only()}, path=s.BAYONET_PATH)
    assert r.seated_pass and not r.passed


def test_bayonet_swept_passes_and_mirrored_fails():
    plug = s.bayonet_plug()
    assert check_insertion(plug, {"tube": s.bayonet_socket_swept()}, path=s.BAYONET_PATH).passed
    bad = check_insertion(plug, {"tube": s.bayonet_socket_swept(-90.0)}, path=s.BAYONET_PATH)
    assert bad.seated_pass and not bad.passed
    # a straight drop cannot reach the twisted seat either
    assert not check_insertion(plug, {"tube": s.bayonet_socket_swept()}, (0, 0, -1), 25).passed


def test_hinge_lip_fails_and_clear_passes():
    leaf = s.hinge_leaf()
    bad = check_insertion(leaf, {"frame": s.hinge_frame_lip()}, path=s.HINGE_PATH)
    assert bad.seated_pass and not bad.passed
    assert check_insertion(leaf, {"frame": s.hinge_frame_clear()}, path=s.HINGE_PATH).passed
    # swinging the wrong way runs the leaf through the back wall
    wrong = [{"rotate": {"axis": "z", "angle": -90}}]
    assert not check_insertion(leaf, {"frame": s.hinge_frame_clear()}, path=wrong).passed


def test_path_start_inside_bbox_is_flagged_for_translate_first():
    path = [{"translate": {"direction": "-z", "distance": 5}}, ROT90[0]]
    r = check_insertion(s.bayonet_plug(), {"tube": s.bayonet_socket_swept()}, path=path)
    assert not r.start_clear and not r.passed and r.warnings


def test_swept_volume_along_path_contains_start_and_seated():
    plug = s.bayonet_plug()
    sweep = swept_volume(plug, path=s.BAYONET_PATH, step=1.5)
    start = apply(plug, start_poses(parse_path(s.BAYONET_PATH))[0])
    for part in (plug, start):
        left = part - sweep
        assert left.is_empty() or left.volume() < 1e-3


def test_json_has_path_legs_and_units():
    r = check_insertion(s.hinge_leaf(), {"frame": s.hinge_frame_clear()}, path=s.HINGE_PATH)
    d = to_dict(r)
    assert d["direction"] is None and d["travel"] is None and d["path"][0]["rotate"]["angle"] == 90
    assert {st["unit"] for st in d["steps"]} == {"deg"}
    straight = to_dict(check_insertion(s.insert_with_rim(), {"s": s.socket_swept()}, (0, 0, -1), 20))
    assert straight["path"] is None and straight["steps"][0]["unit"] == "mm" and straight["travel"] == 20


# --- CLI, tradeoff and MCP ---------------------------------------------------


@pytest.fixture(scope="module")
def meshes(tmp_path_factory):
    d = tmp_path_factory.mktemp("paths")
    for name in ("bayonet_plug", "bayonet_socket_seated_only", "bayonet_socket_swept", "hinge_leaf"):
        save_mesh(getattr(s, name)(), d / f"{name}.stl")
    save_mesh(s.hinge_frame_lip(), d / "hinge_frame_lip.stl")
    return d


def test_cli_path_inline_and_conflict(meshes):
    plug, ok = str(meshes / "bayonet_plug.stl"), str(meshes / "bayonet_socket_swept.stl")
    assert main(["insertion", plug, ok, "--path", json.dumps(s.BAYONET_PATH)]) == 0
    assert (
        main(["insertion", plug, str(meshes / "bayonet_socket_seated_only.stl"), "--path", json.dumps(s.BAYONET_PATH)])
        == 1
    )
    assert main(["insertion", plug, ok, "--path", json.dumps(s.BAYONET_PATH), "--travel", "5"]) == 2
    assert main(["insertion", plug, ok, "--path", '[{"spin": {}}]']) == 2
    d = run_json(["insertion", plug, ok, "--path", json.dumps(s.BAYONET_PATH), "--step", "0.00001"])
    assert d["status"] == "ERROR" and "steps" in d["error"]


def test_tradeoff_spec_with_path(meshes, tmp_path):
    from fdmguard.tradeoff import decide, load_options

    (tmp_path / "hinge.yaml").write_text("legs:\n  - rotate: {axis: z, angle: 90}\n")
    opts = tmp_path / "o.yaml"
    opts.write_text(
        f"""
options:
  - name: original
    original: true
    insertion: {{check: insertion, moving: {meshes / "hinge_leaf.stl"}, fixed: [{meshes / "hinge_frame_lip.stl"}], path: hinge.yaml}}
    necks: pass
    strips: pass
    stability: pass
"""
    )
    o, limits, metrics = load_options(opts)
    assert decide(o, limits, metrics).recommended is None
    assert o[0].gates["insertion"] == "FAIL"


def test_mcp_check_insertion_with_path(meshes):
    from test_server import call, doc_of

    res = call(
        "check_insertion",
        {
            "moving": str(meshes / "bayonet_plug.stl"),
            "fixed": [str(meshes / "bayonet_socket_seated_only.stl")],
            "path": s.BAYONET_PATH,
        },
    )
    d = doc_of(res[2])
    assert d["status"] == "FAIL" and d["results"][0]["seated_only_pass"] is True
    assert d["results"][0]["path"][1]["rotate"]["angle"] == 90
