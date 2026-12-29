# -*- coding: utf-8 -*-
"""E4 第 1 步：拼块——单子 → 电路，和现有板子对照；拼不成的要说清原因。"""

import copy
import os
import subprocess
import sys

import pytest

from wqeda import compose
from wqeda.blocks import docs
from wqeda.checks import netlist
from wqeda.compose import pins as P
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = {"outline_mm": [100.0, 80.0], "layers": 4}
HAND = {"ctrl-ls": ({"R801", "R802"}, {"PNL_DE_NC", "VB_OK_SNS"})}  # 手写器件，和只为它们接的主控信号


def _doc(name):
    return design.load_design(os.path.join(ROOT, "designs", name, "design.yaml"))


def _picks(doc):
    auto = ("pin_map", "required_nets")
    return [
        {"type": u["type"], "params": {k: copy.deepcopy(v) for k, v in u["params"].items() if k not in auto}}
        for b in doc["blocks"]
        for u in b.get("units") or []
    ]


def _again(name, change=None, spec=None):
    d = _doc(name)
    picks = _picks(d)
    if change:
        picks = change(picks)
    return compose.compose("T", {**d["spec"], **(spec or {})}, picks, BOARD)


def _circuit(doc):
    return {q["ref"]: (q["value"], q["fp"], q["lib"], q["item"], q["pins"]) for q in design.all_parts(doc)}


@pytest.mark.parametrize("name", ["drv-joint", "ctrl-ls", "mc-comm"])
def test_the_real_boards_come_back(name):
    old, doc = _doc(name), _again(name)
    parts, nets = HAND.get(name, (set(), set()))
    a, b = _circuit(old), _circuit(doc)
    assert set(a) - set(b) == parts and set(b) <= set(a)
    ma, mb = a.pop("U10"), b.pop("U10")
    assert {r: v for r, v in a.items() if r not in parts} == b
    assert ma[:4] == mb[:4] and set(ma[4].values()) - set(mb[4].values()) == nets
    assert design.validate_design(doc) == []
    got = {r["key"]: r["status"] for r in netlist.run(doc, design.expand(doc))}
    now = {"mc-comm": {"N3": "pass", "N4": "unknown"}, "drv-joint": {"N4": "unknown"}, "ctrl-ls": {}}[name]
    assert got == {"N1": "pass", "N2": "pass", **now}  # N4：主控、收发器用多少电没有数据
    assert _again(name) == doc  # 同样的单子，结果一样


@pytest.mark.parametrize("name", ["drv-joint", "ctrl-ls", "mc-comm"])
def test_pins_people_chose_agree_with_the_table(name, monkeypatch):
    """人定的引脚，照这张表也都成立：每个信号只许放在板子上那只脚"""
    mcu = next(u for b in _doc(name)["blocks"] for u in b.get("units") or [] if u["type"] == "mcu_core")
    where = {n: k for k, n in mcu["params"]["pin_map"].items()}
    real = P.assign
    got = []

    def only(m, wants):
        got.append(real(m, wants, only=where)[0])
        return real(m, wants)

    monkeypatch.setattr(P, "assign", only)
    _again(name)
    assert {k: v for k, v in got[0].items() if mcu["params"]["pin_map"].get(k) != v} == {}


def test_every_assigned_pin_can_do_its_job():
    tab = P.table("STM32G431CBT6")
    doc = _again("drv-joint")
    pm = next(u for b in doc["blocks"] for u in b["units"] if u["type"] == "mcu_core")["params"]["pin_map"]
    at = {n: tab[k]["can"] for k, n in pm.items()}
    assert "TIM1_CH1" in at["PWM_AH"] and "TIM1_CH1N" in at["PWM_AL"] and "TIM1_CH3N" in at["PWM_CL"]
    assert "FDCAN1_TX" in at["CAN_TXD"] and "FDCAN1_RX" in at["CAN_RXD"]
    timers = [{f[:4] for f in at[n] if f.endswith(c)} for n, c in (("ENC_A_F", "_CH1"), ("ENC_B_F", "_CH2"))]
    assert timers[0] & timers[1]
    assert all(any(f.startswith("ADC") and "_IN" in f for f in at[n]) for n in ("ISNS_A", "ISNS_B", "VBUS_SNS"))


