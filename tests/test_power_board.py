# -*- coding: utf-8 -*-
"""E10：电源板（一句话 → 三路电源）、电流往上加的检查（ADR-0018）、五种块的“靠近”规则。"""

import copy
import os
import shutil

import pytest
import yaml
from conftest import DESIGNS, EDA

from wqeda import blocks, model_io, parts, sim, sim_io, supply
from wqeda.ai import loop, plan
from wqeda.checks import layout, netlist
from wqeda.gen import autoboard
from wqeda.schema import design

with open(os.path.join(EDA, "examples", "ai-design", "power.yaml"), encoding="utf-8") as _f:
    CASE = yaml.safe_load(_f)["cases"][0]


@pytest.fixture(scope="module")
def houses():
    return loop.load_houses(EDA)


@pytest.fixture(scope="module")
def dev():
    return parts.Devices.load()


@pytest.fixture(scope="module")
def psu(houses, dev):
    rec = loop.run(CASE["requirement"], lambda *_: CASE["answers"][0], houses, dev)
    assert rec["status"] == "ready"
    return rec["design"]


def _doc(name):
    return design.load_design(os.path.join(DESIGNS, name, "design.yaml"))


def _n4(doc):
    return netlist.n4_supply(doc)


def _unit(doc, uid):
    return next(u for u in blocks.units(doc) if u["id"] == uid)


def _check(houses, dev, change, requirement=None):
    a = copy.deepcopy(CASE["answers"][0])
    change(a)
    return plan.check(a, requirement or CASE["requirement"], houses, dev)


def _reasons(rep):
    return "；".join(r["reason"] for r in rep["rejected"])


# ---- 电流往上加


def test_currents_add_up_as_by_hand():
    """MC-COMM 手算：3.3 V 那级从 5 V 取 0.15 A；5 V 折到 24 V 是 5 × 0.5 ÷（0.8 × 24）= 0.1302 A，进线定 0.3 A"""
    rows = {r["id"]: r for r in supply.chains(blocks.units(_doc("mc-comm")), {"vin_v": 24.0, "i_in_a": 0.3})}
    assert rows["buck_5v"]["need"] == pytest.approx(0.15) and rows["buck_5v"]["have"] == 0.5
    assert rows["dc_input"]["need"] == pytest.approx(0.1302, abs=1e-4) and rows["dc_input"]["have"] == 0.3
    assert rows["dc_input"]["blind"] == [] and "can" in rows["buck_5v"]["blind"]


def test_missing_loads_are_unknown_not_zero():
    r = _n4(_doc("mc-comm"))
    assert r["status"] == "unknown" and "mcu_core" in r["detail"] and "没有数据" in r["detail"]


def test_too_much_downstream_fails_and_says_how_much():
    d = _doc("mc-comm")
    _unit(d, "ldo_3v3")["params"]["i_out_a"] = 0.8  # 5 V 那级只定了 0.5 A
    r = _n4(d)
    assert r["status"] == "fail" and r["limit"] == 0.8 and r["value"] == 0.5
    assert "+5V" in r["detail"] and r["at"] == [["buck_5v", "+5V"]]


def test_the_power_board_adds_up(psu):
    """手算：每路加指示灯 2 mA 再进到 0.01 A；进线 =（12×0.31 + 5×0.51 + 3.3×0.31）÷（0.8×24）= 0.380 A"""
    amps = {u["params"]["v_out"]: u["params"]["i_out_a"] for u in blocks.units(psu) if u["type"] == "buck"}
    assert amps == {12: 0.31, 5: 0.51, 3.3: 0.31} and psu["spec"]["i_in_a"] == 0.38
    assert _n4(psu)["status"] == "pass"


# ---- 一句话出电源板


