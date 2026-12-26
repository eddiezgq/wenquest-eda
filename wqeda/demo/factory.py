# -*- coding: utf-8 -*-
"""演示的后半段（E7）：产品包投进 WenQuest 的虚拟电路板厂，先投装错的、看它起不起草问题单，再投改好的。

在工厂清单的临时拷贝里做，不动那个仓库的任何文件，不要数据库。读数是仿真值，不是真机数据。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

N = 10  # 每批投几块；连着 5 块同一项不合格才起草

# 在子进程里跑工厂的仿真引擎：它读环境变量里的清单，一个进程只认一份
SIM = r"""
import json, sys
sys.path[:0] = sys.argv[1:3]
import wqbus
from sim.engine import Engine, routing_for, OP_UNITS
item, n, out = sys.argv[3], int(sys.argv[4]), []
class Clock:
    t = 0.0
    def now(self):
        return self.t
clock = Clock()
eng = Engine(lambda tp, ty, src, data, corr: out.append((ty, data)), clock,
             mode="teach", auto_start=True, seed=7, status_every_s=1e9)
eng.set_reliability(0)
ops = routing_for(item)
for op, _ in ops:
    order = {"command": "dispatch", "work_order": "WO-1", "operation": op, "qty": n, "item": item, "routing": ops}
    ok, why = eng.command(OP_UNITS[op][0], order, "WO-1")
    assert ok, why
while eng.q and clock.t < 60 * 86400:
    clock.t = max(clock.t, eng.next_event_time())
    eng.run_due()
print(json.dumps([d for ty, d in out if ty == "quality.measurement"], ensure_ascii=False))
"""


class Records:
    """问题单程序要的那一点数据库：按顺序给测量记录，单子一张没有"""

    def __init__(self, rows):
        self.rows = [{"_seq": i, "data": d} for i, d in enumerate(rows)]

    def messages(self, *_a, order="asc", limit=None, **_k):
        return (self.rows[::-1] if order == "desc" else self.rows)[:limit]

    def q(self, *_):
        return []


def _batch(home, plant, name):
    env = {**os.environ, "WQ_PLANT_FILE": plant}
    dig = os.path.join(home, "digital")
    r = subprocess.run(
        [sys.executable, "-c", SIM, dig, home, name, str(N)], capture_output=True, text=True, env=env, cwd=dig
    )
    if r.returncode:
        raise RuntimeError("虚拟工厂没跑起来：" + r.stderr[-1500:])
    return json.loads(r.stdout)


def ticket(draft):
    """起草的问题单 → 能在面板里打开的一张（wqeda.issue/1.0）。演示里没有人确认，照实写"""
    d = {k: v for k, v in draft.items() if k != "after_seq"}
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    return {**d, "id": draft["board"] + "-演示", "ts": now, "state": "open", "confirmed_by": "演示程序（没有人确认）"}


def run(repo, good, wrong, out=None):
    """repo：WenQuest 仓库；good、wrong：两份产品包的路径；out：问题单写到哪 → 两批的结果"""
    home = os.path.join(os.path.abspath(repo), "factory")
    for p in (home, os.path.join(home, "digital")):
        if p not in sys.path:
            sys.path.insert(0, p)
    from factory import board_pack
    from hub import board_issue

    with tempfile.TemporaryDirectory() as tmp:
        plant = os.path.join(tmp, "wenquest-pcb.yaml")
        shutil.copy(os.path.join(home, "plants", "wenquest-pcb.yaml"), plant)
        got = {}
        for key, built in (("wrong", wrong), ("good", None)):
            _, made = board_pack.add(good, plant, built)
            b = made["board"]
            board_issue._plant = lambda b=b: {b["name"]: b}
            o = board_issue.overview(Records(_batch(home, plant, b["name"])), "teach")[0]
            for i, d in enumerate(o["drafts"] if out else [], 1):
                with open(os.path.join(out, "问题单{}.json".format(i)), "w", encoding="utf-8") as f:
                    json.dump(ticket(d), f, ensure_ascii=False, indent=1)
            got[key] = {
                "boards": o["boards"],
                "bad": o["bad"],
                "state": b["state"],
                "pending": [w["name"] for w in b["pending"]],
                "issues": [
                    {
                        "code": d["test"]["code"],
                        "name": d["test"]["name"],
                        "lo": d["test"]["lo"],
                        "hi": d["test"]["hi"],
                        "read": d["measured"][-1]["value"],
                        "unit_id": d["unit_id"],
                        "refs": d["refs"],
                        "tests": d["test"]["tests"],
                    }
                    for d in o["drafts"]
                ],
            }
        return got
