# -*- coding: utf-8 -*-
"""E4 第 2、3 步：自主设计的回答核对和流程。不调真模型，回答是录好的。"""

import copy
import json
import os

import pytest
import yaml

from wqeda import parts
from wqeda.ai import loop, plan
from wqeda.blocks import docs
from wqeda.schema import design

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as _f:
    BOOK = yaml.safe_load(_f)
with open(os.path.join(ROOT, "examples", "ai-design", "power.yaml"), encoding="utf-8") as _f:
    POWER = yaml.safe_load(_f)
CASES = {c["key"]: c for b in (BOOK, POWER) for c in b["cases"]}


@pytest.fixture(scope="module")
def houses():
    return loop.load_houses(ROOT)


@pytest.fixture(scope="module")
def dev():
    return parts.Devices.load()


def _run(case, houses, dev):
    seen, left = [], iter(case["answers"])

    def model(requirement, catalog, feedback):
        seen.append(feedback)
        return next(left)

    return loop.run(case["requirement"], model, houses, dev, case["key"], by=case.get("by", BOOK["by"])), seen


def _check(houses, dev, change, key="remote-io", requirement=None):
    a = copy.deepcopy(CASES[key]["answers"][0])
    change(a)
    return plan.check(a, requirement or CASES[key]["requirement"], houses, dev)


def _reasons(rep):
    return "；".join(r["reason"] for r in rep["rejected"])


@pytest.mark.parametrize("key", list(CASES))
def test_the_story_ends_as_it_should(key, houses, dev):
    rec, _ = _run(CASES[key], houses, dev)
    assert rec["status"] == CASES[key]["want"]
    assert len(rec["rounds"]) == len(CASES[key]["answers"])
    if rec["status"] == "ready":
        assert design.validate_design(rec["design"]) == [] and rec["count"]["fail"] == 0
        assert "AI 起草" in rec["design"]["notice"]
    else:
        assert rec["design"] is None
    assert loop.replay(rec, houses, dev) == rec
    text = loop.summary(rec)
    assert CASES[key].get("by", BOOK["by"]) in text and loop.WORDS[rec["status"]] in text


def test_same_blocks_as_people_chose(houses, dev):
    rec, _ = _run(CASES["mc-comm"], houses, dev)

    def kinds(d):
        return sorted(u["type"] for b in d["blocks"] for u in b["units"])

    assert kinds(rec["design"]) == kinds(houses["mc-comm"])
    a, b = ({q["ref"]: (q["value"], q["fp"]) for q in design.all_parts(d)} for d in (rec["design"], houses["mc-comm"]))
    assert a == b


def test_it_repairs_itself_and_is_told_what_it_may_change(houses, dev):
    rec, seen = _run(CASES["drive-60v"], houses, dev)
    assert [f["id"] for f in rec["rounds"][0]["fails"]] == ["bus_input.c_bus_v", "aux_supply.d_v"]
    assert seen[0] is None and "c_bus_v" in seen[1]["fails"][0]["can_change"]
    assert rec["rounds"][1]["fails"] == []


def test_three_rounds_then_it_stops(houses, dev):
    c = CASES["drive-60v"]
    rec = loop.run(c["requirement"], lambda *_: c["answers"][0], houses, dev)
    assert rec["status"] == "stuck" and len(rec["rounds"]) == 3 and "不通过 母线电容耐压" in loop.summary(rec)


def test_the_requirement_cannot_be_talked_down(houses, dev):
    """改不到合格时，把需求改小、把检查限值放宽，都不行"""
    first = CASES["drive-60v"]["answers"][0]
    req = CASES["drive-60v"]["requirement"] + "也可能用 48 V 的电池。"
    lower = copy.deepcopy(first)
    lower["spec"][0].update(value=48, quote="也可能用 48 V 的电池")
    answers = iter([first, lower, lower])
    rec = loop.run(req, lambda *_: next(answers), houses, dev)
    assert rec["status"] == "stuck" and "不许改" in _reasons(rec["rounds"][1])

    def spec(k, v):
        return lambda a: a["spec"].append({"key": k, "value": v, "quote": "24 V 供电"})

    assert "不由 AI 定" in _reasons(_check(houses, dev, spec("derating", 1.0)))

    def limit(a):
        a["blocks"][5]["params"].append({"key": "v_on_min", "value": 9.0, "why": "放宽一点"})

    assert "引用的话不在需求里" in _reasons(_check(houses, dev, limit))


def _param(i, **kw):
    return lambda a: a["blocks"][i].setdefault("params", []).append(kw)


