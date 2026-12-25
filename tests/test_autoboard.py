# -*- coding: utf-8 -*-
"""E4 第 4 步：自动摆放和板子层自动写全。量器件外框要 pcbnew；布线太慢，不在测试里跑。"""

import copy
import os

import pytest
import yaml

from wqeda import blocks, compose, parts
from wqeda.ai import loop
from wqeda.gen import autoboard, autoplace
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "designs", "libs", "kicad9", "footprints")


@pytest.fixture(scope="module")
def houses():
    return loop.load_houses(ROOT)


@pytest.fixture(scope="module")
def box():
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import placement

    seen = {}

    def one(fp, x, y, rot):
        if (fp, rot) not in seen:
            seen[fp, rot] = placement.courtyard(pcbnew, LIB, fp, 0, 0, rot)
        a = seen[fp, rot]
        return x + a[0], y + a[1], x + a[2], y + a[3]

    return one


def _draft(key, houses):
    with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as f:
        case = next(c for c in yaml.safe_load(f)["cases"] if c["key"] == key)
    left = iter(case["answers"])
    return loop.run(case["requirement"], lambda *_: next(left), houses, parts.Devices.load())["design"]


def test_the_new_board_is_laid_out_without_overlaps(houses, box, monkeypatch):
    import pcbnew

    from wqeda.gen import placement

    real = autoplace.place
    monkeypatch.setattr(autoplace, "place", lambda d, h, b: real(d, h, b, tries=1, steps=30000))
    doc, how = autoboard.plan(_draft("remote-io", houses), houses, box)
    assert how == "auto" and design.validate_design(doc) == []
    bd, x = doc["board"], design.expand(doc)
    fps = {q["ref"]: q["fp"] for q in design.all_parts(doc)}
    place = {r: tuple(v) for r, v in bd["placement"].items()}
    assert set(place) == set(fps)
    assert placement.problems(pcbnew, LIB, fps, place, bd["outline_mm"], bd["holes"]) == []
    # 二极管、电解电容只用 0°、90°；每个网络分类里的网络都真有；约束里的位号都真有
    assert {place[q["ref"]][2] for q in x["parts"] if q["lib"].startswith("Device:D")} <= {0, 90}
    nets = {n for q in x["parts"] for n in q["pins"].values()}
    assert {n for c in bd["net_classes"] for n in c["nets"]} <= nets
    for c in bd["constraints"]:
        assert set(c.get("refs") or [c["ref"], c["to"]]) <= set(fps), c["key"]
    assert loop.evaluate(doc, parts.Devices.load())[1] == []  # 重新挑过引脚，检查照样没有不通过


def test_too_small_a_board_is_refused_with_numbers(houses, box):
    doc = _draft("remote-io", houses)
    doc["board"]["outline_mm"] = [45.0, 60.0]
    with pytest.raises(autoplace.PlaceError, match="放不下"):
        autoplace.place(doc, houses["mc-comm"], box, tries=1, steps=100)
    doc["board"]["outline_mm"] = [62.0, 52.0]
    with pytest.raises(autoplace.PlaceError, match="摆不下.*mm²"):
        autoplace.place(doc, houses["mc-comm"], box, tries=1, steps=2000)


def test_a_drive_board_takes_the_old_layout_and_pins(houses):
    doc, how = autoboard.plan(_draft("drive-36v", houses), houses, None)
    old = houses["drv-joint"]
    assert how == "copy" and doc["board"] == old["board"] and design.validate_design(doc) == []
    a, b = ({q["ref"]: (q["fp"], q["pins"]) for q in design.all_parts(d)} for d in (doc, old))
    assert a == b  # 只有数值不同，所以布好的线也能照抄


def test_other_boards_stop_at_the_schematic(houses):
    d = houses["ctrl-ls"]
    auto = ("pin_map", "required_nets")
    picks = [
        {"type": u["type"], "params": {k: v for k, v in u["params"].items() if k not in auto}} for u in blocks.units(d)
    ]
    doc = compose.compose("LS", d["spec"], picks, {"outline_mm": [250, 150], "layers": 4})
    got, how = autoboard.plan(doc, houses, None)
    assert how == "none" and got == doc
    with pytest.raises(autoplace.PlaceError, match="还不会自动摆"):
        autoplace.place(copy.deepcopy(doc), houses["mc-comm"], None)
