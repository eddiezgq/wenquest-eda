# -*- coding: utf-8 -*-
"""E4 第 5 步：替身客户端经 MCP 把五条需求走一遍；不联网、不调真模型。"""

import asyncio
import json
import os

import pytest
import yaml

from mcp_server import tools

fastmcp = pytest.importorskip("fastmcp")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as _f:
    CASES = {c["key"]: c for c in yaml.safe_load(_f)["cases"]}


def _talk(work, script):
    from mcp_server.server import create_server

    async def go():
        async with fastmcp.Client(create_server(str(work))) as c:
            return await script(c)

    return asyncio.run(go())


@pytest.mark.parametrize("key", list(CASES))
def test_a_client_walks_every_requirement(key, tmp_path):
    case = CASES[key]

    async def script(c):
        first = (
            await c.call_tool("start_design", {"requirement": case["requirement"], "name": key, "client": "替身"})
        ).data
        got = None
        for a in case["answers"]:
            got = (await c.call_tool("submit_answer", {"design_id": first["design_id"], "answer": a})).data
        text = (await c.call_tool("get_summary", {"design_id": key})).data
        try:
            doc = (await c.call_tool("get_design", {"design_id": key})).data
        except fastmcp.exceptions.ToolError as e:
            doc = str(e)
        return got, text, doc

    got, text, doc = _talk(tmp_path, script)
    assert got["status"] == case["want"] and "MCP 客户端 替身" in text
    if case["want"] == "ready":
        assert yaml.safe_load(doc)["format"].startswith("wqeda.design/") and "未经硬件验证" in doc
    else:
        assert "还不能用" in doc


def test_there_is_no_tool_to_approve(tmp_path):
    async def script(c):
        return [t.name for t in await c.list_tools()]

    names = _talk(tmp_path, script)
    assert len(names) == 7 and not [n for n in names if "confirm" in n or "approve" in n]


def test_bad_calls_say_what_is_wrong(tmp_path):
    d = tools.Desk(tmp_path)
    for name in ("../x", "a/b", "", "中文"):
        with pytest.raises(tools.ToolInputError, match="名字"):
            d.start_design("24 V 的板子", name, "x")
    with pytest.raises(tools.ToolInputError, match="没有这次设计"):
        d.submit_answer("nope", {})
    with pytest.raises(tools.ToolInputError, match="没有这种功能块"):
        d.explain_block("wifi")
    c = CASES["remote-io"]
    d.start_design(c["requirement"], "R1", "x")
    with pytest.raises(tools.ToolInputError, match="已经有了"):
        d.start_design(c["requirement"], "r1", "x")
    with pytest.raises(tools.ToolInputError, match="没法试型号"):
        d.list_candidates("r1", "rs485", "xcvr")
    for _ in range(3):
        got = d.submit_answer("r1", {"blocks": []})
    assert got["status"] == "stuck" and got["rounds_left"] == 0
    with pytest.raises(tools.ToolInputError, match="已经结束"):
        d.submit_answer("r1", c["answers"][0])
    assert os.listdir(tmp_path) == []  # 没出板子就不写文件


def test_catalog_travels_as_plain_json(tmp_path):
    got = tools.Desk(tmp_path).start_design("24 V 的板子", "T", "x")
    assert {b["type"] for b in got["catalog"]["blocks"]} >= {"rs485", "can"} and json.dumps(got, ensure_ascii=False)
    # 目录里不告诉 AI 现有规格的缺省值，免得照抄
    assert all("default" not in s for s in got["catalog"]["spec"])
