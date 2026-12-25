# -*- coding: utf-8 -*-
"""器件的引脚表、封装：和三块真板子实际用的脚、封装对得上；没有出处的不许有引脚表。"""

import os

import pytest

from wqeda.parts import Devices
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("path", ["drv-joint/design.yaml", "drv-joint-b/variant.yaml", "ctrl-ls/design.yaml"])
def test_pins_and_footprints_match_the_boards(path):
    f = os.path.join(ROOT, "designs", path)
    x = design.expand(*design.load_variant(f)) if "variant" in path else design.expand(design.load_design(f))
    dev, seen = Devices.load().entries, 0
    for q in x["parts"]:
        e = dev.get(q["value"]) or {}
        if "pins" not in e:
            continue
        seen += 1
        known = {p["num"]: p for p in e["pins"]}
        assert set(q["pins"]) <= set(known), q["ref"]  # 板子上用到的脚，引脚表里都有
        assert e["envelope"]["footprint"] == q["fp"], q["ref"]
        for num, net in q["pins"].items():
            if known[num]["type"] == "power_in":
                assert net not in ("GND", "PE"), (q["ref"], num, "电源脚接到地")
    assert seen >= 5


def test_pins_always_carry_a_source():
    for e in Devices.load().entries.values():
        assert ("pins" in e) == ("pins_source" in e), e["part"]