def test_each_line_has_its_own_voltage_and_source(psu, houses, dev):
    kinds = sorted(u["type"] for u in blocks.units(psu))
    assert kinds == ["buck"] * 3 + ["dc_input"] + ["dc_output"] * 3
    rails = {u["params"]["v_out"]: u["ports"]["VIN"] for u in blocks.units(psu) if u["type"] == "dc_output"}
    assert rails == {12: "+12V", 5: "+5V", 3.3: "+3V3"}
    src = plan.check(CASE["answers"][0], CASE["requirement"], houses, dev)["sources"]
    assert src["dc_output_2.i_out_a"]["quote"] == "5 V 0.5 A" and src["buck_1.v_out"]["source"] == "ai"


def test_no_current_given_means_ask(houses, dev):
    def drop(a):
        a["blocks"][-1]["params"].pop()

    rep = _check(houses, dev, drop)
    assert rep["status"] == "ask" and [m["name"] for m in rep["missing"]] == ["电源输出的电流"]


def test_voltages_out_of_reach_are_sent_back(houses, dev):
    def change(v):
        return lambda a: a["blocks"][1]["params"][0].update(value=v)

    assert "最多到 20.4 V" in _reasons(_check(houses, dev, change(22)))
    assert "3.3–24" in _reasons(_check(houses, dev, change(1.8)))


def test_a_number_the_requirement_does_not_say_is_sent_back(houses, dev):
    def lie(a):
        a["blocks"][-1]["params"][1]["value"] = 0.4

    assert _check(houses, dev, lie)["rejected"]


def test_power_outputs_are_not_digital_outputs(houses, dev):
    """“3 路输出”在电源板上说的是电源；没放电源输出时，照旧当数字输出来问"""
    said = CASE["requirement"].replace("三路输出", "3 路输出")
    assert said != CASE["requirement"] and not _check(houses, dev, lambda a: None, said)["rejected"]
    text = "24 V 供电的控制板，3 路输出各 0.3 A。"
    ans = {
        "spec": [{"key": "vin_v", "value": 24, "quote": "24 V 供电"}],
        "blocks": [{"type": "dc_input", "count": 1, "why": "进线"}, {"type": "mcu_core", "count": 1, "why": "主控"}],
    }
    assert "没放这种块" in _reasons(plan.check(ans, text, houses, dev))


@pytest.mark.parametrize("said, kind", [
    ("三路输出各 0.3 A", "dio_out_low"),
    ("两路输出", "dio_out_low"),
    ("输出十六路", "dio_out_low"),
    ("八路输入", "dio_in24"),
    ("输入十二路", "dio_in24"),
])  # fmt: skip
def test_counts_in_chinese_words_are_seen(houses, dev, said, kind):
    """E10：“三路”以前认不出，AI 漏放了也没人说；写“3 路”才认得"""
    ans = {
        "spec": [{"key": "vin_v", "value": 24, "quote": "24 V 供电"}],
        "blocks": [{"type": "dc_input", "count": 1, "why": "进线"}, {"type": "mcu_core", "count": 1, "why": "主控"}],
    }
    bad = plan.check(ans, "24 V 供电的控制板，" + said + "。", houses, dev)["rejected"]
    assert [b["key"] for b in bad if "没放这种块" in b["reason"]] == [kind]


def test_one_input_on_a_power_board_is_the_supply(houses, dev):
    said = CASE["requirement"].replace("24 V 进", "24 V 进，一路输入")
    assert said != CASE["requirement"] and not _check(houses, dev, lambda a: None, said)["rejected"]
    said = said.replace("一路输入", "八路数字输入")  # 说明白是数字的，照样要放
    assert "没放这种块" in _reasons(_check(houses, dev, lambda a: None, said))


