"""Calibration print for fdmguard's hole and clearance defaults (issue #3).

Three parts, every one engraved with its number:
  1  plate (96 x 82 mm): rows of vertical holes, labelled with the drawn diameter
       A  1.75 mm filament pin, slip fit     1.85 1.95 2.05 2.15 2.25
       B  M3 screw clearance                 3.2  3.4  3.6  3.8
       C  M3 self-tapping pilot              2.5  2.7  2.9
       D  printed 5.0 mm peg (part 2)        5.2  5.3  5.4  5.5  5.6
       E  square pockets for a printed 10.0 mm key (part 3), width = 10 + 2 x per-side clearance
                                             10.2 10.4 10.5 10.6  (0.10 0.20 0.25 0.30 per side)
       F  rib on the back edge with HORIZONTAL holes (axis parallel to the bed): 2.1 and 3.6
  2  peg: 5.0 mm diameter, 8 mm long, on a numbered tab
  3  key: 10.0 x 10.0 mm, 6 mm tall, on a numbered tab

Print flat as generated (no supports), 0.2 mm layers, your usual PLA settings, no hole/XY compensation.
Run:  uv run --with build123d python examples/calibration/make_calibration.py
Writes examples/calibration/out/{1_plate,2_peg,3_key}.stl
"""

from __future__ import annotations

from pathlib import Path

from build123d import Align, Box, Cylinder, Pos, Rot, Text, export_stl, extrude

OUT = Path(__file__).parent / "out"
T = 4.0  # plate thickness
ENGRAVE = 0.6
FONT = 2.6

ROWS = [
    ("A", [1.85, 1.95, 2.05, 2.15, 2.25]),
    ("B", [3.2, 3.4, 3.6, 3.8]),
    ("C", [2.5, 2.7, 2.9]),
    ("D", [5.2, 5.3, 5.4, 5.5, 5.6]),
]
KEY = 10.0
POCKETS = [10.2, 10.4, 10.5, 10.6]
W, L = 96.0, 82.0  # plate size (x, y)
PITCH = 17.0
MIN = (Align.MIN, Align.MIN, Align.MIN)


def engraving(text: str, x: float, y: float, z_top: float, size: float = FONT):
    """Solid to subtract: text centred at (x, y), ENGRAVE deep from a top face at z_top."""
    sk = Text(text, font_size=size, align=(Align.CENTER, Align.CENTER))
    return Pos(x, y, z_top - ENGRAVE) * extrude(sk, amount=ENGRAVE + 0.01)


def plate():
    part = Box(W, L, T, align=MIN) + Pos(0, L - 6, T) * Box(W, 6, 8, align=MIN)  # rib for row F
    cuts = []
    y = 8.0
    for name, ds in ROWS:
        cuts.append(engraving(name, 4.0, y, T))
        for k, d in enumerate(ds):
            x = 14.0 + k * PITCH
            cuts.append(Pos(x, y, T / 2) * Cylinder(d / 2, T + 2))
            cuts.append(engraving(f"{d:g}", x + 7.0, y, T, 2.2))
        y += 11.0
    # row E: square pockets, 3 mm deep, for the printed 10 mm key (part 3)
    ye = y + 4.0
    cuts.append(engraving("E", 4.0, ye, T))
    for k, w in enumerate(POCKETS):
        x = 16.0 + k * 20.0
        cuts.append(Pos(x, ye, T) * Box(w, w, 3.0, align=(Align.CENTER, Align.CENTER, Align.MAX)))
        cuts.append(engraving(f"{w:g}", x, ye - 7.5, T, 2.2))
    # row F: horizontal holes through the rib (axis along y), centred 4 mm above the plate top
    for k, d in enumerate([2.1, 3.6]):
        x = 30.0 + k * 30.0
        cuts.append(Pos(x, L - 3, T + 4) * Rot(90, 0, 0) * Cylinder(d / 2, 10))
        cuts.append(engraving(f"F{d:g}", x + 10, L - 3, T + 8, 2.2))
    cuts.append(engraving("1", W - 6, 56.0, T, 4))  # part number, right of the pockets
    for c in cuts:
        part = part - c
    return part


def tab_with(feature, number: str):
    part = Box(16, 16, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)) + feature
    return part - engraving(number, 5.0, -5.0, 2, 3.5)


def peg():
    return tab_with(Pos(-2, 2, 2) * Cylinder(2.5, 8, align=(Align.CENTER, Align.CENTER, Align.MIN)), "2")


def key():
    return tab_with(Pos(-1.5, 1.5, 2) * Box(KEY, KEY, 6, align=(Align.CENTER, Align.CENTER, Align.MIN)), "3")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, part in (("1_plate", plate()), ("2_peg", peg()), ("3_key", key())):
        export_stl(part, str(OUT / f"{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        bb = part.bounding_box()
        print(
            f"wrote {name}.stl  {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm, volume {part.volume:.0f} mm^3"
        )


if __name__ == "__main__":
    main()
