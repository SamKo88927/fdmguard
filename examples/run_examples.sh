#!/usr/bin/env sh
# Generate the synthetic meshes and run every check on the bad and fixed versions.
# Each check prints its exit code (0 = PASS, 1 = FAIL). The first argument of run()
# is the expected exit code; the script exits 1 if any check does not match.
set -u
cd "$(dirname "$0")/.." || exit 2
uv run python examples/make_examples.py > /dev/null
O=examples/out
FG="uv run fdmguard"

BAD=0
run() {
  want=$1; shift
  echo; echo "\$ fdmguard $*"; $FG "$@"; got=$?
  echo "[exit $got]"
  [ "$got" -eq "$want" ] || { echo "UNEXPECTED: wanted exit $want"; BAD=1; }
}

echo "## 1. filament-pin holes (1.75 mm pin, slip fit)"
run 1 holes --pin 1.75 --fit slip $O/pin_block_d1.90.stl
run 0 holes --pin 1.75 --fit slip $O/pin_block_d2.10.stl

echo; echo "## 2. neck left by a split"
run 1 necks $O/split_neck_0.5x0.9.stl
run 0 necks $O/split_neck_1.6x2.0.stl

echo; echo "## 3. thin flat strips"
run 1 strips $O/plate_strips_1.7_1.2.stl
run 0 strips $O/plate_strips_2.4.stl

echo; echo "## 4. block into pocket"
echo "### 4a. BAD: rim recess carved at the seated pose only"
run 1 insertion $O/insert_rim.stl $O/socket_seated_only.stl --direction=-z --travel 20
echo "### 4b. FIXED: pocket cut by the swept volume"
run 0 insertion $O/insert_rim.stl $O/socket_swept.stl --direction=-z --travel 20
echo "### 4c. small snap tab, no allowed region (fails)"
run 1 insertion $O/insert_snap_tab.stl $O/socket_snap.stl --direction=-z --travel 20
echo "### 4d. small snap tab, declared as an allowed snap region (passes)"
run 0 insertion $O/insert_snap_tab.stl $O/socket_snap.stl --direction=-z --travel 20 --allow tab:-5,6.5,5,5,8.5,21
echo "### 4e. long rim declared as a 'snap' (still fails: a rigid rim is not a snap)"
run 1 insertion $O/insert_rim.stl $O/socket_seated_only.stl --direction=-z --travel 20 --allow rim:-12,6.5,5,12,8.5,21
echo "### 4f. zero seat clearance as drawn in CAD"
run 1 insertion $O/insert_zero_clearance.stl $O/socket_plain.stl --direction=-z --travel 20

echo; echo "## 4g. bayonet: slide, then twist (multi-leg path)"
echo "### BAD: lug recess carved at the seated pose only (seated passes, path fails)"
run 1 insertion $O/bayonet_plug.stl $O/bayonet_socket_seated_only.stl --path examples/bayonet_path.yaml
echo "### FIXED: L-channel cut by the lug swept along the path"
run 0 insertion $O/bayonet_plug.stl $O/bayonet_socket_swept.stl --path examples/bayonet_path.yaml
echo "### BAD: channel twists the wrong way (mirrored)"
run 1 insertion $O/bayonet_plug.stl $O/bayonet_socket_mirrored.stl --path examples/bayonet_path.yaml

echo; echo "## 4h. hinge: swing about an axis (rotation path)"
echo "### BAD: front lip inside the leaf's swing (clear when closed)"
run 1 insertion $O/hinge_leaf.stl $O/hinge_frame_lip.stl --path examples/hinge_path.yaml
echo "### FIXED: lip beyond the swing radius"
run 0 insertion $O/hinge_leaf.stl $O/hinge_frame_clear.stl --path examples/hinge_path.yaml

echo; echo "## 5. print-orientation stability"
run 1 stability $O/post_on_edge.stl
run 0 stability $O/post_face_down.stl

echo; echo "## 6. trade-off table"
run 0 tradeoff examples/tradeoff_block.yaml

exit $BAD
