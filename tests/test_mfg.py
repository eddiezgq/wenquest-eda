# -*- coding: utf-8 -*-
"""E6 第 3 步：贴片程序、在线测试、功能测试。"""

import csv
import io
import json
import os

import pytest

from wqeda import mfg, model_io, parts  # noqa: F401
from wqeda.mfg import __main__ as M
from wqeda.mfg import common, fct, ict, place

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = {"mc-comm": "design.yaml", "drv-joint": "design.yaml", "drv-joint-b": "variant.yaml", "ctrl-ls": "design.yaml"}


@pytest.fixture(scope="module")
def made():
    out = {}
    for n, f in BOARDS.items():
        d = os.path.join(ROOT, "designs", n)
        out[n] = M.build(os.path.join(d, f), model_io.load(os.path.join(d, "report", "board-model.json.gz")))
    return out


# ------------------------------------------------------------------ 贴片


@pytest.mark.parametrize("name", BOARDS)
def test_coordinates_match_the_board(made, name):
    """程序里的坐标和板子上焊盘的位置对得上：每个件的焊盘中心离它不超过外形的一半多一点"""
    d = os.path.join(ROOT, "designs", name)
    b = model_io.load(os.path.join(d, "report", "board-model.json.gz"))
    x0, y0 = b.outline_geom.bounds[:2]
    pads = {}
    for f in b.features:
        if f.kind == "pad" and f.ref:
            pads.setdefault(f.ref, []).append(f.geom.centroid)
    for r in made[name]["place"]["rows"]:
        ps = pads[r["ref"]]
        cx, cy = sum(p.x for p in ps) / len(ps) - x0, sum(p.y for p in ps) / len(ps) - y0
        assert abs(cx - r["x"]) < 2.5 and abs(cy - r["y"]) < 2.5, r["ref"]


@pytest.mark.parametrize("name", BOARDS)
def test_every_part_goes_somewhere(made, name):
    m = made[name]["place"]
    doc, x = M.load(os.path.join(ROOT, "designs", name, BOARDS[name]))
    refs = [r["ref"] for r in m["rows"]] + m["later"]
    assert len(refs) == len(set(refs)) and set(refs) == {p["ref"] for p in x["parts"] if common.placed(p)}
    assert m["missing"] == [] and [r["n"] for r in m["rows"]] == list(range(1, len(m["rows"]) + 1))


def test_body_size_comes_from_the_name_or_is_unknown():
    assert place.body("R_0402_1005Metric") == (1.0, 0.5)
    assert place.body("SOIC-8_3.9x4.9mm_P1.27mm") == (3.9, 4.9)
    assert place.body("CP_Elec_16x17.5") == (16.0, 16.0)
    assert place.body("SOT-23") == (2.9, 1.3)
    assert place.body("PowerIntegrations_eSOP-12B") is None


def test_small_parts_first_big_chips_last(made):
    rows = made["mc-comm"]["place"]["rows"]
    assert rows[0]["body"] == (1.0, 0.5) and rows[-1]["fp"].startswith(("LQFP", "CP_Elec"))


def test_boards_without_fiducials_say_so(made):
    assert made["ctrl-ls"]["place"]["fiducials"] == []
    assert "光学定位点：**没有**" in M.page(made["ctrl-ls"])
    got = made["mc-comm"]["place"]["fiducials"]  # 12-26 补上的；坐标和贴片程序一样从左下角量起
    assert [(f["ref"], f["x"], f["y"]) for f in got] == [("FID1", 9, 6), ("FID2", 91, 74), ("FID3", 9, 74)]
    assert "光学定位点：有 3 个" in M.page(made["mc-comm"])


# ------------------------------------------------------------------ 在线测试


def r(ref, v, a, b):
    return {"ref": ref, "lib": "Device:R", "value": v, "pins": {"1": a, "2": b}}


def test_equivalent_resistance_by_hand():
    m = ict.Mesh([r("R1", "1k", "A", "B"), r("R2", "1k", "B", "C"), r("R3", "2k", "A", "C"),
                  {"ref": "L1", "lib": "Device:L", "value": "10u", "pins": {"1": "C", "2": "D"}}])  # fmt: skip
    assert m.between("A", "C") == pytest.approx(1000)  # 2k ∥ (1k + 1k)
    assert m.between("A", "D") == pytest.approx(1000)  # 电感当短路
    assert m.between("A", "B") == pytest.approx(750)  # 1k ∥ (1k + 2k)
    assert m.between("C", "D") == 0 and m.between("A", "X") is None
    assert m.between("A", "C", 1) == pytest.approx(1010) and m.between("A", "C", -1) == pytest.approx(990)


