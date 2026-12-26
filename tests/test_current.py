# -*- coding: utf-8 -*-
"""E6 第 1 步：铺铜细脖子（C2）、输入口带负载（N3）、板温的待核对、只提问的回答。"""

import copy
import os
from types import SimpleNamespace as S

import numpy as np
import pytest
from shapely.geometry import Point, box
from shapely.ops import unary_union

from wqeda import model_io, parts
from wqeda.ai import loop
from wqeda.checks import current, netlist, process
from wqeda.schema import design as D
from wqeda.thermal import board as tb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AMPS = 8.5  # 外层 2 oz、温升 20 ℃ 要 1.89 mm


def f(kind, geom, layer="F", ref="", pad="", width=0.0):
    return S(layer=layer, geom=geom, kind=kind, net="N", ref=ref, pad=pad, width=width)


def pads():
    return [f("pad", box(0, 0, 1, 10), ref="A", pad="1"), f("pad", box(29, 0, 30, 10), ref="B", pad="1")]


def dumbbell(neck, layer="F"):
    """两大块铜，中间 10 mm 长、neck 宽的一条"""
    g = unary_union([box(0, 0, 10, 10), box(20, 0, 30, 10), box(9, 5 - neck / 2, 21, 5 + neck / 2)])
    return f("zone", g, layer)


def check(*feats, layers=2):
    b = S(features=[*pads(), *feats], has_nets=True, copper_layers=layers)
    x = {
        "high_current": {"N": AMPS},
        "power_pads": {"N": [("A", "1"), ("B", "1")]},
        "stackup": {"outer_oz": 2.0, "inner_oz": 1.0},
        "rules": {"trace_dt_c": 20.0},
        "layers": layers,
    }
    return process.c1_current(b, x), process.c2_neck(b, x)


@pytest.mark.parametrize("neck", [1.0, 2.0, 3.0])
def test_the_width_found_is_the_width_drawn(neck):
    b = S(features=[*pads(), dumbbell(neck)])
    got = current.neck(b, "N", [("A", "1"), ("B", "1")], ["F"], [2.0], [0.07])
    assert got[0]["width_mm"] == pytest.approx(neck, rel=0.03)
    assert got[0]["use"] == pytest.approx(2.0 / neck, rel=0.03)
    assert 8.5 <= got[0]["at"][0] <= 21.5


def test_a_strip_carries_what_the_formula_says():
    """一条 2 mm 宽、30 mm 长的铜：电流处处一样，总电导 = 厚 × 宽 ÷ 长"""
    n, src, snk = 30, np.zeros(30, bool), np.zeros(30, bool)
    src[0] = snk[-1] = True
    e = [(np.arange(n - 1), np.arange(1, n), np.full(n - 1, 0.07 * 2.0), 2)]
    v = current.solve(n, e, src, snk)
    assert np.allclose(v, np.linspace(1, 0, n), atol=1e-6)


def test_a_neck_in_a_pour_is_caught_where_c1_is_blind():
    c1, c2 = check(dumbbell(1.0))
    assert c1["status"] == "pass"  # 只看走线，铺铜当够宽
    assert c2["status"] == "fail" and "最窄处合起来约 1.0" in c2["detail"] and "1.89" in c2["detail"]
    assert check(dumbbell(2.5))[1]["status"] == "pass"


def test_two_narrow_ways_side_by_side_are_enough():
    """一块铜中间开了个大孔，两边各剩 1.2 mm：单看哪边都不够，合起来 2.4 mm 够"""
    g = box(0, 0, 30, 10).difference(box(12, 1.2, 18, 8.8))
    assert check(f("zone", g))[1]["status"] == "pass"
    g = box(0, 0, 30, 10).difference(box(12, 0.6, 18, 9.4))  # 合起来只有 1.2 mm
    r = check(f("zone", g))[1]
    assert r["status"] == "fail" and "约 1.2" in r["detail"]


