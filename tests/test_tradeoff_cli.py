"""Trade-off rules and CLI exit codes."""

from __future__ import annotations

import textwrap

import pytest

from fdmguard import synthetic as s
from fdmguard.cli import main
from fdmguard.geometry import save_mesh
from fdmguard.tradeoff import TradeoffError, decide, load_options


@pytest.fixture(scope="module")
def meshes(tmp_path_factory):
    d = tmp_path_factory.mktemp("meshes")
    for name, solid in s.all_examples().items():
        save_mesh(solid, d / f"{name}.stl")
    return d


def write(tmp_path, text):
    p = tmp_path / "opts.yaml"
    p.write_text(textwrap.dedent(text))
    return p


def test_unknown_gate_is_unverified_and_gated_out(tmp_path):
    p = write(
        tmp_path,
        """
        options:
          - {name: original, original: true, insertion: pass, necks: pass, strips: pass, stability: pass, support_pct: 20}
          - {name: split, geometry_change: major, extra_hardware: 2, insertion: pass, necks: pass, support_pct: 0}
        """,
    )
    d = decide(*load_options(p))
    assert d.recommended.name == "original"
    assert "UNVERIFIED" in d.table
    assert [o.name for o in d.passing] == ["original"]


def test_missing_original_is_an_error(tmp_path):
    p = write(tmp_path, "options:\n  - {name: split, insertion: pass, necks: pass, strips: pass, stability: pass}\n")
    with pytest.raises(TradeoffError):
        load_options(p)
    assert main(["tradeoff", str(p)]) == 2


def test_original_failing_is_said_out_loud(tmp_path):
    p = write(
        tmp_path,
        """
        options:
          - {name: original, original: true, insertion: fail, necks: pass, strips: pass, stability: pass}
          - {name: fix, geometry_change: minor, insertion: pass, necks: pass, strips: pass, stability: pass}
        """,
    )
    d = decide(*load_options(p))
    assert d.recommended.name == "fix"
    assert "original does not pass" in d.reason


def test_function_neutral_pareto_better_option_wins(tmp_path):
    p = write(
        tmp_path,
        """
        print_metrics: [support_pct, print_time_min]
        options:
          - {name: original, original: true, insertion: pass, necks: pass, strips: pass, stability: pass, support_pct: 20, print_time_min: 90}
          - {name: reorient, geometry_change: none, insertion: pass, necks: pass, strips: pass, stability: pass, support_pct: 5, print_time_min: 90}
          - {name: split, geometry_change: major, extra_hardware: 2, insertion: pass, necks: pass, strips: pass, stability: pass, support_pct: 0, print_time_min: 60}
        """,
    )
    d = decide(*load_options(p))
    assert d.recommended.name == "reorient"  # split prints better but changes more: not chosen silently


def test_min_support_orientation_gated_out_by_stability(meshes, tmp_path):
    p = write(
        tmp_path,
        f"""
        options:
          - {{name: original, original: true, insertion: pass, necks: pass, strips: pass, support_pct: 21.5,
              stability: {{check: stability, mesh: {meshes}/post_face_down.stl}}}}
          - {{name: diagonal, geometry_change: none, insertion: pass, necks: pass, strips: pass, support_pct: 2.8,
              stability: {{check: stability, mesh: {meshes}/post_on_edge.stl}}}}
        """,
    )
    opts, limits, metrics = load_options(p)
    assert opts[0].gates["stability"] == "PASS" and opts[1].gates["stability"] == "FAIL"
    assert decide(opts, limits, metrics).recommended.name == "original"


def test_stability_missing_is_unverified(tmp_path):
    p = write(tmp_path, "options:\n  - {name: original, original: true, insertion: pass, necks: pass, strips: pass}\n")
    opts, _, _ = load_options(p)
    assert opts[0].gates["stability"] == "UNVERIFIED"


def test_nothing_passes_exit_1(tmp_path):
    p = write(
        tmp_path,
        "options:\n  - {name: original, original: true, insertion: fail, necks: pass, strips: pass, stability: pass}\n",
    )
    assert main(["tradeoff", str(p)]) == 1