def test_the_pin_table_is_what_the_symbol_says():
    tool = os.path.join(ROOT, "designs", "tools", "mcu_pins.py")
    assert subprocess.run([sys.executable, tool, "--check"], capture_output=True).returncode == 0


def test_every_block_has_rules_and_they_name_real_ports():
    types = P.roles()["types"]
    assert set(types) == set(docs.load())
    for t, r in types.items():
        ports = set(docs.load()[t]["ports"])
        used = set(r.get("rails") or {}) | set(r.get("external") or [])
        for w in r.get("mcu") or []:
            used |= set(w["pins"]) if "from" in w else {p for k in P.SINGLE for p in w.get(k, [])}
        assert used <= ports, t
        assert r["page"] in P.roles()["pages"], t


def _remote_io():
    """新的一块：RS-485 远程输入输出站，输入 12 路、输出 4 路"""

    def change(picks):
        out = [q for q in picks if q["type"] != "can"]
        out.remove(next(q for q in out if q["type"] == "rs485"))
        for q in out:
            if q["type"] == "dio_in24":
                q["params"]["channels"] = [str(i) for i in range(1, 13)]
            if q["type"] == "dio_out_low":
                q["params"]["channels"] = ["1", "2", "3", "4"]
        return out

    return _again("mc-comm", change)


def test_a_board_nobody_drew_before():
    doc = _remote_io()
    assert design.validate_design(doc) == []
    assert [r["status"] for r in netlist.run(doc, design.expand(doc))] == ["pass", "pass", "pass", "unknown"]
    refs = [q["ref"] for q in design.all_parts(doc)]
    assert len(refs) == len(set(refs))
    nets = {n for q in design.all_parts(doc) for n in q["pins"].values()}
    assert {"DI_12", "DO_4", "TX", "DE"} <= nets and not nets & {"CANH", "DO_5", "TX1"}


def test_outputs_never_sit_on_pins_pulled_up_at_reset():
    doc = _again("mc-comm")
    pm = next(u for b in doc["blocks"] for u in b["units"] if u["type"] == "mcu_core")["params"]["pin_map"]
    name = {n: P.table("STM32G431CBT6")[k]["name"] for k, n in pm.items()}
    outs = {name[n] for n in name if n.startswith(("DO_", "DE"))}
    assert len(outs) == 10 and not outs & {"PA15", "PB4"}


def test_three_of_a_kind():
    doc = _again("mc-comm", lambda ps: ps + [next(q for q in ps if q["type"] == "rs485")])
    ids = [u["id"] for b in doc["blocks"] for u in b["units"] if u["type"] == "rs485"]
    assert ids == ["rs485_1", "rs485_2", "rs485_3"] and design.validate_design(doc) == []


def _why(change, name="mc-comm", spec=None):
    with pytest.raises(compose.ComposeError) as e:
        _again(name, change, spec)
    return "；".join(e.value.problems)


def _drop(*types):
    return lambda ps: [q for q in ps if q["type"] not in types]


def test_what_cannot_be_built_says_why():
    assert "没有这种功能块：ethernet" in _why(lambda ps: ps + [{"type": "ethernet"}])
    assert "+3V3 没有谁供" in _why(_drop("ldo"))
    assert "单子里没有主控" in _why(_drop("mcu_core"))
    assert "没有主控 STM32F103 的引脚表" in _why(
        lambda ps: [{**q, "params": {**q["params"], "mcu": "STM32F103"}} if q["type"] == "mcu_core" else q for q in ps]
    )
    assert "+5V 有不止一家在供" in _why(lambda ps: ps + [next(q for q in ps if q["type"] == "buck")])
    assert "要一起用，缺 三相半桥、相电流采样" in _why(_drop("half_bridge", "current_sense"), "drv-joint")
    assert "信号 VB_OK" in _why(_drop("ac_input", "bridge"), "ctrl-ls")


def test_too_many_channels_for_the_chip():
    def many(ps):
        next(q for q in ps if q["type"] == "dio_in24")["params"]["channels"] = [str(i) for i in range(1, 31)]
        return ps

    assert "脚不够" in _why(many)


def test_two_can_buses_do_not_fit_a_chip_with_one():
    assert "CAN_TXD" in _why(lambda ps: ps + [next(q for q in ps if q["type"] == "can")])