def test_tolerance_written_on_the_part_wins():
    assert common.tol("2m 1%", "R") == (0.01, "标注")
    assert common.tol("10k 0.1%", "R")[0] == pytest.approx(0.001)
    assert common.tol("100n", "C_ceramic") == (0.2, "示例公差")


def test_vias_under_solder_mask_do_not_count(made):
    m = made["ctrl-ls"]["ict"]
    assert m["covered"] == 0.617 and "+3V3" in m["need_window"] and m["no_access"]
    names = {n for t in m["tests"] for n in (t["a"], t["b"])}
    assert not names & set(m["need_window"] + m["no_access"])  # 扎不到的不许出现在测试里


def test_mc_comm_reaches_its_own_target_with_real_pads(made):
    """12-26 补了 6 个底面测试点：不靠盖着阻焊的过孔也过得了设计要的 90 %；晶振脚不加，免得测试点拖累起振"""
    m = made["mc-comm"]["ict"]
    assert m["covered"] == 0.937 and m["need_window"] == ["OSC_IN"]


@pytest.mark.parametrize("name", BOARDS)
def test_limits_enclose_the_nominal_and_nothing_is_dropped(made, name):
    m = made[name]["ict"]
    for t in m["tests"]:
        assert t["lo"] < t["hi"] and (t["nominal"] is None or t["lo"] < t["nominal"] < t["hi"]), t
    _, x = M.load(os.path.join(ROOT, "designs", name, BOARDS[name]))
    want = {p["ref"] for p in x["parts"] if p["lib"] in ("Device:R", "Device:C") and len(p["pins"]) == 2}
    have = {q for t in m["tests"] + m["untested"] for q in t["refs"]}
    assert want <= have


# ------------------------------------------------------------------ 功能测试


def test_every_limit_says_where_it_comes_from(made):
    for m in made.values():
        for s in m["fct"]["steps"]:
            assert s["source"]
            if s["lo"] is None and s["hi"] is None and s["n"] not in m["fct"]["open"]:
                assert "读不到就停" in s["source"]


def test_mc_comm_limits_by_hand(made):
    by = {(s["id"], s["what"]): s for s in made["mc-comm"]["fct"]["steps"]}
    v = by["rs485_1", "总线空闲电压"]
    assert v["nominal"] == pytest.approx(3.3 * 60 / 840) and v["lo"] == pytest.approx(3.3 * 59.4 / (787.8 + 59.4))
    assert by["dc_input", "板子自己的用电"]["hi"] == 0.3
    v5 = by["buck_5v", "降压输出"]
    assert v5["lo"] < 5 < v5["hi"]
    assert by["dio_out_low", "导通压降"]["hi"] is None  # 规格书的导通电阻没录，不编


def test_current_reading_by_hand(made):
    s = next(s for s in made["drv-joint"]["fct"]["steps"] if s["what"] == "电流读数")
    assert s["nominal"] == pytest.approx(1.65 + 20 * 0.002 * 8.5)


def test_mains_board_is_not_pretended_to_be_covered(made):
    m = made["ctrl-ls"]["fct"]
    assert m["mains"] and {"pfc_boost", "ipm_inverter"} <= {u["id"] for u in m["no_method"]}
    assert "没有资质的人不要碰带电的板子" in M.page(made["ctrl-ls"])


def test_blocks_are_either_tested_or_listed(made):
    from wqeda.blocks import docs

    assert set(fct.METHODS) <= set(docs.load())


# ------------------------------------------------------------------ 仓库里存的


@pytest.mark.parametrize("name", BOARDS)
def test_kept_files_are_current(made, name, tmp_path):
    kept = os.path.join(ROOT, "designs", name, "mfg")
    for f in M.write(tmp_path, made[name], os.path.join(ROOT, "designs", name, BOARDS[name])):
        with open(tmp_path / f, "rb") as a, open(os.path.join(kept, f), "rb") as b:
            assert a.read() == b.read(), "{} 过期：重新跑 designs/tools/reports.sh".format(f)
    with open(os.path.join(kept, "mfg.json"), encoding="utf-8") as f:
        assert json.load(f)["format"] == "wqeda.mfg/1.0"
    with open(os.path.join(kept, "贴片程序.csv"), encoding="utf-8-sig") as f:
        assert len(list(csv.reader(io.StringIO(f.read())))) == len(made[name]["place"]["rows"]) + 1