def test_five_volts_feeding_the_3v3_line_is_too_much_for_the_chip(houses, dev):
    """3.3 V 从 5 V 再稳下来：5 V 那级要供 0.51 + 0.31 = 0.82 A，芯片 0.6 A，判不通过"""
    a = copy.deepcopy(CASE["answers"][0])
    a["blocks"][3] = {"type": "ldo", "count": 1, "why": "3.3 V 从 5 V 稳下来", "params": []}
    rec = loop.run(CASE["requirement"], lambda *_: a, houses, dev)
    fails = rec["rounds"][-1]["fails"]
    assert rec["status"] == "stuck" and any(f["need"] == pytest.approx(0.82) and f["have"] == 0.6 for f in fails)


# ---- 电源输出块


@pytest.mark.skipif(not shutil.which("ngspice"), reason="没有 ngspice")
@pytest.mark.parametrize("v", [3.3, 5.0, 12.0, 24.0])
def test_the_indicator_agrees_with_spice(v, dev):
    p = {**plan.rules()["defaults"]["dc_output"], "v_out": v}
    got = sim.sim_ctrl.run_unit({"type": "dc_output", "params": p}, {}, dev, True)
    assert got["rows"] and all(r["status"] == "pass" for r in got["rows"])
    assert sim_io.CASES["dc_output"]({}, p, dev)


def test_a_low_voltage_capacitor_is_caught(psu, dev):
    d = copy.deepcopy(psu)
    _unit(d, "dc_output_1")["params"]["c_out"] = "10u/10V"
    rows = blocks.calculate(d, dev, design.all_parts(d))
    bad = [c["key"] for r in rows for c in r["checks"] if c["status"] == "fail"]
    assert bad == ["c_v"]


# ---- 靠近规则


@pytest.mark.parametrize("name, types", [
    ("mc-comm", {"dc_input", "dio_in24", "dio_out_low"}),
    ("drv-joint", {"encoder", "ssi_rs485"}),
])  # fmt: skip
def test_hand_placed_boards_keep_the_near_rules(name, types):
    doc = _doc(name)
    kind = {u["id"]: u["type"] for u in blocks.units(doc)}
    board = model_io.load(os.path.join(DESIGNS, name, "report", "board-model.json.gz"))
    written, seen = {c["key"]: c for c in doc["board"]["constraints"]}, set()
    for uid, ps in blocks.generate_by_unit(doc):
        for c in autoboard.near_rules(kind.get(uid), ps):
            seen.add(kind[uid])
            assert written[c["key"]]["max_mm"] == c["max_mm"], c["key"]
            assert layout.near(board, c)["status"] == "pass", c["name"]
            far = layout.near(board, {**c, "max_mm": 0.1})
            assert far["status"] == "fail" and far["at"]
    assert seen == types


# ---- 摆放（要 KiCad）


def test_the_power_board_is_laid_out(psu, houses):
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import placement

    lib = os.path.join(DESIGNS, "libs", "kicad9", "footprints")
    seen = {}

    def box(fp, x, y, rot):
        if (fp, rot) not in seen:
            seen[fp, rot] = placement.courtyard(pcbnew, lib, fp, 0, 0, rot)
        a = seen[fp, rot]
        return x + a[0], y + a[1], x + a[2], y + a[3]

    doc, how = autoboard.plan(psu, houses, box)
    assert how == "auto" and design.validate_design(doc) == []
    bd, amps = doc["board"], doc["circuit"]["nets"]["high_current"]
    fps = {q["ref"]: q["fp"] for q in design.all_parts(doc)}
    place = {r: tuple(v) for r, v in bd["placement"].items()}
    assert placement.problems(pcbnew, lib, fps, place, bd["outline_mm"], bd["holes"]) == []
    assert amps == {"+24V": 0.38, "+12V": 0.31, "+5V": 0.51, "+3V3": 0.31}
    assert all(len(bd["power_pads"][n]) >= 2 for n in amps)
    # 每一路降压各有自己的开关回路；每个输出电容都要靠近端子
    keys = {c["key"] for c in bd["constraints"]}
    assert {"loop-buck_1", "loop-buck_2", "loop-buck_3", "near-C98", "near-C198", "near-C298", "near-D91"} <= keys
    # 许扎针的网络一个不少：要求 = 1 − 不许扎的占比（9 / 22）
    assert bd["rules"]["ict_coverage_min"] == 0.59
    probe = set(doc["circuit"]["ict_test_points"]["nets"])
    assert "+24V" in probe and not {n for n in probe if n.startswith(("SW", "FB"))}


