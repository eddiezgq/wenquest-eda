# -*- coding: utf-8 -*-
"""E7：全程演示的前半段和比对办法。布线、投产那半段要 KiCad 和 WenQuest，每周在 demo.yml 里真跑。"""

import copy
import json
import os

import pytest

pytest.importorskip("shapely")
from wqeda import model_io, parts
from wqeda.demo import __main__ as demo
from wqeda.mfg import __main__ as mfg
from wqeda.schema import design as D

ROOT = demo.ROOT
MC = os.path.join(ROOT, "designs", "mc-comm")


@pytest.mark.parametrize("name", demo.cases())
def test_recorded_answers_still_make_a_design(name):
    case = demo.load(name)
    rec = demo.think(case)
    assert rec["status"] == case["expect"]["status"] == "ready" and rec["count"]["fail"] == 0
    # 埋的错落在真有的单元上，而且确实改了
    bad = demo.spoil(copy.deepcopy(rec["design"]), case["wrong"])
    assert bad != rec["design"]


@pytest.mark.parametrize("name", demo.cases())
def test_expected_issue_points_at_the_planted_mistake(name):
    case = demo.load(name)
    f = case["expect"]["factory"]
    assert f["good"]["bad"] == 0 and f["good"]["issues"] == [] and f["wrong"]["bad"] == f["wrong"]["boards"]
    x = D.expand(demo.think(case)["design"])
    unit = {q["ref"]: q.get("unit") or q["block"] for q in x["parts"]}
    assert f["wrong"]["issues"] and all(r in unit for i in f["wrong"]["issues"] for r in i["refs"])


def test_a_mistake_that_changes_nothing_is_refused():
    doc = D.load_design(os.path.join(MC, "design.yaml"))
    with pytest.raises(ValueError, match="埋不了"):
        demo.spoil(doc, {"unit": "rs485_2", "param": "r_bias", "value": 390})
    with pytest.raises(ValueError, match="埋不了"):
        demo.spoil(doc, {"unit": "rs485_2", "param": "没有这一项", "value": 1})


def test_wrong_pack_differs_only_where_it_should(tmp_path, monkeypatch):
    board = model_io.load(os.path.join(MC, "report", "board-model.json.gz"))
    monkeypatch.setattr(demo.kicad, "read", lambda _: board)
    path = os.path.join(MC, "design.yaml")
    with open(
        demo.wrong_pack(path, "x", {"unit": "rs485_2", "param": "r_bias", "value": 680}, str(tmp_path)),
        encoding="utf-8",
    ) as f:
        bad = {t["code"]: t["nominal"] for t in json.load(f)["fct"]}
    good = {s["code"]: s["nominal"] for s in _pack(path, board, tmp_path / "good")["fct"]}
    assert {k for k in good if good[k] != bad[k]} == {"fct_rs485_2_idle_v"}


def _pack(path, board, out):
    mfg.write(str(out), mfg.build(path, board, parts.Devices.load()), path)
    with open(out / "产品包.json", encoding="utf-8") as f:
        return json.load(f)


def test_differ_names_what_changed():
    want = {"kicad": {"errors": 0}, "making": {"smt": 102}}
    assert demo.differ(want, {"kicad": {"errors": 0, "多的": 1}, "making": {"smt": 102}}) == []
    assert demo.differ(want, {"kicad": {"errors": 1}, "making": {}}) == [
        "kicad.errors：应当是 0，这次是 1",
        "making.smt：应当是 102，这次是 None",
    ]