def test_numbers_do_not_depend_on_the_cpu(made):
    """末几位小数随 CPU 型号变，存档比对会时过时不过：统一到 9 位有效数字"""
    for m in made.values():
        for t in m["ict"]["tests"] + m["fct"]["steps"]:
            for k in ("nominal", "lo", "hi"):
                assert t[k] is None or t[k] == float("{:.9g}".format(t[k]))


def test_milliohm_and_megohm_in_one_mesh():
    """毫欧和兆欧混在一起，和精确分数算的一样（矩阵求解在这里只剩 8 位准）"""
    from fractions import Fraction

    def r(ref, a, b, v):
        return {"ref": ref, "lib": "Device:R", "fp": "x:y", "value": v, "pins": {"1": a, "2": b}}

    m = ict.Mesh([r("R1", "A", "B", "10m"), r("R2", "B", "C", "1M"), r("R3", "C", "A", "2M"), r("R4", "C", "D", "0.1")])
    a, b, c = Fraction(1, 100), Fraction(10**6), Fraction(2 * 10**6)
    want = c * (a + b) / (a + b + c)
    assert m.between("A", "C") == pytest.approx(float(want), rel=1e-14)
    assert m.between("A", "D") == pytest.approx(float(want + Fraction(1, 10)), rel=1e-14)
    assert m.between("A", "别处") is None


# ------------------------------------------------------------------ 产品包


@pytest.fixture(scope="module")
def packs():
    out = {}
    for n in BOARDS:
        with open(os.path.join(ROOT, "designs", n, "mfg", "产品包.json"), encoding="utf-8") as f:
            out[n] = json.load(f)
    return out


@pytest.mark.parametrize("name", BOARDS)
def test_package_follows_the_schema_and_the_bom(packs, name):
    from wqeda.schema import structure

    p = packs[name]
    assert structure.check("product", p) == []
    with open(os.path.join(ROOT, "designs", name, "out", "bom.csv"), encoding="utf-8-sig") as f:
        want = {}
        for r in csv.DictReader(f):
            want[r["物料编号"]] = want.get(r["物料编号"], 0) + int(r["数量"])
    have = {}
    for i in p["items"]:
        have[i["code"]] = have.get(i["code"], 0) + i["qty"]
    assert have == want  # 和发给板厂的物料清单一只不差
    assert {f["name"] for f in p["files"]} >= {"gerber.zip", "bom.csv", "pos.csv", "贴片程序.csv"}


@pytest.mark.parametrize("name", BOARDS)
def test_every_unknown_limit_is_said_in_gaps(packs, name):
    p = packs[name]
    open_ = [t for t in p["fct"] if t["source"] == fct.UNKNOWN]
    assert all(any(t["name"].split("：")[1] in g for g in p["gaps"]) for t in open_)
    assert any("光学定位点" in g for g in p["gaps"]) == (p["board"]["fiducials"] < 2)


def test_test_codes_survive_a_change_of_values():
    """改一个数，代号不变，前后数据能比"""
    import copy

    from wqeda.mfg import product

    path = os.path.join(ROOT, "designs", "mc-comm", "design.yaml")
    doc, x = M.load(path)
    b = model_io.load(os.path.join(ROOT, "designs", "mc-comm", "report", "board-model.json.gz"))
    new = copy.deepcopy(doc)
    next(u for k in new["blocks"] for u in k["units"] if u["id"] == "rs485_2")["params"]["r_bias"] = 560
    a = product.build(M.make(doc, x, b), doc, x)
    z = product.build(M.make(new, x, b), new, x)
    assert [t["code"] for t in a["fct"]] == [t["code"] for t in z["fct"]] and a["design_sha256"] != z["design_sha256"]
    one = {t["code"]: t for t in z["fct"]}["fct_rs485_2_idle_v"]
    assert one["unit_id"] == "rs485_2" and "U192" in one["refs"] and one["nominal"] < 0.2


def test_a_broken_package_is_refused(monkeypatch):
    from wqeda.mfg import product

    path = os.path.join(ROOT, "designs", "mc-comm", "design.yaml")
    doc, x = M.load(path)
    b = model_io.load(os.path.join(ROOT, "designs", "mc-comm", "report", "board-model.json.gz"))
    monkeypatch.setattr(product, "FORMAT", "乱写")
    with pytest.raises(ValueError, match="格式不对"):
        product.build(M.make(doc, x, b), doc, x)