def test_printed_voltages_never_touch(psu, houses):
    """2026-12-29 在 Windows 上走查：上一个端子的“3.3V”和下一个的“GND”叠在一起，看不清哪个是哪个"""
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import autoplace, placement

    lib = os.path.join(DESIGNS, "libs", "kicad9", "footprints")
    ts = autoplace.tiles(psu, houses["mc-comm"], lambda f, x, y, r: placement.courtyard(pcbnew, lib, f, x, y, r))
    outs = [t for t in ts if t.name.startswith("dc_output")]
    assert len(outs) == 3 and all(len(t.extra) == 2 for t in outs)
    for t in outs:  # 印字占的地方算进外框：端子上下各多出一条
        j = next(v for r, v in t.at.items() if r.startswith("J"))
        assert t.h - j[1] >= 3.35 - 1e-6 and j[1] >= 6.85 - 1e-6


def test_the_package_can_be_made(tmp_path):
    """2026-12-29 在 Windows 上走查：打包停住不出——功能测试新加的两步没有代号。以后哪种块加了步骤没给代号，这里先红"""
    import inspect
    import re

    from wqeda.mfg import fct, product

    names = set(re.findall(r'step\(\s*"([^"]+)"', inspect.getsource(fct)))
    assert {"带载输出", "指示灯", "降压输出"} <= names and names <= set(product.CODE)
    d = design.load_design(os.path.join(EDA, "examples", "ai-design", "out", "psu-3", "design.yaml"))
    steps = [s for u in blocks.units(d) if u["type"] in fct.METHODS
             for s in fct.METHODS[u["type"]](u, d["spec"], parts.Devices.load())]  # fmt: skip
    assert {s["what"] for s in steps} <= set(product.CODE)


def test_output_terminals_say_their_voltage(tmp_path, monkeypatch):
    """三个端子长得一样：板上要印电压和 GND，印在自己的脚旁边"""
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import board as B

    monkeypatch.setattr(B, "FPDIR", os.path.join(DESIGNS, "libs", "kicad9", "footprints"))
    x = design.expand(design.load_design(os.path.join(EDA, "examples", "ai-design", "out", "psu-3", "design.yaml")))
    board, _ = B.build(x, str(tmp_path / "p.kicad_pcb"))
    texts = [t for t in board.GetDrawings() if isinstance(t, pcbnew.PCB_TEXT) and t.GetLayer() == pcbnew.F_SilkS]
    assert sorted(t.GetText() for t in texts) == ["12V", "3.3V", "5V", "GND", "GND", "GND"]
    pads = [p for f in board.GetFootprints() if f.GetReference().startswith("J") for p in f.Pads()]
    for t in texts:
        near = min(pads, key=lambda p: (p.GetPosition() - t.GetPosition()).EuclideanNorm())
        want = {"12V": "+12V", "5V": "+5V", "3.3V": "+3V3"}.get(t.GetText(), "GND")
        assert near.GetNetname() == want


def test_the_english_calculations_have_no_chinese(tmp_path):
    """英文包里的计算书：除了用户自己写的那句需求（标题），一个中文字不剩"""
    from wqeda import calcbook, i18n
    from wqeda.thermal import board as thermal

    path = os.path.join(EDA, "examples", "ai-design", "out", "psu-3", "design.yaml")
    book = calcbook.build(path, sim=False)
    page = i18n.en_html(calcbook.to_html(book))
    left = [w for w in page.replace("<", "\n<").split("\n") if i18n.CJK.search(w)]
    assert all("给传感器供电" in w for w in left), left
    with open(thermal.__file__, encoding="utf-8") as f:
        note = next(ln for ln in f if "简化模型：" in ln).split('"')[3]
    assert not i18n.CJK.search(i18n.en(note))


