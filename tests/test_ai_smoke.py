# -*- coding: utf-8 -*-
"""每晚真 AI 冒烟的脚本：不联网，用假接口核对它报得对不对。"""

import json
import os
import sys

import pytest
from conftest import DESIGNS

ROOT = os.path.dirname(DESIGNS)
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "desktop")]
import ai_smoke  # noqa: E402
from wq_desktop import ai  # noqa: E402

GOOD = {
    "spec": [{"key": "vin_v", "value": 24, "quote": "24 V 供电"}],
    "blocks": [{"type": t, "count": 1, "why": "配套"} for t in ("dc_input", "buck", "ldo", "mcu_core")]
    + [
        {"type": "dio_in24", "count": 1, "quote": "4 路数字输入",
         "params": [{"key": "channels", "value": ["1", "2", "3", "4"], "quote": "4 路数字输入"}]},
        {"type": "dio_out_low", "count": 1, "quote": "2 路数字输出",
         "params": [{"key": "channels", "value": ["1", "2"], "quote": "2 路数字输出"},
                    {"key": "i_out_a", "value": 0.5, "quote": "每路 0.5 A"}]},
        {"type": "rs485", "count": 1, "quote": "RS-485"},
    ],
}  # fmt: skip


@pytest.fixture()
def run(monkeypatch, capsys):
    def go(post, key="sk-test-0123456789012345"):
        for k in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"):
            monkeypatch.delenv(k, raising=False)
        if key:
            monkeypatch.setenv("ANTHROPIC_API_KEY", key)
        real = ai.Model.__init__
        monkeypatch.setattr(ai.Model, "__init__", lambda s, keys, **k: real(s, keys, **k, post=post))
        code = ai_smoke.main()
        out = capsys.readouterr().out
        assert not key or key not in out
        return code, json.loads(out.strip().split("\n")[-1].removeprefix("AI_USAGE ")), out

    return go


def reply(answer):
    return lambda *_: {
        "content": [{"type": "tool_use", "input": answer}],
        "usage": {"input_tokens": 10000, "output_tokens": 1000},
        "stop_reason": "tool_use",
    }


def test_good_answer_passes_and_reports_the_cost(run):
    code, use, _ = run(reply(GOOD))
    assert code == 0 and use == {"product": "wenquest-eda", "calls": 1, "usd": 0.03}


def test_bad_answers_fail_after_two_calls(run):
    code, use, out = run(reply({"spec": [], "blocks": []}))
    assert code == 1 and use["calls"] == 2 and "没出设计" in out


def test_dead_interface_and_missing_key_fail(run):
    def dead(*_):
        raise OSError("x")

    code, use, out = run(dead)
    assert code == 1 and use["calls"] == 0 and "没调通" in out
    code, use, out = run(dead, key=None)
    assert code == 1 and use["calls"] == 0 and "没有 AI 密钥" in out
