# -*- coding: utf-8 -*-
"""ADR-0013。两条都是 12-26 新题真考里错过的：修之前红，修之后绿。"""

import os

import pytest
from conftest import DESIGNS

from wqeda import i18n, parts
from wqeda.ai import loop, plan

ROOT = os.path.dirname(DESIGNS)
REQ = "传送带控制板，12 V 供电，4 路数字输入，CAN 通信。柜子里只有一个 24 V 电源，板子就接它。"
CLASH = {"what": "供电电压", "quotes": ["12 V 供电", "只有一个 24 V 电源"], "ask": "接 12 V 还是 24 V？"}


@pytest.fixture(scope="module")
def world():
    return loop.load_houses(ROOT), parts.Devices.load()


def answer(blocks=("dc_input", "buck", "ldo", "mcu_core"), **more):
    di = {"type": "dio_in24", "count": 1, "quote": "4 路数字输入",
          "params": [{"key": "channels", "value": ["1", "2", "3", "4"], "quote": "4 路数字输入"}]}  # fmt: skip
    return {
        "spec": [{"key": "vin_v", "value": 24, "quote": "24 V 电源"}],
        "blocks": [{"type": t, "count": 1, "why": "配套"} for t in blocks]
        + [di, {"type": "can", "count": 1, "quote": "CAN"}],
        **more,
    }


def test_a_seen_contradiction_stops_the_design(world):
    rec = loop.run(REQ, lambda *_: answer(conflicts=[CLASH]), *world)
    assert rec["status"] == "ask" and rec["design"] is None and len(rec["rounds"]) == 1
    assert rec["conflicts"] == [CLASH]
    assert "12 V 供电" in loop.summary(rec) and "接 12 V 还是 24 V？" in loop.summary(rec)
    # 小事照旧用 questions，不挡路
    assert loop.run(REQ, lambda *_: answer(questions=["要不要隔离？"]), *world)["status"] == "ready"


@pytest.mark.parametrize(
    "bad, said",
    [
        ({"quotes": ["12 V 供电", "36 V 电源"]}, "不在需求里"),
        ({"quotes": ["12 V 供电", "12 V 供电"]}, "两句话"),
        ({"quotes": "12 V 供电"}, "两句话"),
        ({"ask": ""}, "要人定什么"),
    ],
)
def test_a_made_up_contradiction_is_sent_back(world, bad, said):
    rep = plan.check(answer(conflicts=[{**CLASH, **bad}]), REQ, *world)
    assert rep["status"] == "rejected" and rep["conflicts"] == []
    assert any(said in r["reason"] for r in rep["rejected"])


def test_what_cannot_be_done_comes_first_but_the_clash_is_kept(world):
    req = REQ + "还要一个以太网口。"
    rep = plan.check(answer(conflicts=[CLASH]), req, *world)
    assert rep["status"] == "cannot" and rep["conflicts"] == [CLASH]


def test_the_catalog_names_real_rails(world):
    cat = {b["type"]: b for b in plan.catalog(*world)["blocks"]}
    assert cat["buck"]["gives"] == ["+5V"] and cat["buck"]["needs"] == ["输入电压"]
    assert cat["ldo"]["gives"] == ["+3V3"] and cat["ldo"]["needs"] == ["+5V"]
    assert cat["aux_supply"]["gives"] == ["+12V", "+5V", "+3V3"]
    assert not any(n in ("VOUT", "VIN") for b in cat.values() for n in b["gives"] + b["needs"])


def test_a_missing_supply_names_the_block_to_add(world):
    seen = []

    def model(req, cat, feedback):
        seen.append(feedback)
        return answer(("dc_input", "buck", "mcu_core")) if feedback is None else answer()

    rec = loop.run(REQ, model, *world)
    said = " ".join(seen[1]["problems"])
    assert "+3V3 没有谁供" in said and "ldo（线性稳压，要 +5V）" in said and "flyback_aux" not in said
    assert rec["status"] == "ready" and len(rec["rounds"]) == 2
    assert all(not i18n.CJK.search(i18n.en(p)) for p in seen[1]["problems"])


def test_catalog_says_what_comes_from_outside_the_board(world):
    """ADR-0014：母线从端子进来。以前写成“要 VBUS”，DeepSeek 就去找市电的升压校正块来供"""
    cat = {b["type"]: b for b in plan.catalog(*world)["blocks"]}
    assert cat["bus_input"]["external"] == ["VBUS"]
    assert "VBUS" in cat["bus_input"]["gives"] and "VBUS" not in cat["bus_input"]["needs"]
    assert cat["dio_out_low"]["external"] == ["VLOAD"] and cat["dio_out_low"]["needs"] == []
    # 不接市电的块，要的每一路都有另一种不接市电的块供，或从板外进来
    low = [b for b in cat.values() if not b.get("mains_only")]
    given = {n for b in low for n in b["gives"]}
    left = {b["type"]: set(b["needs"]) - given for b in low}
    assert {t: n for t, n in left.items() if n} == {"solenoid_drive": {"+24V", "+15V"}, "stepper": {"+24V"}}
    assert cat["pfc_boost"]["mains_only"] and "mains_only" not in cat["bus_input"]


def test_three_bridges_are_sent_back_with_the_real_reason(world):
    req = "24 V 直流母线的电机驱动板，额定相电流 4 A。"
    ans = {"spec": [], "blocks": [{"type": "half_bridge", "count": 3, "why": "三相"}]}
    bad = plan.check(ans, req, *world)["rejected"]
    assert [b["key"] for b in bad] == ["half_bridge"] and "没写个数就放 1 块" in bad[0]["reason"]