def test_tradeoff_runs_insertion_checks(meshes, tmp_path):
    p = write(
        tmp_path,
        f"""
        options:
          - name: original
            original: true
            insertion: {{check: insertion, moving: {meshes}/insert_snap_tab.stl, fixed: [{meshes}/socket_snap.stl],
                         allowed: ["tab:-5,6.5,5,5,8.5,21"]}}
            necks: pass
            strips: pass
            stability: pass
          - name: split seated-only
            geometry_change: major
            insertion: {{check: insertion, moving: {meshes}/insert_rim.stl, fixed: [{meshes}/socket_seated_only.stl]}}
            necks: pass
            strips: pass
            stability: pass
        """,
    )
    opts, _limits, _metrics = load_options(p)
    assert opts[0].gates["insertion"] == "PASS"
    assert opts[1].gates["insertion"] == "FAIL"


# --- CLI exit codes through the entry point ------------------------------


def test_cli_insertion_exit_codes(meshes, capsys):
    bad = main(["insertion", f"{meshes}/insert_rim.stl", f"{meshes}/socket_seated_only.stl", "--direction=-z"])
    out = capsys.readouterr().out
    assert bad == 1 and "seated-pose-only check : PASS" in out and "insertion-path sweep   : FAIL" in out
    assert main(["insertion", f"{meshes}/insert_rim.stl", f"{meshes}/socket_swept.stl", "--direction=-z"]) == 0


def test_cli_other_checks(meshes):
    assert main(["necks", f"{meshes}/split_neck_0.5x0.9.stl"]) == 1
    assert main(["necks", f"{meshes}/split_neck_1.6x2.0.stl"]) == 0
    assert main(["strips", f"{meshes}/plate_strips_1.7_1.2.stl"]) == 1
    assert main(["strips", f"{meshes}/plate_strips_2.4.stl"]) == 0
    assert main(["holes", "--pin", "1.75", "--fit", "slip", f"{meshes}/pin_block_d1.90.stl"]) == 1
    assert main(["holes", "--pin", "1.75", "--fit", "slip", f"{meshes}/pin_block_d2.10.stl"]) == 0
    assert main(["holes", "--pin", "3"]) == 0
    assert main(["stability", f"{meshes}/post_on_edge.stl"]) == 1
    assert main(["stability", f"{meshes}/post_face_down.stl"]) == 0
    # no round holes along --up is "nothing checked", not a pass
    assert main(["holes", "--pin", "1.75", "--fit", "slip", "--up", "x", f"{meshes}/pin_block_d2.10.stl"]) == 1


def test_cli_bad_input_exit_2(tmp_path):
    assert main(["necks", str(tmp_path / "missing.stl")]) == 2
    open_mesh = tmp_path / "open.stl"
    open_mesh.write_text(
        "solid x\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid x\n"
    )
    assert main(["necks", str(open_mesh)]) == 2


def _json_out(capsys, argv):
    import json

    code = main(argv)
    out = capsys.readouterr().out

    def reject(name):
        raise AssertionError(f"non-standard JSON constant {name}")

    doc = json.loads(out, parse_constant=reject)  # exactly one strict JSON document per invocation
    assert doc["schema_version"] == 1 and doc["tool"] == "fdmguard"
    assert doc["exit_code"] == code and doc["pass"] is (code == 0)
    assert doc["status"] == {0: "PASS", 1: "FAIL", 2: "ERROR"}[code]
    assert doc["check"] == argv[0]
    return code, doc


def test_json_stability_multi_mesh_is_one_document(meshes, capsys):
    code, d = _json_out(
        capsys, ["stability", str(meshes / "post_on_edge.stl"), str(meshes / "post_face_down.stl"), "--json"]
    )
    assert code == 1 and len(d["results"]) == 2
    edge, face = d["results"]
    assert edge["pass"] is False and edge["failures"] and edge["status"] == "FAIL"
    assert face["pass"] is True and face["first_layer_contact"] > 100


