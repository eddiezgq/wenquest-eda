# -*- coding: utf-8 -*-
"""走一遍桌面版的整条路（E5 验收用）：python smoke.py <引擎文件夹> <运行它的 python> <输出文件夹>

放例子 → 出板子 → 检查 → 确认进工程文件夹 → 导出资料包。每一步都经本机接口，和面板点按钮一样。
再把教学实验（docs/帮助/教学实验_从一句话到一块板.md）从头做一遍，和里面写的答案对。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request


def lesson(call, make, app, proj):
    """教学实验第 2–6 步。数和帮助里“老师用”的答案一致，改一边就要改另一边"""
    d = call("/api/design/example", key="greenhouse")
    make(d["id"])
    put = call("/api/design/confirm", id=d["id"], folder=proj, person="学生")
    pcb, text = put["board"], os.path.join(put["folder"], "design.yaml")

    def fails():
        got = call("/api/check", path=pcb)
        return got["count"], [r["key"] for r in got["rows"] if r["status"] == "fail"]

    with open(os.path.join(app, "examples", "demo", "样例", "温室控制_问题单.json"), encoding="utf-8") as f:
        issue = json.load(f)
    with open(text, encoding="utf-8") as f:
        good = f.read()
    first = fails()
    ask = call("/api/issue", issue=issue, path=pcb)["now"]
    with open(text, "w", encoding="utf-8") as f:
        f.write(good.replace("r_bias: 390", "r_bias: 680"))
    second = fails()
    bad = call("/api/issue", issue=issue, path=pcb)["now"]
    with open(text, "w", encoding="utf-8") as f:
        f.write(good)
    print("教学实验", first, ask, second, bad)
    right = first[1] == [] and ask["ok"] and second[1] == ["rs485.v_idle"] and not bad["ok"] and fails() == first
    if not right or [round(q["value"], 2) for q in (ask, bad)] != [0.24, 0.14]:
        raise SystemExit("教学实验和帮助里写的对不上")
    if call("/api/export", board=pcb)["count"]["fail"]:
        raise SystemExit("教学实验导出有不通过")


def main(app, py, out):
    out = os.path.abspath(out)
    proj = os.path.join(out, "我的工程")  # 故意带中文
    os.makedirs(proj, exist_ok=True)
    # 和用户点图标打开时一样：不替引擎开 UTF-8。12-27 就是这里开了，英文 Windows 上出不了板子没查出来
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env["PYTHONNOUSERSITE"] = "1"
    p = subprocess.Popen(
        [py, os.path.join(app, "desktop", "wq_desktop"), "--no-browser", "--work", os.path.join(out, "work")],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    try:
        base, token = json.loads(p.stdout.readline())["url"].split("/#")

        def call(where, /, **q):
            r = urllib.request.Request(base + where, json.dumps(q).encode(), {"X-WQ-Token": token})
            try:
                with urllib.request.urlopen(r, timeout=900) as f:
                    return json.load(f)
            except urllib.error.HTTPError as e:
                raise SystemExit("{} 不行：{}".format(where, e.read().decode("utf-8")[:1500])) from None

        def make(name):
            job, t0 = call("/api/design/board", id=name), time.time()
            while job["state"] == "running":
                time.sleep(3)
                job = call("/api/job", id=job["id"])
            print("出板子 {:.0f} 秒".format(time.time() - t0), json.dumps(job, ensure_ascii=False))
            if job["state"] != "done" or not job["result"]["ok"]:
                raise SystemExit("板子没出成")

        print("引擎", call("/api/state"))
        d = call("/api/design/example", key="remote-io")
        print("例子", d["status"], d["count"])
        make(d["id"])
        put = call("/api/design/confirm", id=d["id"], folder=proj, person="验收")
        got = call("/api/check", path=put["board"])
        print("检查", got["count"])
        pack = call("/api/export", board=put["board"])
        print("资料包", os.path.getsize(pack["file"]), pack["count"])
        with open(put["board"], "rb") as f:
            print("板子文件 sha256（换行统一后）", hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest())
        if got["count"]["fail"] or pack["count"]["fail"]:
            raise SystemExit("有不通过")
        lesson(call, make, app, proj)
    finally:
        p.kill()
    print("整条路走通")


if __name__ == "__main__":
    main(*sys.argv[1:4])
