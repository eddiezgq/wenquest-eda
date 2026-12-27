# -*- coding: utf-8 -*-
"""资料包英文版（E8 第 3 步）：四块样板、两块演示板的计算书和生产表，程序写的话一句不剩中文，数一个不变。

留中文的只有资料：设计里人写的说明、规格书原名和厂家名。"""

import csv
import html
import io
import os
import re
import zipfile

import pytest

from wqeda import calcbook, i18n, parts
from wqeda.mfg import __main__ as mfg
from wqeda.mfg import fct, ict, place
from wqeda.readers import kicad

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM = re.compile(r"\d+(?:\.\d+)?")
NODE = re.compile(">([^<]+)<")
BOARDS = ["drv-joint/design", "drv-joint-b/variant", "ctrl-ls/design", "mc-comm/design"]


def flat(s):
    return re.sub(r"\s+", "", html.unescape(s))


def given():
    """资料：器件库、三块板的设计描述里的原文"""
    out = []
    for top in ("parts", "designs"):
        for d, _, fs in os.walk(os.path.join(ROOT, top)):
            for n in fs:
                if n.endswith(".yaml"):
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        out.append(flat(f.read()).replace('"', "").replace("'", ""))
    return "\n".join(out)


GIVEN = given()


def leftover(cell):
    """一格里没译出来、又不是资料的"""
    bad = []
    for s in re.split("[；：]", cell):
        for run in re.findall("[\u3400-\u9fff]{2,}", i18n.en_cell(s)):
            if run not in GIVEN:
                bad.append(s)
    return bad


def same_numbers(zh, en):
    assert not set(NUM.findall(en)) - set(NUM.findall(zh)), (zh, en)


@pytest.mark.parametrize("name", BOARDS)
def test_calculations(name):
    page = calcbook.to_html(calcbook.build(os.path.join(ROOT, "designs", name + ".yaml"), sim=True))
    got = i18n.en_html(page)
    zh, en = ([html.unescape(x) for x in NODE.findall(p.split("</style>")[1])] for p in (page, got))
    assert len(zh) == len(en) and re.sub(">[^<]+<", "><", got).split("</style>")[1] == re.sub(
        ">[^<]+<", "><", page
    ).split("</style>")[1]
    bad = []
    for a, b in zip(zh, en, strict=True):
        if a == b:
            bad += [] if flat(a) in GIVEN else leftover(a)
        else:
            same_numbers(a, b)
    assert bad == []


@pytest.mark.parametrize("name", BOARDS)
def test_production_tables(name):
    pytest.importorskip("pcbnew")  # 没装 KiCad 的跳过，kicad.yml 里跑
    folder = os.path.join(ROOT, "designs", name.split("/")[0], "kicad")
    pcb = os.path.join(folder, name.split("/")[0] + ".kicad_pcb")
    m = mfg.build(os.path.join(ROOT, "designs", name + ".yaml"), kicad.read(pcb), parts.Devices.load())
    tables = (fct.to_csv(m["fct"]), ict.tests_csv(m["ict"]), ict.nets_csv(m["ict"]), place.to_csv(m["place"]))
    check_tables(tables)


def check_tables(tables):
    for text in tables:
        zh, en = (list(csv.reader(io.StringIO(t))) for t in (text, i18n.en_csv(text)))
        assert [len(r) for r in zh] == [len(r) for r in en]
        for a, b in zip((c for r in zh for c in r), (c for r in en for c in r), strict=True):
            assert not i18n.CJK.search(b), b
            same_numbers(a, b)


def test_the_sample_package():
    """演示板：AI 选块出的，随包带的样例"""
    path = os.path.join(ROOT, "examples", "demo", "样例", "温室控制_资料包.zip")
    with zipfile.ZipFile(path) as z:
        check_tables([z.read(n).decode("utf-8") for n in z.namelist() if "生产资料" in n and n.endswith(".csv")])


def test_text_that_cannot_be_translated_stays():
    assert i18n.en_cell("上限估计；没见过的一句话") == "upper estimate; 没见过的一句话"
    assert i18n.en_html("<p a='空载'>空载</p>") == "<p a='空载'>no load</p>"
