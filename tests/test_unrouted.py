"""没布通的板子：一句话说清楚，不给确认（12-28 当一回用户时主控通信板碰到）"""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MISS, GOOD = {"errors": 0, "unconnected": 1, "warnings": 3}, {"errors": 0, "unconnected": 0, "warnings": 3}


def drc(out, d):
    os.makedirs(os.path.join(out, "out"), exist_ok=True)
    with open(os.path.join(out, "out", "drc.json"), "w") as f:
        json.dump(d, f)


def test_an_unfinished_board_is_not_offered_for_confirmation(tmp_path, monkeypatch):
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
