# -*- coding: utf-8 -*-
"""E3：六种新功能块、仿真标准题、主控通信板的设计描述。"""

import copy
import os
import shutil
from collections import defaultdict

import pytest

from wqeda import blocks, parts, sim, sim_ctrl, sim_io
from wqeda.blocks import docs, io24
from wqeda.checks import netlist
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MC = os.path.join(ROOT, "designs", "mc-comm", "design.yaml")
NEW = ["dc_input", "buck", "ldo", "rs485", "dio_in24", "dio_out_low"]
spice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="要 ngspice")


@pytest.fixture(scope="module")
def mc():
    return design.load_design(MC)


def _unit(d, uid):
    return next(u for b in d["blocks"] for u in b["units"] if u["id"] == uid)


def _checks(d, dev=None):
    rows = blocks.calculate(d, dev or parts.Devices.load(), design.all_parts(d))
    return {(r["id"], c["key"]): c for r in rows for c in r["checks"]}


def test_nothing_fails_and_the_wiring_is_right(mc):
    assert design.validate_design(mc) == []
    assert [r["status"] for r in netlist.run(mc, design.expand(mc))] == ["pass", "pass"]
    assert {k for k, c in _checks(mc).items() if c["status"] == "fail"} == set()


def test_ports_are_what_the_units_share(mc):
    where = defaultdict(set)
    for uid, ps in blocks.generate_by_unit(mc):
        for q in ps:
            for n in q["pins"].values():
                where[n].add(uid)
    for uid, ps in blocks.generate_by_unit(mc):
        mine = {n for q in ps for n in q["pins"].values()}
        ports = set(_unit(mc, uid)["ports"].values())
        assert {n for n in mine if len(where[n]) > 1} <= ports <= mine, uid


@pytest.mark.parametrize("uid", ["dc_input", "buck_5v", "ldo_3v3", "rs485_1", "rs485_2", "dio_in24", "dio_out_low"])
def test_any_single_miswire_is_found(mc, uid):
    """新功能块里，把满足某条接线规则的器件接错，核对必须指到这个单元"""
    units = [u for b in mc["blocks"] for u in b["units"]]
    page = next(b["key"] for b in mc["blocks"] for u in b["units"] if u["id"] == uid)
    x = design.expand(mc)
    mine = [q for q in x["parts"] if q["block"] == page]
    for w in docs.wiring(_unit(mc, uid), units):
        hit = docs.meets(w, mine)
        assert hit, w
        bad = copy.deepcopy(x)
        for q in bad["parts"]:
            if q["ref"] in hit:
                q["pins"] = {k: "WRONG" if v != "GND" else v for k, v in q["pins"].items()}
        r = netlist.n2_wiring(mc, bad)
        assert r["status"] == "fail" and uid in {a[0] for a in r["at"]}, w


def test_missing_device_data_is_unknown_not_pass(mc):
    c = _checks(mc)
    keys = ["dc_input vr", "buck_5v t_on_min", "ldo_3v3 tj", "dio_in24 on", "dio_out_low drive"]
    for k in (tuple(k.split()) for k in keys):
        assert c[k]["status"] == "unknown", k


def test_numbers_by_hand(mc):
    s = mc["spec"]
    assert io24.hold_time(s, _unit(mc, "dc_input")["params"]) == pytest.approx(100e-6 * 15 / 0.3)
    assert io24.idle_diff(_unit(mc, "rs485_1")["params"]) == pytest.approx(3.3 * 60 / 840)
    x = io24.di_values(s, _unit(mc, "dio_in24")["params"])
    assert x["ratio"] == pytest.approx(10 / 57) and x["tau"] == pytest.approx(47e3 * 10e3 / 57e3 * 100e-9)


