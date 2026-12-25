# -*- coding: utf-8 -*-
"""双读核对（E2 第 3 步）。规格书是编的，不是真货；真规格书的实考结果记在 docs/verification/E2-双读实考.md。"""

import copy

import pytest
import yaml

from wqeda import parts
from wqeda.library import __main__ as cli
from wqeda.library import settle, units

PAGES = {
    1: "TEST-FET（测试用） N-channel\nDrain-source voltage   VDS   80   V\n"
       "Continuous drain current   ID   \x02121 A   TC = 25 °C",
    2: "Parameter   min   typ   max   unit\nOn-state resistance   -   3.4   4.0   m\u2126   VGS = 10 V\n"
       "Gate source voltage   \u221220 to 20   V\nJunction temperature   \u221255 to 150   °C",
}
GOOD = {
    "vds": {"value": 80, "unit": "V", "page": 1, "quote": "VDS 80 V", "kind": "abs_max"},
    "id_25c": {"value": 121, "unit": "A", "page": 1, "quote": "ID   121 A", "condition": "TC = 25 °C"},
    "rds_on_max": {"value": 4.0, "unit": "m\u03a9", "page": 2, "quote": "3.4 4.0 m\u03a9", "kind": "max"},
    "vgs_abs": {"min": -20, "max": 20, "unit": "V", "page": 2, "quote": "-20 to 20 V"},
    "tj_max": {"value": 150, "unit": "℃", "page": 2, "quote": "\u221255 to 150   °C"},
}


def run(second, first=GOOD):
    return settle.settle("mosfet", first, second, PAGES, "2026-12-25")


def test_agreeing_reads_are_accepted_in_base_units():
    got = run(copy.deepcopy(GOOD))
    assert set(got["params"]) == set(GOOD) and got["todo"] == []
    r = got["params"]["rds_on_max"]
    assert r["value"] == 0.004 and r["unit"] == "Ω" and r["where"] == "p.2"
    assert r["checked"] is True and r["checked_by"] == "双读核对"


@pytest.mark.parametrize(
    "key, change, why",
    [
        ("rds_on_max", {"value": 3.4}, "两遍不一样"),  # 看错栏：典型当成最大
        ("vds", {"value": 100, "quote": "VDS 80 V"}, "没有 100 这个数"),  # 数和原文对不上
        ("vds", {"quote": "VDS 80 V breakdown"}, "不在第 1 页上"),  # 原文是编的
        ("vds", {"page": 2}, "不在第 2 页上"),
        ("vds", {"page": 9}, "没有第 9 页"),
        ("rds_on_max", {"unit": "kV"}, "换不成"),
        ("rds_on_max", {"unit": "k\u03a9"}, "不像真的"),  # 单位错六个数量级
        ("vds", {"unit": "VDC"}, "没有单位 VDC"),
        ("vds", {"value": True}, "不是数"),
    ],
)
def test_one_bad_read_keeps_the_value_out(key, change, why):
    second = copy.deepcopy(GOOD)
    second[key].update(change)
    got = run(second)
    assert key not in got["params"] and set(got["params"]) == set(GOOD) - {key}
    assert [t["key"] for t in got["todo"]] == [key] and why in got["todo"][0]["why"]


def test_read_only_once_or_never_goes_to_the_list():
    second = copy.deepcopy(GOOD)
    del second["vds"]
    assert run(second)["todo"][0]["why"] == "只有第一遍读到"
    first = {k: v for k, v in GOOD.items() if k != "vds"}
    assert "两遍都没读到" in run(second, first)["todo"][0]["why"]


def test_units():
    assert units.convert(15, "nC", "C") == 1.5e-8
    assert units.convert(7.3, "mH", "H") == 0.0073
    assert units.convert(0.47, "\u03bcF", "F") == 4.7e-7
    assert units.convert(76, "mm²", "m²") == 7.6e-5
    assert units.convert(1.2, "°C/W", "K/W") == 1.2
    assert units.convert(1.81, "A r.m.s.", "A") == 1.81
    for bad in (("mm", "V"), ("m℃", "℃"), ("", "V"), ("mil", "mm")):
        with pytest.raises(ValueError):
            units.convert(1, *bad)


def test_command_line_end_to_end(tmp_path, monkeypatch, capsys):
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"test")
    monkeypatch.setattr(cli, "pages_of", lambda p: PAGES)
    w, lib = str(tmp_path / "w"), str(tmp_path / "lib")
    cli.main(["task", str(pdf), "--part", "TEST/FET", "--maker", "测试用", "--category", "mosfet", "--work", w])
    t1, t2 = ((tmp_path / "w" / "任务{}.md".format(n)).read_text(encoding="utf-8") for n in (1, 2))
    assert "rds_on_max" in t1 and "【第 2 页】" in t1 and t1 != t2
    with pytest.raises(SystemExit, match="读数1"):
        cli.main(["settle", w, "--into", lib])
    second = copy.deepcopy(GOOD)
    second["vds"]["value"] = 8
    for n, r in ((1, GOOD), (2, second)):
        text = yaml.safe_dump({"revision": "Rev. 1", "params": r}, allow_unicode=True)
        (tmp_path / "w" / "读数{}.yaml".format(n)).write_text(text, encoding="utf-8")
    assert cli.main(["settle", w, "--into", lib, "--date", "2026-12-25"]) == 0
    doc = parts.Devices.load(lib).entries["TEST/FET"]
    assert "vds" not in doc["params"] and doc["params"]["id_25c"]["value"] == 121
    assert "漏源耐压" in (tmp_path / "w" / "待办.md").read_text(encoding="utf-8")
    assert cli.main(["settle", w, "--into", lib]) == 1  # 不悄悄盖掉已有的
