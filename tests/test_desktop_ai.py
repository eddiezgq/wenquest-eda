# -*- coding: utf-8 -*-
"""E5 第 4 步：AI 接口。不联网、不用真密钥：两家的回答都由替身给。"""

import copy
import io
import json
import os
import stat
import sys
import time
import urllib.error

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "desktop")]

import exam  # noqa: E402
from mcp_server.tools import ToolInputError  # noqa: E402
from wq_desktop import ai, core  # noqa: E402

from wqeda import parts  # noqa: E402
from wqeda.ai import loop  # noqa: E402

KEY = "test-key-not-real-0123456789"
with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as _f:
    CASES = yaml.safe_load(_f)["cases"]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for m in ai.MODELS.values():
        monkeypatch.delenv(m["key"], raising=False)
    monkeypatch.setenv("WQEDA_AI_REGION", "intl")


@pytest.fixture
def keys(tmp_path):
    k = ai.Keys(tmp_path)
    k.put("claude", KEY)
    return k


def claude_says(*plans, n_in=8000, n_out=2000, stop="tool_use"):
    content = [{"type": "thinking", "thinking": ""}] + [
        {"type": "tool_use", "name": "submit_plan", "input": p} for p in plans
    ]
    return {"content": content, "stop_reason": stop, "usage": {"input_tokens": n_in, "output_tokens": n_out}}


def deepseek_says(arguments):
    call = {"function": {"name": "submit_plan", "arguments": arguments}}
    return {"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50}}  # fmt: skip


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(KEY.encode()))


def test_region_picks_the_service(keys, monkeypatch):
    keys.put("deepseek", KEY)
    assert keys.order() == ["claude", "deepseek"]
    monkeypatch.setenv("WQEDA_AI_REGION", "cn")
    assert keys.order() == ["deepseek", "claude"]
    keys.put("deepseek", "")
    assert keys.order() == ["claude"]
    assert ai.region({"TZ": "Asia/Shanghai"}) == "cn" and ai.region({}) == "intl"


def test_key_stays_private(keys, tmp_path):
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(keys.path).st_mode) == 0o600
    for bad in ("短", "a b c d e f g h i j k l m", "中文中文中文中文中文中文中文中文中文中文中文"):
        with pytest.raises(ai.AiError, match="不像"):
            keys.put("claude", bad)
    c = core.Core(tmp_path)
    assert c.ai_state()["use"] == "claude" and KEY not in json.dumps(c.ai_state())
    assert KEY not in json.dumps(c.ai_key("deepseek", KEY))
    m = ai.Model(keys, post=lambda *a: (_ for _ in ()).throw(http(401)))
    with pytest.raises(ai.AiError) as e:
        m("x", {}, None)
    assert "密钥不对" in str(e.value) and KEY not in str(e.value)


def test_request_obeys_the_current_api(keys):
    seen = []

    def post(url, headers, body):
        seen.append((url, headers, body))
        return claude_says({"spec": [], "blocks": []})

    ai.Model(keys, post=post)("需求在这", {"spec": []}, None)
    url, headers, body = seen[0]
    assert url.startswith("https://api.anthropic.com/") and headers["x-api-key"] == KEY
    assert not {"tool_choice", "temperature", "top_p", "thinking"} & set(body)  # 5.6 系列设了就报错
    assert "需求在这" in body["messages"][0]["content"] and KEY not in json.dumps(body)


def test_the_other_service_steps_in(keys):
    keys.put("deepseek", KEY)

    def post(url, headers, body):
        if "anthropic" in url:
            raise http(529)
        return deepseek_says('{"spec": [], "blocks": []}')

    m = ai.Model(keys, post=post)
    assert m("x", {}, None) == {"spec": [], "blocks": []} and m.by() == ai.MODELS["deepseek"]["model"]
    with pytest.raises(ai.AiError, match="claude 返回 529"):
        ai.Model(keys, only="claude", post=post)("x", {}, None)


