# Calibration print (issue #3)

fdmguard's tolerance table (2.10 mm slip holes for 1.75 mm filament, M3
clearance 3.6 mm, M3 pilot 2.8 mm, printed peg clearance 0.4 mm, seat
clearance 0.2-0.25 mm per side, 0.1 mm grow) is a set of starting points. This
print measures what your printer actually does.

![calibration plate](plate.png)

Parts (STL in [out/](out/), made by [make_calibration.py](make_calibration.py)):

| Part | What | Rows / sizes (drawn) |
|---|---|---|
| 1 plate, 96 x 82 x 4 mm | vertical holes | A: 1.75 filament pin 1.85 / 1.95 / 2.05 / 2.15 / 2.25 |
| | | B: M3 clearance 3.2 / 3.4 / 3.6 / 3.8 |
| | | C: M3 self-tap pilot 2.5 / 2.7 / 2.9 |
| | | D: holes for the printed 5.0 mm peg 5.2 / 5.3 / 5.4 / 5.5 / 5.6 |
| | square pockets, 3 mm deep | E: for the printed 10.0 mm key 10.2 / 10.4 / 10.5 / 10.6 (0.10 / 0.20 / 0.25 / 0.30 per side) |
| | horizontal holes in the back rib | F: 2.1 and 3.6 (axis parallel to the bed) |
| 2 peg | 5.0 mm peg, 8 mm long | |
| 3 key | 10.0 x 10.0 mm, 6 mm tall | |

Every part has its number engraved. Print all three flat as generated, no
supports, 0.2 mm layers, your usual PLA profile. Turn off XY / hole
compensation so the numbers mean what they say (or note the setting).

To regenerate: `uv run --with build123d python examples/calibration/make_calibration.py`.

## What to record

Copy [RESULTS_TEMPLATE.md](RESULTS_TEMPLATE.md), fill it in, and post it on
issue #3. For each hole: the measured diameter if you have pin gauges or drill
bits, and whether the real part fits:

- A: does a piece of 1.75 mm filament slide in by hand? Press in? Not at all?
- B: does an M3 screw pass freely?
- C: does an M3 screw self-tap without cracking the plate?
- D and E: does the printed peg / key go in by hand, with a press, or not at all?
