"""The committed real-model example (BOSL2 hinge) gives the documented results."""

from __future__ import annotations

from pathlib import Path

import pytest

from fdmguard.geometry import load_mesh
from fdmguard.holes import check_holes
from fdmguard.insertion import check_insertion

S = Path(__file__).resolve().parents[1] / "examples" / "real" / "bosl2_hinge" / "stl"
if not S.exists():  # the source package on PyPI leaves the example meshes out
    pytest.skip("example meshes not present", allow_module_level=True)


def _push_pin(tag: str, grow: float):
    pin = load_mesh(S / "filament_pin_1.75.stl")
    fixed = {"outer": load_mesh(S / f"hinge_outer_{tag}.stl"), "inner": load_mesh(S / f"hinge_inner_{tag}_seated.stl")}
    return check_insertion(pin, fixed, (1, 0, 0), 40, grow=grow)


def test_bosl2_default_pin_hole_is_too_small_for_fdm():
    _, holes = check_holes(load_mesh(S / "hinge_outer_default.stl"), 1.75, "slip", up="x")
    assert len(holes) == 1 and abs(holes[0].diameter - 1.75) < 0.01 and not holes[0].ok
    assert _push_pin("default", 0.0).passed  # exact CAD: fits on screen
    assert not _push_pin("default", 0.1).passed  # with FDM over-size it does not


def test_bosl2_pin_2_1_passes():
    _, holes = check_holes(load_mesh(S / "hinge_inner_pin2.1.stl"), 1.75, "slip", up="x")
    assert len(holes) == 1 and holes[0].ok
    assert _push_pin("pin2.1", 0.1).passed


def test_bosl2_swing_is_clear():
    r = check_insertion(
        load_mesh(S / "hinge_inner_default_seated.stl"),
        {"outer": load_mesh(S / "hinge_outer_default.stl")},
        path=[{"rotate": {"axis": "x", "point": [0, 0, 3], "angle": 180}}],
    )
    assert r.passed