def test_small_holes_do_not_make_a_false_alarm():
    g = box(0, 0, 30, 10).difference(
        unary_union([Point(x, y).buffer(0.4) for x in range(4, 27, 2) for y in range(1, 10, 2)])
    )
    assert check(f("zone", g))[1]["status"] == "pass"


def test_no_copper_between_the_pads_is_not_a_pass():
    r = check(f("zone", box(0, 0, 10, 10)), f("zone", box(20, 0, 30, 10)))[1]
    assert r["status"] == "unknown" and "算不出来" in r["detail"]


@pytest.mark.parametrize("name", ["mc-comm", "drv-joint", "ctrl-ls"])
def test_the_real_boards_have_no_necks(name):
    x = D.expand(D.load_design(os.path.join(ROOT, "designs", name, "design.yaml")))
    b = model_io.load(os.path.join(ROOT, "designs", name, "report", "board-model.json.gz"))
    r = process.c2_neck(b, x)
    assert (r["status"], r["detail"]) == ("pass", "")


# ------------------------------------------------------------------ 输入口带负载


def mc():
    return D.load_design(os.path.join(ROOT, "designs", "mc-comm", "design.yaml"))


def n3(doc):
    return next((r for r in netlist.run(doc, D.expand(doc)) if r["key"] == "N3"), None)


def test_load_on_its_own_terminal_does_not_touch_the_fuse():
    r = n3(mc())
    assert r["status"] == "pass" and "不经过" in r["detail"]


def test_load_fed_through_the_input_needs_a_bigger_fuse():
    doc = mc()
    us = {u["id"]: u for b in doc["blocks"] for u in b["units"]}
    us["dio_out_low"]["ports"]["VLOAD"] = "+24V"
    r = netlist.n3_load(doc, None)
    assert r["status"] == "fail" and "保险丝 1A" in r["detail"] and "4.3" not in r["detail"].split("要 ")[0]
    assert "要 5.375 A" in r["detail"] and "防反接二极管" in r["detail"]
    us["dc_input"]["params"].update(fuse="6A", d_reverse="60V 6A")
    assert netlist.n3_load(doc, None)["status"] == "pass"
    del doc["spec"]["i_in_a"]
    assert netlist.n3_load(doc, None)["status"] == "unknown"


def test_boards_without_outputs_do_not_get_the_row():
    doc = D.load_design(os.path.join(ROOT, "designs", "drv-joint", "design.yaml"))
    assert netlist.n3_load(doc, None) is None


# ------------------------------------------------------------------ 板温用到没核对的数据


def test_heat_from_unchecked_data_is_marked():
    doc = D.load_design(os.path.join(ROOT, "designs", "ctrl-ls", "design.yaml"))
    dev = parts.Devices.load()
    items = ["act.p_fet", "servo.p_pk", "pfc.p_shunt"]
    got = tb.unchecked(doc, dev, items)
    assert got["act.p_fet"] == [("BSC040N08NS5", "rds_on_max")]
    assert "pfc.p_shunt" not in got  # 只由设计取值算出来
    fixed = copy.deepcopy(dev)
    fixed.entries["BSC040N08NS5"]["params"]["rds_on_max"]["checked"] = True
    assert "act.p_fet" not in tb.unchecked(doc, fixed, items)


# ------------------------------------------------------------------ 只提问的回答


def test_only_questions_goes_straight_to_the_person():
    houses, dev = loop.load_houses(ROOT), parts.Devices.load()
    ask = {"spec": [], "blocks": [], "questions": ["母线多少伏？"]}
    rec = loop.run("做个电机驱动。", lambda *_: ask, houses, dev)
    assert rec["status"] == "ask" and len(rec["rounds"]) == 1 and rec["questions"] == ["母线多少伏？"]
    assert "母线多少伏" in loop.summary(rec)
    silent = loop.run("做个电机驱动。", lambda *_: {"spec": [], "blocks": []}, houses, dev)
    assert silent["status"] == "stuck"  # 既不选块也不提问，还是退回