@pytest.mark.parametrize(
    "change, why",
    [
        (lambda a: a["spec"][0].update(value=36), "没有这个数"),
        (lambda a: a["spec"][0].update(quote="供电电压是 24 V"), "引用的话不在需求里"),
        (lambda a: a["spec"][0].update(value=400, quote="24 V 供电"), "超出现在支持的范围"),
        (lambda a: a["blocks"].append({"type": "wifi_module", "count": 1, "quote": "RS-485"}), "没有这种功能块"),
        (lambda a: a["blocks"].append({"type": "can", "count": 1, "why": "顺手加一路"}), "引用的话不在需求里"),
        (lambda a: a["blocks"][4].update(count=3), "没有这个数"),
        (lambda a: a["blocks"][4].update(count=99), "个数应是"),
        (lambda a: a["blocks"].pop(4), "没放这种块"),
        (_param(5, key="fet", value="SI2302", why="便宜"), "库里没有这个型号"),
        (_param(4, key="v_idle_min", value=0.05, why="好通过"), "引用的话不在需求里"),
        (_param(1, key="v_ref", value=0.8, why="凑整"), "这个参数不由 AI 改"),
        (_param(3, key="pin_map", value={"8": "TX"}, why="我来分"), "这个参数不由 AI 改"),
        (_param(5, key="r_top", value="很大", why="试试"), "写法应和现用的"),
        (_param(5, key="r_top", value="47k"), "要写为什么"),
        (_param(4, key="r_bias", value=-5, why="试试"), "大于 0"),
        (_param(4, key="r_bias", value=1e9, why="试试"), "两个数量级"),
        (lambda a: a["blocks"][5]["params"][0].update(value=["1", "1"]), "不重复"),
        (lambda a: a["blocks"][5]["params"][0]["value"].pop(), "没有这个数"),
        (lambda a: a.update(blocks="全都要"), "应是一列条目"),
    ],
)
def test_made_up_things_never_get_in(change, why, houses, dev):
    rep = _check(houses, dev, change)
    assert rep["status"] == "rejected" and why in _reasons(rep) and rep["picks"] == []


def test_nonsense_is_not_a_crash(houses, dev):
    for a in (None, [], "好的", {}, {"spec": None, "blocks": []}, {"blocks": [{"type": None}]}, {"blocks": [3]}):
        assert plan.check(a, "24 V 的板子", houses, dev)["status"] == "rejected"


def test_what_we_cannot_do_is_caught_even_if_the_model_is_silent(houses, dev):
    rep = _check(houses, dev, lambda a: a.pop("unsupported"), "ethernet")
    assert rep["status"] == "cannot" and rep["cannot"][0]["what"] == "以太网"
    # 反过来：明明有块能做，却说做不了，也退回
    rep = _check(houses, dev, lambda a: a.update(unsupported=[{"what": "RS-485", "quote": "RS-485 远程输入输出站"}]))
    assert "有功能块能做" in _reasons(rep)


def test_things_said_not_to_do_are_left_out(houses, dev):
    req = CASES["remote-io"]["requirement"] + "不要 CAN，不要以太网。"

    def skip(a):
        a["skipped"] = [{"type": t, "quote": "不要 CAN，不要以太网", "why": "需求说不要"} for t in ("can", "以太网")]

    assert _check(houses, dev, skip, requirement=req)["status"] == "ok"
    assert _check(houses, dev, lambda a: None, requirement=req)["status"] == "cannot"


def test_chinese_numbers_count():
    assert plan._has_number(12, "十二路输入") and plan._has_number(2, "两路") and plan._has_number(20, "二十路")
    assert not plan._has_number(3, "两路") and not plan._has_number(4, "24 V")


def test_rules_only_name_real_things(houses, dev):
    r, d = plan.rules(), docs.load()
    for how in ("asked", "free"):
        for t, ks in r[how].items():
            assert set(ks) <= set(d[t]["params"]), t
    for t in r["asked"]:
        assert not set(r["asked"][t]) & set(r["free"].get(t, [])), t
    assert set(r["support"]) | set(r["mains"]) | set(r["words"]) <= set(d)
    assert set(d) - set(r["support"]) - set(r["words"]) == {"sensor_inputs", "panel_iso"}  # 只在缝纫机控制器里用
    cat = plan.catalog(houses, dev)
    assert {b["type"] for b in cat["blocks"]} == set(d)


@pytest.mark.parametrize("key", list(CASES))
def test_kept_records_replay_to_the_letter(key, houses, dev):
    """仓库里存的记录重放一遍，一字不差；对不上就重新运行 designs/tools/ai_design.py"""
    with open(os.path.join(ROOT, "examples", "ai-design", "out", key, "record.json"), encoding="utf-8") as f:
        kept = json.load(f)
    again = loop.replay(kept, houses, dev)
    assert json.loads(json.dumps(again, ensure_ascii=False)) == kept
