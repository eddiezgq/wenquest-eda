# -*- coding: utf-8 -*-
"""同一种功能块放多个（E3，ADR-0009）：位号错开、内部网络不串、接线核对各查各的。"""

import copy
import os

import pytest

from wqeda import blocks
from wqeda.checks import netlist
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "designs", "drv-joint", "design.yaml")


def two_of_each():
    """驱动板 A 版里再放一路 CAN、一路 RS-485"""
    d = design.load_design(A)
    d["format"] = design.DESIGN_FORMAT
    io = next(b for b in d["blocks"] if b["key"] == "io")
    new = {"can": {"CAN_TXD": "CAN2_TXD", "CAN_RXD": "CAN2_RXD"},
           "ssi_rs485": {"SSI_CLK": "SSI2_CLK", "SSI_DATA": "SSI2_DATA"}}
    for t, nets in new.items():
        u = copy.deepcopy(next(u for u in io["units"] if u["type"] == t))
        u.update(id=t + "_2", ref_offset=100, suffix="_2")
        u["ports"].update(nets)
        io["units"].append(u)
    return d


def test_second_unit_is_separate_and_first_is_untouched():
    one, two = design.load_design(A), two_of_each()
    assert design.validate_design(two) == []
    a, b = ({q["ref"]: q for q in blocks.generate(d)} for d in (one, two))
    assert {r: b[r] for r in a} == a  # 原来的器件一个字没变
    extra = {r: q for r, q in b.items() if r not in a}
    assert set(extra) == {"U113", "C155", "C156", "R135", "J105", "U111", "U112", "C153", "C154", "R134", "J104"}
    assert extra["U113"]["pins"]["1"] == "CAN2_TXD" and extra["U113"]["pins"]["7"] == "CANH_2"
    old = {n for q in a.values() for n in q["pins"].values()}
    shared = old & {n for q in extra.values() for n in q["pins"].values()}
    assert shared == {"GND", "+3V3", "+5V"}  # 两路之间只共用电源和地


def test_wiring_is_checked_unit_by_unit():
    d = two_of_each()
    x = {"parts": design.all_parts(d)}
    assert [r["status"] for r in netlist.run(d, x)] == ["pass", "pass", "unknown"]
    x["parts"] = [q for q in x["parts"] if q["ref"] != "R135"]  # 只有第二路少了终端电阻
    r = netlist.n2_wiring(d, x)
    assert r["status"] == "fail" and [a[0] for a in r["at"]] == ["can_2"]


def test_forgetting_the_suffix_is_refused():
    d = two_of_each()
    del next(u for b in d["blocks"] for u in b["units"] if u["id"] == "can_2")["suffix"]
    p = design.validate_design(d)
    assert any("CANH" in m and "短在一起" in m for m in p)


def test_forgetting_the_offset_is_refused():
    d = two_of_each()
    del next(u for b in d["blocks"] for u in b["units"] if u["id"] == "can_2")["ref_offset"]
    assert any("位号重复" in m for m in design.validate_design(d))


def test_port_renamed_on_a_single_unit_moves_the_net():
    d = design.load_design(A)
    u = next(u for b in d["blocks"] for u in b["units"] if u["id"] == "can")
    u["ports"]["CAN_TXD"] = "TX_ELSEWHERE"
    u13 = next(q for q in blocks.generate(d) if q["ref"] == "U13")
    assert u13["pins"]["1"] == "TX_ELSEWHERE"


def test_names_tell_the_units_apart():
    from wqeda import parts

    d = two_of_each()
    names = [u["name"] for u in blocks.calculate(d, parts.Devices.load(), design.all_parts(d))]
    assert "CAN 总线（can）" in names and "CAN 总线（can_2）" in names and len(names) == len(set(names))


def test_bridge_group_stays_single():
    d = design.load_design(A)
    b = next(b for b in d["blocks"] for u in b["units"] if u["type"] == "half_bridge")
    b["units"].append({**copy.deepcopy(b["units"][0]), "id": "half_bridge_2"})
    with pytest.raises(blocks.BlockError, match="只能放一组"):
        blocks.generate(d)
