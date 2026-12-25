# -*- coding: utf-8 -*-
"""企业建库（E2 第 5、6 步）：物料表对库、待补清单；选型核对。"""

import copy
import io
import os

import pytest

from wqeda import parts
from wqeda.library import __main__ as cli
from wqeda.library import bom, select
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOM = os.path.join(ROOT, "designs", "ctrl-ls", "out", "bom.csv")
PUBLIC = parts.Devices.load().entries


def build(rows, mine=None, **kw):
    return bom.build(rows, [("企业库", mine or {}), ("公共库", PUBLIC)], **kw)["rows"]


def test_real_bom_every_row_gets_a_verdict():
    """平缝机控制器的物料清单走一遍"""
    with open(BOM, "rb") as f:
        rows = bom.read_table(BOM, f.read())
    got = build(rows)
    assert sum(len(e["lines"]) for e in got) == len(rows) - 1  # 一行不丢
    n = {s: sum(e["state"] == s for e in got) for s in bom.STATES}
    assert n["齐"] == 14 and n["没核对"] == 9 and n["待确认"] == 1 and n["库里没有"] == 11 and n["自制件"] == 2
    by = {e["mpn"]: e for e in got if e["mpn"]}
    assert by["GBU1006"]["state"] == "齐" and by["1N4007"]["state"] == "库里没有"  # 写在数值栏的型号也认得
    assert by["MAX3485ESA+T"]["part"] == "MAX3485" and by["MAX3485ESA+T"]["state"] == "待确认"
    assert next(e for e in got if e["refs"] == "R105")["category"] == "resistor"  # 说明里写着“继电器”


def test_near_match_needs_a_person():
    rows = [["型号", "位号"], ["MAX3485ESA+T", "U1"]]
    assert build(rows)[0]["state"] == "待确认"
    assert build(rows, confirm={"MAX3485ESA+T": "MAX3485"})[0]["state"] == "没核对"
    assert build(rows, confirm={"MAX3485ESA+T": "不是"})[0]["state"] == "库里没有"


def test_own_library_comes_first_and_rows_merge():
    own = copy.deepcopy(PUBLIC["ES3D"])
    del own["params"]["vrrm"]
    rows = [["某某公司物料表"], ["Mfr Part #", "Designator", "单价"], ["ES3D", "D1", "9.99"], [" es3d ", "D2", "9.99"]]
    got = build(rows, {"ES3D": own})
    assert len(got) == 1 and got[0]["library"] == "企业库" and got[0]["lines"] == [3, 4] and got[0]["refs"] == "D1 D2"
    assert got[0]["state"] == "缺关键参数" and got[0]["lack"] == ["反向重复峰值耐压"]
    assert "9.99" not in str(got)  # 价格不读


def test_unknown_columns_are_asked_for():
    rows = [["甲", "乙"], ["GBU1006", "BR1"]]
    with pytest.raises(ValueError, match="--col mpn"):
        build(rows)
    assert build(rows, given={"mpn": "甲"})[0]["state"] == "齐"
    with pytest.raises(ValueError, match="没有“丙”"):
        build(rows, given={"mpn": "丙"})


def test_reads_gbk_and_excel():
    assert bom.read_table("a.csv", "型号;位号\nX;C1\n".encode("gb18030")) == [["型号", "位号"], ["X", "C1"]]
    openpyxl = pytest.importorskip("openpyxl")
    wb, f = openpyxl.Workbook(), io.BytesIO()
    wb.active.append(["型号", "数量"])
    wb.active.append(["X", 3])
    wb.save(f)
    assert bom.read_table("a.xlsx", f.getvalue()) == [["型号", "数量"], ["X", "3"]]


def test_command_line(tmp_path):
    out = str(tmp_path / "o")
    assert cli.main(["bom", BOM, "--out", out]) == 0
    text = (tmp_path / "o" / "完整度和待补清单.md").read_text(encoding="utf-8")
    assert "可能是 公共库 里的 MAX3485" in text
    ask = tmp_path / "o" / "确认.yaml"
    ask.write_text('"MAX3485ESA+T": MAX3485\n', encoding="utf-8")
    assert cli.main(["bom", BOM, "--out", out]) == 0
    assert "MAX3485" in ask.read_text(encoding="utf-8")  # 说过的话留着
    assert "待确认（" not in (tmp_path / "o" / "完整度和待补清单.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------------- 选型


def _doc(name):
    return design.load_design(os.path.join(ROOT, "designs", name, "design.yaml"))


@pytest.mark.parametrize("name", ["drv-joint", "ctrl-ls"])
def test_parts_in_use_are_never_called_insufficient(name):
    doc, dev, n = _doc(name), parts.Devices.load(), 0
    for b in doc["blocks"]:
        for u in b["units"]:
            for k in select.part_params(u):
                if u["params"][k] not in dev.entries:
                    continue
                res = select.candidates(doc, u["id"], k, dev)
                now = next(r for r in res["rows"] if r["part"] == u["params"][k])
                assert now["group"] != "不够", (u["id"], k)
                n += 1
    assert n >= 3


def test_bad_and_blind_candidates_are_told_apart():
    dev = parts.Devices.load_all(os.path.join(ROOT, "tests", "golden", "parts"))
    doc = _doc("drv-joint")
    before = copy.deepcopy(doc)
    res = select.candidates(doc, "half_bridge", "fet", dev)
    g = {r["part"]: r["group"] for r in res["rows"]}
    assert g["TEST-FET-40V"] == "不够" and g["TEST-FET-NOVDS"] == "判不了" and g["BSC040N08NS5"] == "待核对"
    assert doc == before  # 只列，不动设计
    text = select.to_markdown(res)
    assert "没算发热" in text and "导通电阻（最大） 0.06（0.004）Ω" in text  # 耐压够、电阻大十几倍，要看得见
    with pytest.raises(ValueError, match="能换型号的参数"):
        select.candidates(doc, "half_bridge", "c_snub", dev)


def test_own_library_overrides_public(tmp_path):
    text = open(os.path.join(ROOT, "parts", "ES3D.yaml"), encoding="utf-8").read()
    (tmp_path / "ES3D.yaml").write_text(text.replace("onsemi (Fairchild)", "我的"), encoding="utf-8")
    assert parts.Devices.load_all(str(tmp_path)).entries["ES3D"]["maker"] == "我的"
