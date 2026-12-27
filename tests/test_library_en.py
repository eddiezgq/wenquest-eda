# -*- coding: utf-8 -*-
"""建库命令英文版（E8 第 4 步）：四个命令走一遍，提示、文件名、文件内容不剩程序写的中文；判定和中文版一样。"""

import copy
import csv
import os

import pytest
import yaml
from test_library_read import GOOD, PAGES, run

from wqeda import i18n
from wqeda.library import __main__ as cli
from wqeda.library import bom, categories

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOM = os.path.join(ROOT, "designs", "ctrl-ls", "out", "bom.csv")


def clean(text):
    left = [ln for ln in text.split("\n") if i18n.CJK.search(ln)]
    assert left == []


def text(path):
    return path.read_text(encoding="utf-8-sig")


def test_every_parameter_and_state_has_an_english_name():
    for table in categories().values():
        for m in table.values():
            clean(i18n.en(m["name"]))
    for s in (*bom.STATES, *bom.NEXT.values()):
        clean(i18n.en(s))


@pytest.mark.parametrize(
    "key, change",
    [
        ("rds_on_max", {"value": 3.4}),
        ("vds", {"value": 100, "quote": "VDS 80 V"}),
        ("vds", {"quote": "VDS 80 V breakdown"}),
        ("vds", {"page": 9}),
        ("rds_on_max", {"unit": "kV"}),
        ("rds_on_max", {"unit": "k\u03a9"}),
        ("vds", {"unit": "VDC"}),
        ("vds", {"value": True}),
        ("vds", None),
    ],
)
def test_every_reason_is_in_english(key, change):
    second = copy.deepcopy(GOOD)
    if change is None:
        del second[key]
    else:
        second[key].update(change)
    for t in run(second)["todo"] + run(second, second)["todo"]:
        clean(i18n.en_cell(t["why"]))


def test_bom(tmp_path, capsys):
    zh, en = tmp_path / "zh", tmp_path / "en"
    assert cli.main(["bom", BOM, "--out", str(zh)]) == 0
    capsys.readouterr()
    assert cli.main(["bom", BOM, "--out", str(en), "--lang", "en"]) == 0
    clean(capsys.readouterr().out)
    assert sorted(os.listdir(en)) == ["confirm.yaml", "missing-data.md", "parts-map.csv"]
    clean(text(en / "confirm.yaml"))
    a, b = (list(csv.reader(text(p).splitlines())) for p in (zh / "对应表.csv", en / "parts-map.csv"))
    assert [r[-1] for r in a[1:]] == [r[-1] for r in b[1:]] and len(a) == len(b)
    clean("\n".join(",".join((*r[:1], *r[7:])) for r in b))  # 物料表里自己写的字照抄
    todo = text(en / "missing-data.md")
    for ln in todo.split("\n"):
        if i18n.CJK.search(ln):
            assert any(i18n.CJK.search(c) and c in ln for r in a for c in r[1:7]), ln  # 只剩物料表里的字
    # 不加引号的 no 在 yaml 里读出来是 False，也要算“不是”
    ask = en / "confirm.yaml"
    ask.write_text("MAX3485ESA+T: no\n", encoding="utf-8")
    assert cli.main(["bom", BOM, "--out", str(en), "--lang", "en"]) == 0
    assert '"MAX3485ESA+T": "no"' in text(ask)
    row = next(r for r in csv.reader(text(en / "parts-map.csv").splitlines()) if "MAX3485ESA+T" in r)
    assert "Not in library" in row


def test_task_then_settle(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "pages_of", lambda p: {k: v.replace("（测试用）", "") for k, v in PAGES.items()})
    pdf, work, into = tmp_path / "ds.pdf", tmp_path / "w", tmp_path / "lib"
    pdf.write_bytes(b"x")
    args = ["task", str(pdf), "--part", "TEST-FET", "--maker", "Nobody", "--category", "mosfet", "--work", str(work)]
    monkeypatch.setenv("WQEDA_LANG", "en")
    assert not cli.main(args)
    clean(capsys.readouterr().out + text(work / "task1.md") + text(work / "task2.md"))
    assert text(work / "task1.md").count("- `") == len(categories()["mosfet"])
    with pytest.raises(SystemExit) as e:
        cli.main(["settle", str(work), "--into", str(into)])
    clean(str(e.value))
    second = copy.deepcopy(GOOD)
    second["vds"]["value"] = 100
    for n, r in ((1, GOOD), (2, second)):
        (work / "reading{}.yaml".format(n)).write_text(yaml.safe_dump({"params": r}), encoding="utf-8")
    assert cli.main(["settle", str(work), "--into", str(into), "--lang", "zh"]) == 0  # 工作文件夹是英文的，就按英文走
    clean(capsys.readouterr().out.replace(str(into), "") + text(work / "todo.md"))
    assert "drain-source voltage rating (`vds`)" in text(work / "todo.md")


def test_select_and_help(capsys):
    d = os.path.join(ROOT, "designs", "drv-joint", "design.yaml")
    assert cli.main(["select", d, "half_bridge", "fet", "--lang", "en"]) == 0
    out = capsys.readouterr().out
    clean(out)
    assert "# Part selection: fet of half_bridge" in out and "## Good enough" in out
    with pytest.raises(SystemExit) as e:
        cli.main(["--lang", "en", "select", d, "nothing", "fet"])
    clean(str(e.value))
    for cmd in ("task", "settle", "bom", "select"):
        with pytest.raises(SystemExit):
            cli.main([cmd, "--help", "--lang", "en"])
        clean(capsys.readouterr().out)
