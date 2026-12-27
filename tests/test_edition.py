# -*- coding: utf-8 -*-
"""国内版（E8）：没有 Claude 的程序和字样，AI 只剩 DeepSeek；例子、面板照常能用。国际版一样不少。"""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "desktop"))
import bundle  # noqa: E402

ASK = """
import json, sys, tempfile
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/desktop"]
from wq_desktop import ai, core
c = core.Core(tempfile.mkdtemp())
got = c.play_example("greenhouse")
one = c.ai_key(next(iter(ai.MODELS)), "k" * 30)
print(json.dumps({"by": got["by"], "names": one["names"], "use": one["use"], "region": one["region"]}))
"""


def ask(folder):
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", TZ="America/New_York")
    p = subprocess.run([sys.executable, "-c", ASK, str(folder)], capture_output=True, text=True, env=env, cwd=folder)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().split("\n")[-1])


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    d = tmp_path_factory.mktemp("ed")
    bundle.main(str(d / "intl"), "9.9.9")
    bundle.main(str(d / "cn"), "9.9.9", "cn")
    return d


def test_china_edition_has_no_other_provider(two):
    assert bundle.scan(two / "cn") == []
    got = ask(two / "cn")
    assert got["names"] == {"deepseek": "DeepSeek"} and got["use"] == "deepseek"
    assert got["region"] == "cn"  # 看的是包里的记号，不是电脑的时区
    assert got["by"] == bundle.RECORDED


def test_international_edition_is_unchanged(two):
    got = ask(two / "intl")
    assert sorted(got["names"]) == ["claude", "deepseek"] and got["region"] == "intl"
    assert "Claude" in got["by"]  # 例子是谁答的，照实写
    assert not (two / "intl" / "desktop" / "EDITION").exists()

    def files(a):
        return {os.path.relpath(os.path.join(d, n), a) for d, _, fs in os.walk(a) for n in fs}

    a, b = files(two / "intl"), files(two / "cn")
    assert {p.replace(os.sep, "/") for p in a ^ b} == {"desktop/EDITION", "desktop/wq_desktop/ai_intl.py"}


def test_a_leftover_stops_the_package(two, tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.bin").write_bytes(b"\x00\xffapi.ANTHROPIC.com")
    (tmp_path / "x" / "ok.txt").write_text("DeepSeek", encoding="utf-8")
    assert bundle.scan(tmp_path) == [os.path.join("x", "a.bin")]


def test_china_examples_are_the_same_questions_answered_by_deepseek(two):
    """换的只有回答和出处；每条都走到该有的结局，点名的块一个不少"""
    import yaml

    from wqeda import parts
    from wqeda.ai import loop

    houses, dev = loop.load_houses(ROOT), parts.Devices.load()

    def read(d, p):
        with open(os.path.join(d, "examples", p), encoding="utf-8") as f:
            return yaml.safe_load(f)

    def run(c):
        left = iter(c["answers"])
        return loop.run(c["requirement"], lambda *_: next(left), houses, dev)

    def kinds(rec):
        return rec["design"] and sorted(u["type"] for b in rec["design"]["blocks"] for u in b["units"])

    pairs = list(zip(*(read(two / e, "ai-design/cases.yaml")["cases"] for e in ("intl", "cn")), strict=True))
    pairs += [tuple(read(two / e, "demo/{}.yaml".format(n)) for e in ("intl", "cn")) for n in ("greenhouse", "packing")]
    for a, b in pairs:
        assert {k: v for k, v in a.items() if k not in ("by", "answers")} == {
            k: v for k, v in b.items() if k not in ("by", "answers")
        }
        assert a["answers"] != b["answers"]
        x, y = run(a), run(b)
        assert x["status"] == y["status"] and kinds(x) == kinds(y)
