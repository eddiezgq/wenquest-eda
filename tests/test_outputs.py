# -*- coding: utf-8 -*-
"""ADR-0021：需求写了几路电源输出，AI 少放一路要退回。修之前这些单子都是“没有不通过”。"""

import copy
import os

import pytest
import yaml
from conftest import EDA

from wqeda import parts
from wqeda.ai import loop, outputs, plan


def _cases(name):
    with open(os.path.join(EDA, "examples", "ai-design", name + ".yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)["cases"]


@pytest.fixture(scope="module")
def world():
    return loop.load_houses(EDA), parts.Devices.load()


@pytest.mark.parametrize("text, total, each, pairs", [
    ("24 V 进，三路输出：12 V 0.3 A、5 V 0.5 A", 3, {}, [(12, 0.3), (5, 0.5)]),
    ("24 V 进，出三路：12 V 0.4 A", 3, {}, [(12, 0.4)]),
    ("24 V 进，输出 3 路，每路 5 V", 3, {}, []),
    ("两路 5 V 给扫码头，每路 0.2 A；一路 3.3 V", 0, {5: 2, 3.3: 1}, []),
    ("一路 5 V 0.2 A 给甲，一路 5 V 0.2 A 给乙", 0, {5: 2}, [(5, 0.2), (5, 0.2)]),
    ("5 V 两路，3.3 V 一路", 0, {5: 2, 3.3: 1}, []),
    ("24 V 三路输出电源板", 3, {}, []),
    ("两路 24 V 输入互为备份，一路 5 V 输出", 0, {5: 1}, []),
    ("24 V 2 A 进线，5V/0.4A 输出", 0, {}, [(5, 0.4)]),
    ("Two outputs, 24 V at 0.2 A and 5 V at 0.3 A.", 2, {}, [(24, 0.2), (5, 0.3)]),
    ("Two 5 V outputs and one 12 V output", 0, {5: 2, 12: 1}, []),
    ("电源板，24 V 进，5 V 要供好几台", 0, {}, []),
])  # fmt: skip
def test_what_the_requirement_says(text, total, each, pairs):
    t, e, p = outputs.said(plan._norm(text))
    assert (t, e, [q[:2] for q in p]) == (total, each, pairs)


def _run(case, world, change):
    a = copy.deepcopy(case["answers"][0])
    change([b for b in a["blocks"] if b["type"] == "dc_output"], a)
    return plan.check(a, case["requirement"], *world)


def test_one_of_two_equal_outputs_left_out(world):
    case = _cases("exam5")[0]  # 两路 5 V、一路 3.3 V
    rep = _run(case, world, lambda outs, a: outs[0].update(count=1))
    assert rep["status"] == "rejected"
    assert [b["reason"] for b in rep["rejected"]] == ["需求写了 2 路 5 V，只放了 1 路"]


@pytest.mark.parametrize("n", [0, 1, 2])
def test_any_of_three_outputs_left_out(world, n):
    case = _cases("exam6")[0]
    rep = _run(case, world, lambda outs, a: a["blocks"].remove(outs[n]))
    why = "；".join(b["reason"] for b in rep["rejected"])
    assert rep["status"] == "rejected" and "需求写了 3 路电源输出，只放了 2 路" in why and "没有对应的电源输出" in why


def test_a_wrong_pairing_is_caught(world):
    """两路的电流对调：每个数都引用得到，配错了"""

    def swap(outs, a):
        x, y = outs[0]["params"][1], outs[1]["params"][1]
        x["value"], y["value"], x["quote"], y["quote"] = y["value"], x["value"], y["quote"], x["quote"]

    assert _run(_cases("exam6")[0], world, swap)["status"] == "rejected"


def test_right_answers_still_pass(world):
    want = {"ready": "ok", "ask": "ask", "cannot": "cannot"}
    for case in [*_cases("power"), *_cases("exam5"), *_cases("exam6")]:
        assert plan.check(case["answers"][0], case["requirement"], *world)["status"] == want[case["want"]], case["key"]