def test_with_data_the_checks_decide(mc):
    """填上测试用的数据：够的过，不够的拒"""
    dev = parts.Devices.load()

    def put(name, **kw):
        prm = {}
        for k, v in kw.items():
            val = {"min": v[0], "max": v[1]} if isinstance(v, tuple) else {"value": v}
            prm[k] = {**val, "checked": True}
        dev.entries = {**dev.entries, name: {"part": name, "params": prm}}

    put("2N7002", vgs_th_min=1.0, vgs_th_max=2.5, vgs_abs=(-20, 20))
    put("AMS1117-3.3", vin_abs_max=15, dropout_max=1.3, rth_ja=90, tj_max=125)
    c = _checks(mc, dev)
    assert {c["dio_in24", k]["status"] for k in ("on", "off", "vgs")} == {"pass"}
    assert c["ldo_3v3", "tj"]["status"] == "pass" and c["ldo_3v3", "tj"]["need"] == pytest.approx(50 + 1.7 * 0.15 * 90)
    put("2N7002", vgs_th_min=0.8, vgs_th_max=2.8, vgs_abs=(-20, 20))
    c = _checks(mc, dev)
    assert c["dio_in24", "on"]["status"] == c["dio_in24", "off"]["status"] == "fail"


def test_one_change_in_the_spec_moves_everything(mc):
    """24 V 改 12 V：分压、反馈、丝印、判定一起变"""
    d = copy.deepcopy(mc)
    d["spec"].update(vin_v=12.0, vin_max_v=15.0)
    a, b = ({q["ref"]: q for q in design.all_parts(x)} for x in (mc, d))
    changed = {r for r in a if a[r]["value"] != b[r]["value"] or a[r]["note"] != b[r]["note"]}
    assert {"J90", "L90", "U90"} <= changed
    c = _checks(d)
    assert c["dio_in24", "t_on"]["need"] > _checks(mc)["dio_in24", "t_on"]["need"]  # 电压低了，认出来更慢
    one = copy.deepcopy(mc)  # RS-485 由两路改一路
    for blk in one["blocks"]:
        blk["units"] = [u for u in blk["units"] if u["id"] != "rs485_2"]
    m = _unit(one, "mcu_core")
    m["params"]["pin_map"] = {k: v for k, v in m["params"]["pin_map"].items() if v not in ("TX2", "RX2", "DE2")}
    m["params"]["required_nets"] = [n for n in m["params"]["required_nets"] if n not in ("TX2", "RX2", "DE2")]
    for n in ("TX2", "RX2", "DE2"):
        del m["ports"][n]
    assert design.validate_design({**one, "board": {**one["board"], "placement": {}}}) == []
    gone = {q["ref"] for q in design.all_parts(mc)} - {q["ref"] for q in design.all_parts(one)}
    assert gone == {"U192", "C197", "R193", "R194", "R195", "R196", "J191", "D194"}


# ------------------------------------------------------------------------------------------------- 仿真标准题


def test_every_type_has_a_problem_or_a_reason():
    have = set(sim_ctrl.CASES) | set(blocks.SIM)
    assert have | set(sim_io.NO_SIM) == set(docs.load()) and not have & set(sim_io.NO_SIM)
    for t, d in docs.load().items():
        assert (d["provides"]["sim"] is not None) == (t in have), t


@spice
@pytest.mark.parametrize("path", ["mc-comm", "drv-joint", "ctrl-ls"])
def test_all_problems_agree_with_the_formulas(path):
    d = design.load_design(os.path.join(ROOT, "designs", path, "design.yaml"))
    got = sim.run(d)
    ran = {u["type"] for b in d["blocks"] for u in b["units"] if u["id"] in got}
    want = {u["type"] for b in d["blocks"] for u in b["units"]} - set(sim_io.NO_SIM)
    assert ran == want
    bad = [(k, r["name"], r["need"], r["have"]) for k, v in got.items() for r in v["rows"] if r["status"] != "pass"]
    assert bad == []


@spice
def test_a_wrong_formula_would_be_caught(mc, monkeypatch):
    monkeypatch.setattr(io24, "idle_diff", lambda p, vcc=3.3: 0.3)
    assert sim.run(mc)["rs485_1"]["rows"][0]["status"] == "fail"
