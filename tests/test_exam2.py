# -*- coding: utf-8 -*-
"""新题的参考答案都走得到应有的结局：题本身有解。真模型的成绩另考，不在这里。"""

import os

import pytest
import yaml
from conftest import DESIGNS

from wqeda import parts
from wqeda.ai import loop

ROOT = os.path.dirname(DESIGNS)
with open(os.path.join(ROOT, "examples", "ai-design", "exam2.yaml"), encoding="utf-8") as f:
    CASES = yaml.safe_load(f)["cases"]


def test_twelve_new_questions():
    with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as f:
        old = {c["requirement"].strip() for c in yaml.safe_load(f)["cases"]}
    assert len(CASES) == 12 and sum(c["want"] == "ready" for c in CASES) == 8
    assert not old & {c["requirement"].strip() for c in CASES}


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_reference_answer_reaches_the_wanted_end(case):
    rec = loop.run(case["requirement"], lambda *_: case["answers"][0], loop.load_houses(ROOT), parts.Devices.load())
    assert rec["status"] == case["want"], rec["rounds"][-1]
