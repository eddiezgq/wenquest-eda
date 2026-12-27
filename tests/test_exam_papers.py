# -*- coding: utf-8 -*-
"""新题的参考答案都走得到应有的结局：题本身有解。真模型的成绩另考，不在这里。"""

import os

import pytest
import yaml
from conftest import DESIGNS

from wqeda import parts
from wqeda.ai import loop

ROOT = os.path.dirname(DESIGNS)


def paper(name):
    with open(os.path.join(ROOT, "examples", "ai-design", name + ".yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)["cases"]


PAPERS = {n: paper(n) for n in ("cases", "exam2", "exam3", "exam4")}
CASES = [c for n in ("exam2", "exam3", "exam4") for c in PAPERS[n]]


def test_no_question_is_used_twice():
    assert len(PAPERS["exam2"]) == 12 and sum(c["want"] == "ready" for c in PAPERS["exam2"]) == 8
    assert len(PAPERS["exam3"]) == 6 and sum(c["want"] == "ready" for c in PAPERS["exam3"]) == 3
    assert [c["want"] for c in PAPERS["exam4"]] == ["ready", "ready", "ready", "ask", "cannot", "ask"]
    every = [c["requirement"].strip() for p in PAPERS.values() for c in p]
    assert len(set(every)) == len(every)


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_reference_answer_reaches_the_wanted_end(case):
    rec = loop.run(case["requirement"], lambda *_: case["answers"][0], loop.load_houses(ROOT), parts.Devices.load())
    assert rec["status"] == case["want"], rec["rounds"][-1]
