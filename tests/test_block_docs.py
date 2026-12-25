# -*- coding: utf-8 -*-
"""功能块说明（wqeda/blocks/*.yaml）逐条对照代码：种类、名称、参数、端口、必接关系都要和生成器真做出来的一致。"""

import inspect
import os
import re
from collections import defaultdict

import pytest

from wqeda import blocks
from wqeda.blocks import docs
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = ["drv-joint", "ctrl-ls", "mc-comm"]


def _board(name):
    d = design.load_design(os.path.join(ROOT, "designs", name, "design.yaml"))
    page = {u["id"]: b["key"] for b in d["blocks"] for u in b.get("units") or []}
    return d, [u for b in d["blocks"] for u in b.get("units") or []], page


def _generator(t):
    many = [g for g, (_, need) in blocks.MULTI.items() if t in need]
    return t if t in blocks.GENERATORS else many[0] if many else None


def test_every_type_has_a_doc_that_matches_the_code():
    d = docs.load()
    assert set(d) == set(blocks.CALCULATORS) == set(blocks.NAMES)
    for t, x in d.items():
        assert (x["name"], x["name_en"]) == blocks.NAMES[t]
        assert x["provides"]["calculator"] is True
        assert x["provides"]["generator"] == _generator(t), t


def test_params_read_by_the_code_are_documented():
    """生成器、计算器里直接读的参数，说明里都要有；说明里写的，代码或板子上要真有"""
    both = {t: inspect.getsource(f) for t, f in blocks.CALCULATORS.items()}
    for t in both:
        g = _generator(t)
        if g in blocks.GENERATORS:
            both[t] += inspect.getsource(blocks.GENERATORS[g])
    used = defaultdict(set)
    for name in BOARDS:
        for u in _board(name)[1]:
            used[u["type"]] |= set(u["params"])
    for t, src in both.items():
        read = set(re.findall(r'(?:unit\["params"\]|\bp|\bprm|params)\["(\w+)"\]', src))
        known = set(docs.load()[t]["params"])
        assert used[t] <= known, t
        assert not {k for k in read if k in used[t]} - known, t
        text = src + "".join(inspect.getsource(m) for m in (blocks.common, blocks.drive))
        assert not {k for k in known if k not in used[t] and '"{}"'.format(k) not in text}, t


@pytest.mark.parametrize("name", BOARDS)
def test_ports_are_exactly_the_nets_shared_with_the_rest(name):
    d, units, page = _board(name)
    gen = blocks.generate(d)
    where = defaultdict(set)
    for q in gen:
        for n in q["pins"].values():
            where[n].add(q["block"])
    for q in d["circuit"].get("parts") or []:
        for n in q["pins"].values():
            where[n].add("手写")
    for key in {page[u["id"]] for u in units}:
        ports = {n for u in units if page[u["id"]] == key for n in u["ports"].values()}
        mine = {n for q in gen if q["block"] == key for n in q["pins"].values()}
        assert {n for n in mine if len(where[n]) > 1} <= ports, key  # 和别处相连的都声明了
        assert ports <= mine, key  # 声明了的都真有


@pytest.mark.parametrize("name", BOARDS)
def test_wiring_rules_hold_and_catch_a_swap(name):
    d, units, page = _board(name)
    parts = design.all_parts(d)
    n = 0
    for u in units:
        mine = [q for q in parts if q["block"] == page[u["id"]]]
        for w in docs.wiring(u, units):
            hit = docs.meets(w, mine)
            assert len(hit) >= w.get("count", 1), (u["id"], w)
            n += 1
            # 把满足它的器件全接错：这条必须不再成立
            wrong = [{**q, "pins": {k: "X_" + v for k, v in q["pins"].items()}} if q["ref"] in hit else q for q in mine]
            assert docs.meets(w, wrong) == []
            if w.get("polar"):
                back = [{**q, "pins": dict(zip(q["pins"], reversed(list(q["pins"].values())), strict=True))}
                        if q["ref"] in hit else q for q in mine]
                assert docs.meets(w, back) == [], w
    assert n > 20


def test_ports_follow_the_net_names_of_the_board():
    """端口接到别的网络名：必接关系跟着换"""
    _, units, _ = _board("drv-joint")
    u = next(x for x in units if x["type"] == "can")
    u["ports"]["CAN_TXD"] = "MCU_TX2"
    assert any(w.get("net") == "MCU_TX2" for w in docs.wiring(u, units))