def test_json_holes(meshes, capsys):
    code, d = _json_out(
        capsys, ["holes", "--pin", "1.75", "--fit", "slip", str(meshes / "pin_block_d1.90.stl"), "--json"]
    )
    assert code == 1 and d["results"][0]["status"] == "FAIL"
    code, d = _json_out(
        capsys, ["holes", "--pin", "1.75", "--fit", "slip", str(meshes / "pin_block_d2.10.stl"), "--json"]
    )
    assert code == 0 and d["results"][0]["holes"] and d["results"][0]["holes"][0]["ok"] is True
    code, d = _json_out(capsys, ["holes", "--pin", "1.75", "--fit", "slip", "--json"])
    assert code == 0 and d["results"] == [] and abs(d["recommended"]["slip"] - 2.1) < 1e-9


def test_json_holes_nothing_checked_is_not_pass(meshes, capsys):
    code, d = _json_out(capsys, ["holes", "--pin", "1.75", "--up", "x", str(meshes / "pin_block_d2.10.stl"), "--json"])
    assert code == 1 and d["results"][0]["status"] == "NOTHING_CHECKED"


def test_json_necks_and_strips(meshes, capsys):
    code, d = _json_out(
        capsys, ["necks", str(meshes / "split_neck_0.5x0.9.stl"), str(meshes / "split_neck_1.6x2.0.stl"), "--json"]
    )
    assert code == 1 and [r["status"] for r in d["results"]] == ["NECK", "PASS"]
    code, d = _json_out(capsys, ["strips", str(meshes / "plate_strips_1.7_1.2.stl"), "--json"])
    assert code == 1 and d["results"][0]["thin_fraction"] > 0
    code, d = _json_out(capsys, ["strips", str(meshes / "plate_strips_2.4.stl"), "--json"])
    assert code == 0 and d["results"][0]["pass"] is True


def test_json_insertion(meshes, capsys):
    argv = ["insertion", str(meshes / "insert_rim.stl"), str(meshes / "socket_seated_only.stl"), "--direction=-z"]
    code, d = _json_out(capsys, [*argv, "--json"])
    r = d["results"][0]
    assert code == 1 and r["seated_only_pass"] is True and r["pass"] is False and r["moving"] == "insert_rim.stl"


def test_json_bad_input_is_error_document(tmp_path, capsys):
    code, d = _json_out(capsys, ["stability", str(tmp_path / "missing.stl"), "--json"])
    assert code == 2 and d["error"] and d["results"] == []


def test_json_tradeoff(meshes, tmp_path, capsys):
    import shutil
    from pathlib import Path

    # The example YAML points at out/*.stl next to it; build that layout from the synthetic meshes.
    src = Path(__file__).resolve().parents[1] / "examples" / "tradeoff_block.yaml"
    yaml_path = tmp_path / "tradeoff_block.yaml"
    shutil.copy(src, yaml_path)
    shutil.copytree(meshes, tmp_path / "out")
    code, d = _json_out(capsys, ["tradeoff", str(yaml_path), "--json"])
    assert code == 0 and d["recommended"] == "original"
    status = {o["name"]: o["status"] for o in d["results"]}
    assert status["diagonal, min support"] == "FAIL"
    assert status["split + keel, swept pocket"] == "UNVERIFIED"


def test_bundled_skill_matches_repo_copy():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    bundled = (root / "src" / "fdmguard" / "skill" / "SKILL.md").read_text(encoding="utf-8")
    assert bundled == (root / "skills" / "fdmguard" / "SKILL.md").read_text(encoding="utf-8"), (
        "skills/fdmguard/SKILL.md and src/fdmguard/skill/SKILL.md must be identical"
    )


def test_skill_install(tmp_path, capsys):
    assert main(["skill", "--install", str(tmp_path)]) == 0
    target = tmp_path / "fdmguard" / "SKILL.md"
    assert target.read_text(encoding="utf-8").startswith("---\nname: fdmguard")
    target.write_text("edited")
    assert main(["skill", "--install", str(tmp_path)]) == 2  # refuses to overwrite a different file
    assert main(["skill", "--install", str(tmp_path), "--force"]) == 0
    capsys.readouterr()
    assert main(["skill"]) == 0 and "fdmguard" in capsys.readouterr().out


def test_strict_json_replaces_non_finite():
    import numpy as np

    from fdmguard.cli import _strict

    v = _strict({"a": float("inf"), "b": [float("nan"), np.float64(1.5), np.bool_(True)], 0.1: (1, 2)})
    assert v == {"a": None, "b": [None, 1.5, True], "0.1": [1, 2]}
