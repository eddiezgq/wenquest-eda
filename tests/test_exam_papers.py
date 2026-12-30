# -*- coding: utf-8 -*-
"""新题的参考答案都走得到应有的结局：题本身有解。真模型的成绩另考，不在这里。"""

import copy
import os
import sys

import pytest
import yaml
from conftest import DESIGNS

from wqeda import parts
from wqeda.ai import loop

ROOT = os.path.dirname(DESIGNS)


def paper(name):
    with open(os.path.join(ROOT, "examples", "ai-design", name + ".yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)["cases"]


PAPERS = {n: paper(n) for n in ("cases", "exam2", "exam3", "exam4", "exam5", "exam6")}
CASES = [c for n in ("exam2", "exam3", "exam4", "exam5", "exam6") for c in PAPERS[n]]


def test_no_question_is_used_twice():
    assert len(PAPERS["exam2"]) == 12 and sum(c["want"] == "ready" for c in PAPERS["exam2"]) == 8
    assert len(PAPERS["exam3"]) == 6 and sum(c["want"] == "ready" for c in PAPERS["exam3"]) == 3
    assert [c["want"] for c in PAPERS["exam4"]] == ["ready", "ready", "ready", "ask", "cannot", "ask"]
    assert [c["want"] for c in PAPERS["exam5"]] == ["ready", "ask", "cannot"]
    assert [c["want"] for c in PAPERS["exam6"]] == ["ready", "ask", "cannot"]
    every = [c["requirement"].strip() for p in PAPERS.values() for c in p]
    assert len(set(every)) == len(every)


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_reference_answer_reaches_the_wanted_end(case):
    rec = loop.run(case["requirement"], lambda *_: case["answers"][0], loop.load_houses(ROOT), parts.Devices.load())
    assert rec["status"] == case["want"], rec["rounds"][-1]


def test_a_missing_output_is_marked_wrong(monkeypatch):
    """两路 5 V 只放一路：程序现在会退回（ADR-0021）。这里把那道关掉，阅卷自己也必须判错"""
    from wqeda.ai import outputs

    monkeypatch.setattr(outputs, "missing", lambda *_: [])
    sys.path.insert(0, os.path.join(ROOT, "desktop"))
    import exam

    case = PAPERS["exam5"][0]
    short = copy.deepcopy(case["answers"][0])
    next(b for b in short["blocks"] if b["type"] == "dc_output")["count"] = 1

    class Fake:
        spent = 0.0

        def __init__(self, ans):
            self.ans = ans

        def by(self):
            return "测试"

        def __call__(self, *_):
            return self.ans

    for ans, ok in ((case["answers"][0], True), (short, False)):
        rows, _ = exam.exam(Fake(ans), 1, loop.load_houses(ROOT), parts.Devices.load(), [case])
        assert rows[0]["got"] == "ready" and rows[0]["ok"] is ok
        assert ("对不上" in exam.text(rows, Fake(ans), 1)) is not ok
