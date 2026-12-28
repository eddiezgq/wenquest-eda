"""自动布线碰运气：没布通就换个走法再来，几遍都不行就说清楚、不许确认（12-28 当一回用户时主控通信板碰到）"""

import importlib.util
import json
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MISS, GOOD = {"errors": 0, "unconnected": 1, "warnings": 3}, {"errors": 0, "unconnected": 0, "warnings": 3}


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location("ai_design", os.path.join(ROOT, "designs", "tools", "ai_design.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def drc(out, d):
    os.makedirs(os.path.join(out, "out"), exist_ok=True)
    with open(os.path.join(out, "out", "drc.json"), "w") as f:
        json.dump(d, f)


CASES = [([MISS, GOOD], 0, 2), ([GOOD], 0, 1), ([MISS] * 3, 1, 3), ([None], 1, 1)]


@pytest.mark.parametrize("runs, code, tries", CASES)
def test_route_again(tool, tmp_path, monkeypatch, runs, code, tries):
    path, seen = str(tmp_path / "design.yaml"), []
    with open(path, "w") as f:
        f.write("原来的")

    def call(cmd, env):
        with open(path) as f:
            assert f.read() == "原来的"  # 每遍都从头来
        seen.append(cmd[-1])
        with open(path, "w") as f:
            f.write("测试点写回来了")
        d = runs[len(seen) - 1]
        if d:
            drc(str(tmp_path), d)
        return 0 if d == GOOD else 1

    monkeypatch.setattr(tool.subprocess, "call", call)
    assert tool.lay(["--route"], path, str(tmp_path)) == code
    assert len(seen) == len(set(seen)) == tries  # 每遍走法不同


def test_an_unfinished_board_is_not_offered_for_confirmation(tmp_path, monkeypatch):
    import sys

    sys.path.insert(0, os.path.join(ROOT, "desktop"))
    from wq_desktop import core

    from wqeda import i18n

    c = core.Core(str(tmp_path))
    name = c.play_example("mc-comm")["id"]
    out = os.path.join(c.desk.work, name)

    def run(cmd, **kw):
        os.makedirs(os.path.join(out, "kicad"), exist_ok=True)
        with open(os.path.join(out, "kicad", name + ".kicad_pcb"), "w") as f:
            f.write("(kicad_pcb)")
        drc(out, MISS)
        return subprocess.CompletedProcess(cmd, 1, "一大段日志", "")

    monkeypatch.setattr(subprocess, "run", run)
    got = c.desk.make_board(name)
    assert not got["ok"] and "未连接 1" in got["why"] and "日志" not in got["why"]
    assert "1 unconnected" in i18n.en(got["why"]) and not i18n.CJK.search(i18n.en(got["why"]))
    assert c.design(name)["board"] is None
    with pytest.raises(core.ToolInputError):
        c.confirm(name, str(tmp_path), "Eddie")
    drc(out, GOOD)
    assert c.design(name)["board"]
