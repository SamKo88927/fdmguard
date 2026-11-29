"""Write the synthetic example meshes to examples/out/ (all generated in code, no product meshes).

Run from the repository root:
    uv run python examples/make_examples.py
"""

from __future__ import annotations

from pathlib import Path

from fdmguard.geometry import save_mesh
from fdmguard.synthetic import all_examples

OUT = Path(__file__).parent / "out"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, solid in all_examples().items():
        save_mesh(solid, OUT / f"{name}.stl")
        print(f"wrote examples/out/{name}.stl  ({solid.volume():.1f} mm^3)")


if __name__ == "__main__":
    main()
