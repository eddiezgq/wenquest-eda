# -*- coding: utf-8 -*-
"""标准测试集 v1（tests/golden/cases.yaml）：正确、错误各 20 例。预期只有 Eddie 能改，这里只管怎么跑。"""

import copy
import dataclasses
import functools
import os

import pytest
import yaml
from shapely import affinity
from shapely.geometry import box

from wqeda import blocks, model_io, parts
from wqeda.checks import basic, layout, limits, netlist, process
from wqeda.model import Feature
from wqeda.schema import capability, design

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GOLDEN = os.path.join(HERE, "golden")
BOARDS = {
    "A": ("designs/drv-joint/design.yaml", "drv-joint"),
    "B": ("designs/drv-joint-b/variant.yaml", "drv-joint-b"),
    "LS": ("designs/ctrl-ls/design.yaml", "ctrl-ls"),
    "MC": ("designs/mc-comm/design.yaml", "mc-comm"),
    "PSU": ("examples/ai-design/out/psu-3/design.yaml", None),
    "24V": ("examples/drv-joint-24v/variant.yaml", None),
}
FACTORY = {"smt": "example-smt.yaml", "economy": "example-smt-economy.yaml"}
with open(os.path.join(GOLDEN, "cases.yaml"), encoding="utf-8") as _f:
    CASES = yaml.safe_load(_f)


@functools.lru_cache(maxsize=None)
def _board(name):
    return model_io.load(os.path.join(ROOT, "designs", name, "report", "board-model.json.gz"))


@functools.lru_cache(maxsize=1)
def _devices():
    dev = parts.Devices.load()
    test = parts.Devices.load(os.path.join(GOLDEN, "parts"))
    assert all(e["maker"] == "测试用" for e in test.entries.values()) and not set(test.entries) & set(dev.entries)
    dev.entries = {**dev.entries, **test.entries}
    return dev