def test_the_catalog_says_what_a_supply_can_do(houses, dev):
    """第五份考卷：目录只写“供 +5V”，真模型就说 12 V 做不了；电流有缺省值，就不当成要问的（ADR-0020）"""
    cat = {b["type"]: b for b in plan.catalog(houses, dev)["blocks"]}
    buck = cat["buck"]
    assert buck["gives_set_by"] == "v_out" and buck["max_out_a"] == dev.value("LMR16006YQ", "i_out_max") == 0.6
    v = next(p for p in buck["params"] if p["key"] == "v_out")
    assert [v["min"], v["max"]] == plan.rules()["limits"]["buck"]["v_out"]
    said = {p["key"]: p for p in cat["dc_output"]["params"]}
    for k in ("v_out", "i_out_a"):
        assert said[k]["must_be_said"] and "now" not in said[k]
    assert "gives_set_by" not in cat["ldo"]  # 稳压器的输出电压不许 AI 改


def test_adding_a_second_supply_is_told_how(houses, dev):
    """真模型写 count: 2 被退回以后不敢再放第二块：理由要说清怎么放，照着放就过"""
    a = copy.deepcopy(CASE["answers"][0])
    del a["blocks"][2:4]
    a["blocks"][1] = {"type": "buck", "count": 3, "why": "三路各一块"}
    why = _reasons(plan.check(a, CASE["requirement"], houses, dev))
    assert "一块写一行" in why and "count 写 1" in why
    assert plan.check(CASE["answers"][0], CASE["requirement"], houses, dev)["status"] == "ok"


def test_the_prompt_explains_every_catalog_word(houses, dev):
    import sys

    sys.path.insert(0, os.path.join(EDA, "desktop"))
    from wq_desktop import ai

    words = {k for b in plan.catalog(houses, dev)["blocks"] for k in b} - {"type", "name", "summary", "params"}
    words |= {k for b in plan.catalog(houses, dev)["blocks"] for p in b["params"] for k in p}
    words -= {"key", "note", "unit", "min", "max"}
    assert {w for w in words if w not in ai.SYSTEM} == set()


@pytest.mark.parametrize("said", ["−12 V", "-12 V", "±12 V", "负 12 V", "负电压 12 V"])
def test_a_negative_supply_is_never_built_as_positive(houses, dev, said):
    """修之前四种写法都做成 +12 V、“没有不通过”：极性反了会烧设备"""
    want = said + " 0.1 A"
    a = {
        "spec": [{"key": "vin_v", "value": 24, "quote": "24 V 进"}],
        "blocks": [
            {"type": "dc_input", "count": 1, "why": "进线"},
            {"type": "buck", "count": 1, "why": "12 V", "params": [{"key": "v_out", "value": 12, "why": "供输出"}]},
            {"type": "dc_output", "count": 1, "quote": want,
             "params": [{"key": "v_out", "value": 12, "quote": want}, {"key": "i_out_a", "value": 0.1, "quote": want}]},
        ],
    }  # fmt: skip
    rec = loop.run("电源板，24 V 进，一路 " + want + " 给运放。", lambda *_: a, houses, dev)
    assert rec["status"] == "cannot" and rec["cannot"][0]["what"] == "负电压"


@pytest.mark.parametrize("said", [
    "9–36 V 供电", "9-36V 供电", "24 V ±2 V 供电", "24V±10% 供电", "RS-485", "24 V 供电，−20 ℃ 到 60 ℃",
])  # fmt: skip
def test_ranges_and_tolerances_are_not_negative(said):
    text = plan._norm("控制板，" + said + "。")
    assert plan._said(plan.rules()["cannot"]["负电压"], text) is None
