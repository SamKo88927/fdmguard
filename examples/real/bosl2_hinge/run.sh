#!/usr/bin/env sh
# Real-model example: the BOSL2 "Basic hinge" with a 1.75 mm filament pin. Expected exit codes are checked.
set -u
cd "$(dirname "$0")" || exit 2
FG="uv run fdmguard"
S=stl
BAD=0
run() { want=$1; shift; echo; echo "\$ fdmguard $*"; $FG "$@"; got=$?; echo "[exit $got]"; [ "$got" -eq "$want" ] || { echo "UNEXPECTED: wanted $want"; BAD=1; }; }

echo "## Default hinge: pin hole drawn at 1.75 mm for a 1.75 mm filament pin"
run 1 holes --pin 1.75 --fit slip --up x $S/hinge_outer_default.stl $S/hinge_inner_default.stl
run 1 insertion $S/filament_pin_1.75.stl $S/hinge_outer_default.stl $S/hinge_inner_default_seated.stl --direction=x --travel 40
echo "### the same push-in with no FDM over-size (an exact CAD interference check) passes"
run 0 insertion $S/filament_pin_1.75.stl $S/hinge_outer_default.stl $S/hinge_inner_default_seated.stl --direction=x --travel 40 --grow 0
echo "### the swing itself is clear"
run 0 insertion $S/hinge_inner_default_seated.stl $S/hinge_outer_default.stl --path '[{"rotate": {"axis": "x", "point": [0, 0, 3], "angle": 180}}]'

echo; echo "## Hinge with pin_diam=2.1"
run 0 holes --pin 1.75 --fit slip --up x $S/hinge_outer_pin2.1.stl $S/hinge_inner_pin2.1.stl
run 0 insertion $S/filament_pin_1.75.stl $S/hinge_outer_pin2.1.stl $S/hinge_inner_pin2.1_seated.stl --direction=x --travel 40
run 0 insertion $S/hinge_inner_pin2.1_seated.stl $S/hinge_outer_pin2.1.stl --path '[{"rotate": {"axis": "x", "point": [0, 0, 3], "angle": 180}}]'
exit $BAD
