// Source of the STLs in stl/. Needs BOSL2 (https://github.com/BelfrySCAD/BOSL2, commit 1351a9f).
// The hinge is the first example in BOSL2's hinges.scad ("Basic hinge").
//   openscad -D 'INNER=false' -D 'PIN=1.75' -o stl/hinge_outer_default.stl hinge.scad
//   openscad -D 'INNER=true'  -D 'PIN=1.75' -o stl/hinge_inner_default.stl hinge.scad
//   openscad -D 'INNER=false' -D 'PIN=2.1'  -o stl/hinge_outer_pin2.1.stl hinge.scad
//   openscad -D 'INNER=true'  -D 'PIN=2.1'  -o stl/hinge_inner_pin2.1.stl hinge.scad
include <BOSL2/std.scad>
include <BOSL2/hinges.scad>
INNER = false;
PIN = 1.75;  // BOSL2 default pin_diam for a filament pin
$fn = 64;
knuckle_hinge(length=35, segs=5, offset=3, arm_height=1, inner=INNER, pin_diam=PIN);