@pytest.mark.parametrize(
    "reply",
    [
        claude_says(),
        claude_says({"spec": []}, {"spec": []}),
        claude_says({"spec": []}, stop="max_tokens"),
        deepseek_says("{坏的"),
    ],
)
def test_half_an_answer_is_no_answer(keys, reply):
    keys.put("deepseek", KEY)
    m = ai.Model(keys, only="deepseek" if "choices" in reply else "claude", post=lambda *a: copy.deepcopy(reply))
    assert m("x", {}, None) is None


def test_money_stops_at_the_limit(keys):
    n = []

    def post(*a):
        n.append(1)
        return claude_says({"spec": [], "blocks": []}, n_in=100_000, n_out=16_000)  # 一次 0.36 美元

    m = ai.Model(keys, budget_usd=1.0, post=post)
    with pytest.raises(ai.OverBudget, match="上限"):
        for _ in range(10):
            m("x" * 100_000, {}, None)
    assert m.spent <= 1.0 and len(n) == 2 and m.spent == pytest.approx(2 * 0.36)  # 第三次按最多估会超，不调


def _replay(cases):
    """替身：照需求找到录好的回答，按反馈轮次给"""

    def post(url, headers, body):
        text = body["messages"][0]["content"]
        c = next(c for c in cases if "\n" + c["requirement"] + "\n</需求>" in text)
        return claude_says(c["answers"][min(len(c["answers"]) - 1, int("上一轮交的单子" in text))])

    return post


def test_the_whole_design_through_the_service(keys, tmp_path):
    c = core.Core(tmp_path)
    with pytest.raises(ToolInputError, match="先写"):
        c.ai_design("  ")
    job = c.ai_design(CASES[5]["requirement"], ai.Model(keys, post=_replay(CASES)))  # 要改一轮的那条
    while job["state"] == "running":
        time.sleep(0.05)
    assert job["state"] == "done", job["error"]
    got = c.design(job["result"]["id"])
    assert (
        got["status"] == "ready"
        and got["by"] == "claude-sonnet-5-6"
        and len(got["rounds"]) == 2
        and job["result"]["usd"] > 0
    )
    c.keys.put("claude", "")
    with pytest.raises(ToolInputError, match="还没填"):
        c.ai_design("24 V 的板子")


def test_the_exam_tells_the_truth(keys):
    args = (loop.load_houses(ROOT), parts.Devices.load(), CASES)
    m = ai.Model(keys, budget_usd=10, post=_replay(CASES))
    rows, recs = exam.exam(m, 2, *args)
    assert len(rows) == 12 and all(r["ok"] for r in rows) and len(recs) == 12
    assert "应跑 12 遍，跑完 12 遍，结局对的 12 遍" in exam.text(rows, m, 12)
    # 编数的模型：一条都进不去，成绩单写明退回了什么
    lie = {"spec": [{"key": "vin_v", "value": 12, "quote": "12 V 供电"}], "blocks": [{"type": "wifi", "count": 1}]}
    m = ai.Model(keys, budget_usd=10, post=lambda *a: claude_says(lie))
    rows, recs = exam.exam(m, 1, *args)
    assert [r["got"] for r in rows if r["case"] == "remote-io"] == ["stuck"] and all(
        r["design"] is None for r in recs.values()
    )
    assert "没有这种功能块" in exam.text(rows, m, 6)
    # 钱不够：停下，并写明没跑完
    m = ai.Model(keys, budget_usd=0.3, post=lambda *a: claude_says(lie, n_out=9000))
    rows, _ = exam.exam(m, 1, *args)
    assert (
        "没跑完" in rows[-1]["error"] and m.spent <= 0.3 and "跑完 {} 遍".format(len(rows) - 1) in exam.text(rows, m, 6)
    )


def test_an_extra_wrapper_is_taken_off():
    """deepseek-v4-pro 有时交 {"plan": {单子}}，以前当成一种块都没放"""
    plan = {"spec": [], "blocks": [{"type": "can", "count": 1}]}
    assert ai._bare({"plan": plan}) == plan and ai._bare(plan) == plan
    for odd in ({"plan": {"note": "x"}}, {"a": plan, "b": 1}, {"plan": [plan]}, None, []):
        assert ai._bare(odd) == odd
