# -*- coding: utf-8 -*-
"""E6 第 2 步：只到芯片外围的四道题、不适用的两种、跟着母线电压走的两题。"""

import shutil

import pytest

from wqeda import calcbook, parts, sim, sim_io
from wqeda.blocks import docs
from wqeda.cae import circuit

spice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="没有 ngspice")


def judged(key, **prm):
    r = sim.simulate(circuit, key, prm)
    return {x["name"]: x["ok"] for x in r["compare"] if not sim.no_formula(key, prm, x["name"])}


def test_only_two_types_are_left_out_and_say_why():
    assert set(sim_io.NO_SIM) == {"heatsink", "ipm_inverter"}
    assert all(docs.load()[t]["provides"]["sim"] is None for t in sim_io.NO_SIM)
    line = calcbook.sim_line({"example": None, "params": {}, "rows": [], "note": "不适用：没有电路"})
    assert line == "仿真核对：不适用：没有电路"


@pytest.mark.parametrize("t", ["mcu_core", "ssi_rs485", "panel_iso", "stepper"])
def test_chip_insides_are_said_to_be_missing(t):
    p = {
        "mcu_core": {"xtal": "8MHz", "xtal_part": "X", "c_load": "15p", "c_stray_pf": 5},
        "ssi_rs485": {"r_term": 120, "z_cable": 120},
        "panel_iso": {"isolator": "X", "dcdc": "Y"},
        "stepper": {"r_sense": 0.12, "i_coil_rms": 1.0, "r_vref_top": 22000, "r_vref_bot": 10000, "v_5vout": 5.0},
    }[t]
    case = sim_io.CASES[t]({}, p, parts.Devices.load())
    assert "没有厂家模型，内部未仿真" in case["note"]


def test_a_crystal_without_a_part_number_is_unknown():
    u = {"type": "mcu_core", "params": {"xtal": "8MHz", "c_load": "15p"}}
    got = sim.sim_ctrl.run_unit(u, {}, parts.Devices.load(), True)
    assert [r["status"] for r in got["rows"]] == ["unknown"]


@spice
@pytest.mark.parametrize("v", [12.0, 36.0, 60.0])
def test_bus_ripple_follows_the_bus_voltage(v):
    assert judged("bus", c_uf=470, i_load=6.0, vbus=v) == {"ripple": True, "g_peak_at": True, "g_peak": True}


@spice
@pytest.mark.parametrize("v, i, rg, names", [
    (48.0, 8.5, 10, {"vplat", "t_on", "t_off"}),
    (60.0, 6.0, 10, {"vplat", "t_on", "t_off"}),
    (36.0, 6.0, 10, {"t_off"}),
    (24.0, 15.0, 10, {"t_off"}),
    (48.0, 1.0, 10, set()),
])  # fmt: skip
def test_gate_formulas_are_only_used_where_they_hold(v, i, rg, names):
    got = judged("gate", rg_ohm=rg, vdrv=12, i_load=i, vbus=v)
    assert set(got) == names and all(got.values())


@spice
def test_a_wrong_reference_divider_would_be_caught(monkeypatch):
    p = {"r_sense": 0.12, "i_coil_rms": 1.0, "r_vref_top": 22000, "r_vref_bot": 10000, "v_5vout": 5.0}
    case = sim_io.stepper_case({}, p, None)
    case["formulas"]["v_vref"] = 2.5
    monkeypatch.setitem(sim.sim_ctrl.CASES, "stepper", lambda *a: case)
    rows = sim.sim_ctrl.run_unit({"type": "stepper", "params": p}, {}, None, True)["rows"]
    assert [r["status"] for r in rows] == ["fail", "pass"]
