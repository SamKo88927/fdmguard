"""Make the README figure: overlap vs insertion step for the synthetic block-into-pocket pairs.

Run from the repository root:
    uv run python examples/make_figures.py
All geometry is synthetic (fdmguard.synthetic); nothing here is a measured print.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from fdmguard import synthetic as s
from fdmguard.insertion import check_insertion

OUT = Path(__file__).resolve().parent.parent / "docs" / "insertion_sweep.png"
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def series(moving, fixed, allowed=None):
    r = check_insertion(moving, {"socket": fixed}, s.INSERT_DIR, s.INSERT_TRAVEL, 0.25, 0.1, allowed)
    return (
        [st.offset for st in r.steps],
        [st.outside_total for st in r.steps],
        [sum(st.inside.values()) for st in r.steps],
        r,
    )


def main() -> None:
    x_bad, y_bad, _, r_bad = series(s.insert_with_rim(), s.socket_seated_only())
    x_fix, y_fix, _, r_fix = series(s.insert_with_rim(), s.socket_swept())
    x_tab, _y_tab, in_tab, r_tab = series(s.insert_with_snap_tab(), s.socket_snap(), [s.SNAP_TAB_BOX])

    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    ax.plot(x_bad, y_bad, color="#eb6834", lw=2, label="seated-only pocket (FAIL)")
    ax.plot(x_tab, in_tab, color="#2a78d6", lw=2, ls="--", label="snap tab, overlap inside allowed region (PASS)")
    ax.plot(x_fix, y_fix, color="#1baf7a", lw=2, label="pocket cut by swept volume (PASS)")
    ax.scatter([0], [r_bad.seated.outside_total], s=60, color="#eb6834", edgecolor=SURFACE, linewidth=2, zorder=5)

    ax.annotate(
        "seated pose: 0 mm³ overlap\n(a seated-only check passes here)",
        xy=(0, 0),
        xytext=(3.2, 33),
        color=INK2,
        fontsize=8.5,
        arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8},
    )
    ax.text(7.2, max(y_bad) + 1.5, "22 mm rigid rim: undercut", color=INK, fontsize=8.5, ha="center")
    ax.text(7.2, max(in_tab) + 1.5, "8 mm snap tab", color=INK, fontsize=8.5, ha="center")
    ax.text(16.5, 1.5, "0 at every step", color=INK, fontsize=8.5, ha="center")

    ax.set_xlim(20, -0.3)  # read left to right as the part moves in
    ax.set_ylim(-1, max(y_bad) * 1.18)
    ax.set_xlabel("distance still to travel before seated (mm)", color=INK2)
    ax.set_ylabel("interference volume (mm³)", color=INK2)
    ax.set_title(
        "Insertion sweep: moving part grown 0.1 mm, 0.25 mm steps (synthetic geometry)",
        color=INK,
        fontsize=10,
        loc="left",
    )
    ax.grid(True, color=GRID, lw=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.legend(frameon=False, fontsize=8, labelcolor=INK, loc="upper left")
    fig.tight_layout()
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, facecolor=SURFACE)
    print(f"wrote docs/{OUT.name}")
    print(f"bad: seated {'PASS' if r_bad.seated_pass else 'FAIL'}, path {'PASS' if r_bad.passed else 'FAIL'}")
    print(
        f"fixed: path {'PASS' if r_fix.passed else 'FAIL'}; snap tab with allowed region: {'PASS' if r_tab.passed else 'FAIL'}"
    )


if __name__ == "__main__":
    main()