class Bench:
    """一例的工作台：设计描述、展开的电路、板子模型、工艺能力表，各拿一份副本改"""

    def __init__(self, case):
        path, name = BOARDS[case["board"]]
        path = os.path.join(ROOT, path)
        if path.endswith("variant.yaml"):
            base, var = design.load_variant(path)
            self.doc, _ = design.apply_variant(base, var)
        else:
            self.doc = design.load_design(path)
        if case.get("only"):
            self._only(case["only"])
        for k, v in (case.get("change") or {}).items():
            if k in ("param", "params", "port"):
                getattr(self, k)(*v)
        self.x = {"parts": design.all_parts(self.doc)} if case.get("only") else design.expand(self.doc)
        self.board = copy.copy(_board(name)) if name else None
        self.cap = capability.load(os.path.join(ROOT, "examples", "factories", FACTORY[case.get("factory", "smt")]))
        for k, v in (case.get("change") or {}).items():
            if k not in ("param", "params", "port"):
                getattr(self, k)(*v if isinstance(v, list) else [v])

    def _only(self, types):
        d = self.doc
        for b in d["blocks"]:
            b["units"] = [u for u in b.get("units") or [] if u["type"] in types]
        d["blocks"] = [b for b in d["blocks"] if b["units"]]
        multi = [g for g, (_, need) in blocks.MULTI.items() if set(need) <= set(types)]
        d["circuit"].update(generate=[t for t in types if t in blocks.GENERATORS] + multi, parts=[])

    # ---- 改设计描述、电路
    def param(self, unit, key, value):
        u = next(u for b in self.doc["blocks"] for u in b["units"] if u["id"] == unit)
        assert key in u["params"]
        u["params"][key] = value

    def params(self, *changes):
        """一处改动要动几个参数时用"""
        for c in changes:
            self.param(*c)

    def port(self, unit, key, net):
        """单元的一个口改接到别的网络，电路跟着重新生成"""
        u = next(u for b in self.doc["blocks"] for u in b["units"] if u["id"] == unit)
        assert key in u["ports"]
        u["ports"][key] = net

    def _part(self, ref):
        return next(q for q in self.x["parts"] if q["ref"] == ref)

    def pins(self, changes):
        for ref, m in changes.items():
            q = self._part(ref)
            assert set(m) <= set(q["pins"])
            q["pins"] = {**q["pins"], **m}

    def drop(self, a, b):
        """去掉跨在两个网络之间的电阻"""
        n = len(self.x["parts"])
        gone = lambda q: q["ref"][0] == "R" and set(q["pins"].values()) == {a, b}  # noqa: E731
        self.x["parts"] = [q for q in self.x["parts"] if not gone(q)]
        assert len(self.x["parts"]) == n - 1

    def item(self, ref, value):
        self._part(ref)["item"] = value

    def stackup(self, key, value):
        self.x["stackup"] = {**self.x["stackup"], key: value}

    def factory(self, key, value):
        self.cap["pcb"][key] = value

    # ---- 改板子
    def layers(self, n):
        self.board.copper_layers = n

    def no_bom(self, _):
        self.board.bom = []

    def move(self, ref, dx, dy):
        b = self.board
        shift = lambda g: affinity.translate(g, dx, dy)  # noqa: E731
        assert any(f.ref == ref for f in b.features)
        b.features = [dataclasses.replace(f, geom=shift(f.geom)) if f.ref == ref else f for f in b.features]
        if ref in b.courtyards:
            side, g = b.courtyards[ref]
            b.courtyards = {**b.courtyards, ref: (side, shift(g))}

    def move_to(self, ref, target, dx, dy):
        a, b = (self.board.courtyards[r][1].centroid for r in (ref, target))
        self.move(ref, b.x - a.x + dx, b.y - a.y + dy)

    def _beside(self, ref, pad, gap, kind, layer, net):
        fs = [f for f in self.board.features if f.ref == ref and (f.pad == pad or kind == "opening")]
        fs = [f for f in fs if (f.kind == "opening") == (kind == "opening") and f.layer == layer]
        x0, y0, x1, y1 = min((f.geom.bounds for f in fs), key=lambda q: q[0])
        self.board.features = self.board.features + [
            Feature(layer, box(x0 - gap - 0.2, y0, x0 - gap, y1), kind, net, width=0.2 if kind == "track" else 0.0)
        ]

    def track_beside(self, ref, pad, gap):
        """焊盘旁边隔 gap 加一段别的网络的线"""
        self._beside(ref, pad, gap, "track", "F", "TEST")

    def opening_beside(self, ref, pad, gap):
        """焊盘的阻焊开窗旁边隔 gap 再开一个窗"""
        self._beside(ref, pad, gap, "opening", "F.Mask", "")

    def thin(self, net, width):
        """这个网络的铺铜去掉，线全改细"""
        fs = [f for f in self.board.features if not (f.net == net and f.kind == "zone")]
        fs = [dataclasses.replace(f, width=width) if f.net == net and f.kind == "track" else f for f in fs]
        assert fs != self.board.features
        self.board.features = fs

    def neck(self, net, x, width, y):
        """铺铜在 y 这一行切开一条缝，只留从 x 起 width 宽的一段"""
        cut = box(x - 999, y - 0.25, x, y + 0.25).union(box(x + width, y - 0.25, x + 999, y + 0.25))
        hit = lambda f: f.net == net and f.kind == "zone" and f.geom.intersects(cut)  # noqa: E731
        assert any(hit(f) for f in self.board.features)
        self.board.features = [
            dataclasses.replace(f, geom=f.geom.difference(cut)) if hit(f) else f for f in self.board.features
        ]

    # ---- 跑检查
    def run(self, look):
        out = {}
        if "electrical" in look:
            rows = blocks.calculate(self.doc, _devices(), self.x["parts"])
            for u in rows:
                one = sum(v["type"] == u["type"] for v in rows) == 1
                for ch in u["checks"]:  # 同一种只有一个时按种类叫，也按单元编号叫；有几个时只按编号
                    out.update({"{}.{}".format(n, ch["key"]): ch for n in ([u["type"]] if one else []) + [u["id"]]})
        if "netlist" in look:
            out.update({r["key"]: r for r in netlist.run(self.doc, self.x)})
        if "process" in look:
            rows = basic.run(self.board, self.cap)["checks"] + process.run(self.board, self.cap, self.x)
            out.update({r["key"]: r for r in rows + limits.run(self.board, self.cap, self.x)})
        if "layout" in look:
            out.update({r["key"]: r for r in layout.run(self.board, self.x)})
        return out


def _ids(kind):
    return [pytest.param(c, id="{} {}".format(c["id"], c["name"])) for c in CASES[kind]]


def _check(case):
    got = Bench(case).run(case["look"])
    assert {k: got[k]["status"] for k in case["expect"]} == case["expect"]
    return got


@pytest.mark.parametrize("case", _ids("wrong"))
def test_wrong_is_refused_for_the_right_reason(case):
    got = _check(case)
    fails = [k for k, v in case["expect"].items() if v == "fail"]
    assert len(fails) == 1
    r = got[fails[0]]
    if "says" in case:
        assert case["says"] in "{} {} {}".format(r.get("detail"), r.get("note"), r.get("at"))
    # 改坏之前，同一条不是“不通过”
    ok = Bench({k: v for k, v in case.items() if k != "change"}).run(case["look"])
    assert ok[fails[0]]["status"] != "fail"


@pytest.mark.parametrize("case", _ids("right"))
def test_right_is_not_refused(case):
    got = _check(case)
    if case.get("no_fail"):
        assert {k: r for k, r in got.items() if r["status"] == "fail"} == {}


def test_the_set_is_complete():
    assert [c["id"] for c in CASES["wrong"]] == ["W{:02d}".format(i) for i in range(1, 31)]
    assert [c["id"] for c in CASES["right"]] == ["R{:02d}".format(i) for i in range(1, 25)]
    assert sum("unknown" in c["expect"].values() for c in CASES["right"]) >= 4
    assert all(c.get("reason") for k in CASES for c in CASES[k])
