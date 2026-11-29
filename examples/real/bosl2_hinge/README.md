# Real-model example: BOSL2 knuckle hinge with a filament pin

The model is the "Basic hinge" example from [BOSL2](https://github.com/BelfrySCAD/BOSL2)
`hinges.scad` (commit `1351a9f`): two hinge halves, 35 mm long, 5 knuckle
segments, joined by a piece of 1.75 mm filament as the pin. BOSL2 is
BSD-2-Clause; its licence is in [LICENSE-BOSL2](LICENSE-BOSL2). The STLs in
`stl/` were exported from [hinge.scad](hinge.scad) with OpenSCAD and reproduce
byte for byte. `*_seated.stl` is the inner half turned 180 degrees about the
hinge axis (opened flat), and `filament_pin_1.75.stl` is the pin on the hinge
axis (x, through y = 0, z = 3).

Run it: `sh examples/real/bosl2_hinge/run.sh` (expected exit codes are checked).

## Result

| Hinge | exact CAD check (grow 0) | fdmguard pin push-in (grow 0.1 mm) | `holes` (slip fit) | swing 180 deg |
|---|---|---|---|---|
| BOSL2 default, `pin_diam` 1.75 | PASS | **FAIL** | **FAIL**: hole 1.751 mm, needs >= 2.10 | PASS |
| `pin_diam=2.1` | PASS | PASS | PASS: hole 2.101 mm | PASS |

With its default, BOSL2 draws the pin hole at the pin's diameter, 1.75 mm. An
exact CAD interference check passes: a 1.75 mm pin fits a 1.75 mm hole on
screen. FDM holes print about 0.1-0.3 mm small, so on a real print the
filament is likely too tight to go in (we did not print this model), which is
the same failure as F1 in the
[design document](../../../docs/DESIGN.md). fdmguard flags it twice: `holes`
recommends at least 2.10 mm, and the pin push-in sweep with the 0.1 mm FDM
grow fails at the seated pose. Setting BOSL2's `pin_diam=2.1` passes both. The
hinge swing itself is clear.

This is not a bug report against BOSL2: `pin_diam` is documented and
adjustable. It shows why a hole size that is "correct in CAD" needs an FDM
allowance, and that the check catches it on a real, widely used model.

Real output (shortened):

```text
$ fdmguard holes --pin 1.75 --fit slip --up x stl/hinge_outer_default.stl stl/hinge_inner_default.stl
holes: hinge_outer_default.stl: pin 1.75 mm, fit 'slip' -> draw holes at >= 2.10 mm
| 0 | -3.00,0.00 | 1.751 | +0.001 | -17.4..17.4 | NO |
holes: hinge_inner_default.stl: pin 1.75 mm, fit 'slip' -> draw holes at >= 2.10 mm
| 0 | -3.00,0.00 | 1.751 | +0.001 | -10.4..10.2 | NO |

$ fdmguard insertion stl/filament_pin_1.75.stl stl/hinge_outer_default.stl stl/hinge_inner_default_seated.stl --direction=x --travel 40
seated-pose-only check : FAIL  (outside overlap 18.963 mm^3)
insertion-path sweep   : FAIL  (worst step 160 at 0.00 mm to go, outside overlap 18.963 mm^3; 161 steps of 0.25 mm, grow 0.1 mm)

$ fdmguard insertion ... --grow 0
insertion-path sweep   : PASS  (no overlap outside allowed regions at any step; 161 steps of 0.25 mm, grow 0 mm)
```

The 0.1 mm grow and the 2.10 mm slip-fit size are starting points, not
measurements; see issue #3 for calibration on real printers.
