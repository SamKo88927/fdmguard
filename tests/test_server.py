"""MCP server: tools return the same documents as the CLI's --json."""

from __future__ import annotations

import json

import anyio
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from fdmguard import __version__
from fdmguard import synthetic as s
from fdmguard.geometry import save_mesh
from fdmguard.server import mcp

TOOLS = {"check_insertion", "check_necks", "check_strips", "check_holes", "check_stability", "tradeoff", "guide"}


@pytest.fixture(scope="module")
def meshes(tmp_path_factory):
    d = tmp_path_factory.mktemp("meshes")
    for name, solid in s.all_examples().items():
        save_mesh(solid, d / f"{name}.stl")
    return d


def call(name: str, args: dict | None = None):
    async def go():
        async with create_connected_server_and_client_session(mcp._mcp_server) as client:
            init = await client.initialize()
            listed = {t.name: t for t in (await client.list_tools()).tools}
            res = await client.call_tool(name, args or {}) if name else None
            return init, listed, res

    return anyio.run(go)


def doc_of(res) -> dict:
    assert not res.isError, res.content
    if res.structuredContent is not None:
        doc = res.structuredContent.get("result", res.structuredContent)
    else:
        doc = json.loads(res.content[0].text)
    assert doc["schema_version"] == 1 and doc["tool"] == "fdmguard"
    return doc


def test_tools_listed_read_only_and_version():
    init, listed, _ = call("")
    assert init.serverInfo.version == __version__
    assert "function" in (init.instructions or "").lower()
    assert set(listed) == TOOLS
    for t in listed.values():
        assert t.annotations and t.annotations.readOnlyHint is True and t.annotations.destructiveHint is False


def test_insertion_fail_is_a_result_not_an_error(meshes):
    _, _, res = call(
        "check_insertion",
        {"moving": str(meshes / "insert_rim.stl"), "fixed": [str(meshes / "socket_seated_only.stl")]},
    )
    d = doc_of(res)
    r = d["results"][0]
    assert d["status"] == "FAIL" and r["seated_only_pass"] is True and r["pass"] is False
    _, _, res = call(
        "check_insertion", {"moving": str(meshes / "insert_rim.stl"), "fixed": [str(meshes / "socket_swept.stl")]}
    )
    assert doc_of(res)["status"] == "PASS"


def test_stability_necks_strips_holes(meshes):
    d = doc_of(
        call("check_stability", {"meshes": [str(meshes / "post_on_edge.stl"), str(meshes / "post_face_down.stl")]})[2]
    )
    assert d["status"] == "FAIL" and [r["pass"] for r in d["results"]] == [False, True]
    d = doc_of(call("check_necks", {"meshes": [str(meshes / "split_neck_0.5x0.9.stl")]})[2])
    assert d["results"][0]["status"] == "NECK"
    d = doc_of(call("check_strips", {"meshes": [str(meshes / "plate_strips_2.4.stl")]})[2])
    assert d["status"] == "PASS"
    d = doc_of(call("check_holes", {"pin": 1.75, "fit": "slip"})[2])
    assert abs(d["recommended"]["slip"] - 2.1) < 1e-9
    d = doc_of(call("check_holes", {"pin": 1.75, "fit": "slip", "meshes": [str(meshes / "pin_block_d1.90.stl")]})[2])
    assert d["status"] == "FAIL"


def test_bad_input_is_error_document(tmp_path):
    d = doc_of(call("check_stability", {"meshes": [str(tmp_path / "missing.stl")]})[2])
    assert d["status"] == "ERROR" and d["exit_code"] == 2 and "not found" in d["error"]
    d = doc_of(call("check_stability", {"meshes": [str(tmp_path / "x.stl")], "up": "sideways"})[2])
    assert d["status"] == "ERROR"


def test_tradeoff_and_guide(meshes, tmp_path):
    import shutil
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "examples" / "tradeoff_block.yaml"
    shutil.copy(src, tmp_path / "t.yaml")
    shutil.copytree(meshes, tmp_path / "out")
    d = doc_of(call("tradeoff", {"options": str(tmp_path / "t.yaml")})[2])
    assert d["recommended"] == "original" and "| option |" in d["table"]
    res = call("guide")[2]
    assert not res.isError and "Function first" in res.content[0].text
