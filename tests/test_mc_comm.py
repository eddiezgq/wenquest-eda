# -*- coding: utf-8 -*-
"""E3：六种新功能块、仿真标准题、主控通信板的设计描述。"""

import copy
import json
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
    assert [r["status"] for r in netlist.run(mc, design.expand(mc))] == ["pass", "pass", "pass", "unknown"]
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
    del one["circuit"]["ict_test_points"]
    one["board"] = {k: one["board"][k] for k in ("outline_mm", "layers")}  # 摆放、约束按位号写，另改
    assert design.validate_design(one) == []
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
    assert ran == want | {u["type"] for b in d["blocks"] for u in b["units"] if u["type"] in sim_io.NO_SIM}
    assert all(got[k]["note"].startswith("不适用") and not got[k]["rows"] for k in got if got[k]["example"] is None)
    rows = [(k, r) for k, v in got.items() for r in v["rows"] if v["example"] != "mcu_core"]  # 驱动板晶振没定型号
    bad = [(k, r["name"], r["need"], r["have"]) for k, r in rows if r["status"] != "pass"]
    assert bad == []


@spice
def test_a_wrong_formula_would_be_caught(mc, monkeypatch):
    monkeypatch.setattr(io24, "idle_diff", lambda p, vcc=3.3: 0.3)
    assert sim.run(mc)["rs485_1"]["rows"][0]["status"] == "fail"


# ------------------------------------------------------------------------------------------------- 板子产物

P = os.path.join(ROOT, "designs", "mc-comm")


def _json(*path):
    with open(os.path.join(P, *path), encoding="utf-8") as f:
        return json.load(f)


def test_board_is_routed_and_checked():
    nc, dr, d = _json("out", "netcheck.json"), _json("out", "drc.json"), _json("out", "design.json")
    assert nc["pass"] and nc["parts_design"] == nc["parts_schematic"]
    assert dr["errors"] == 0 and dr["unconnected"] == 0
    assert d["disclaimer"].startswith("示例设计") and all(s["svg"] for s in d["sheets"])
    for f in ("gerber.zip", "pos.csv", "bom.csv", "kicad-project.zip"):
        assert os.path.exists(os.path.join(P, "out", f)), f


def test_report_has_no_failure_and_unknowns_are_about_missing_data():
    r = _json("report", "report.json")
    assert r["count"]["fail"] == 0 and r["count"]["pass"] >= 60 and r["status"] == "unknown"


def test_the_12v_example_says_what_no_longer_works():
    base, var = design.load_variant(os.path.join(ROOT, "examples", "mc-comm-12v", "variant.yaml"))
    new, changes = design.apply_variant(base, var)
    assert ("规格", "输入电压（V）：24 → 12") in changes
    bad = {k for k, c in _checks(new).items() if c["status"] == "fail"}
    assert bad == {("dc_input", "t_hold"), ("dio_in24", "vin_on")}


def test_placement_check_finds_overlaps_and_edges():
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import placement

    lib = os.path.join(ROOT, "designs", "libs", "kicad9", "footprints")
    fp = "Resistor_SMD:R_0603_1608Metric"
    fps = {"R1": fp, "R2": fp, "R3": fp, "R4": fp}
    place = {"R1": (20, 20, 0, "F"), "R2": (21, 20, 0, "F"), "R3": (1, 20, 0, "F"), "R4": (6, 6, 0, "F")}
    got = placement.problems(pcbnew, lib, fps, place, (50, 40), [(5, 5)])
    assert len(got) == 3 and "重叠" in got[0] and "R3 离板边" in got[1] and "R4 离安装孔 1" in got[2]
    good = {**place, "R2": (25, 20, 0, "F"), "R3": (3, 20, 0, "F"), "R4": (20, 30, 0, "F")}
    assert placement.problems(pcbnew, lib, fps, good, (50, 40), [(5, 5)]) == []


def test_board_file_ids_follow_the_content(tmp_path):
    """编号按内容重发：内容一样、先后和随机编号不同的两份文件，发出来的编号一样"""
    import sys

    sys.path.insert(0, os.path.join(ROOT, "designs", "tools"))
    import stable

    u = "{:08x}-0000-4000-8000-000000000000"
    rows = ['(segment (start 0 {}) (net 1) (uuid "{}"))', '(via (at 1 {}) (net 1) (uuid "{}"))']
    a = [rows[0].format(1, u.format(1)), rows[0].format(2, u.format(2)), rows[1].format(3, u.format(3))]
    b = [rows[1].format(3, u.format(7)), rows[0].format(2, u.format(8)), rows[0].format(1, u.format(9))]
    out = []
    for i, rs in enumerate((a, b)):
        f = tmp_path / "{}.kicad_pcb".format(i)
        f.write_text("(kicad_pcb\n" + "\n".join(rs) + "\n)", encoding="utf-8")
        assert stable.renumber(str(f)) == 3
        out.append(sorted(f.read_text(encoding="utf-8").split("\n")))
    assert out[0] == out[1] and u.format(1) not in "".join(out[0])


@pytest.mark.parametrize(
    "uid,amps,status",
    [("buck_5v", 0.5, "pending"), ("buck_5v", 3, "fail"), ("ldo_3v3", 0.15, "unknown"), ("ldo_3v3", 2, "unknown")],
)
def test_the_regulator_must_supply_the_current_asked_for(mc, uid, amps, status):
    """ADR-0017：需求写 5 V 3 A、芯片只有 0.6 A，原来一个字不提。没录的判未知，不判通过"""
    d = copy.deepcopy(mc)
    _unit(d, uid)["params"]["i_out_a"] = amps
    assert _checks(d)[uid, "i_out_max"]["status"] == status
