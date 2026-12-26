# -*- coding: utf-8 -*-
"""走一遍桌面版的整条路（E5 验收用）：python smoke.py <引擎文件夹> <运行它的 python> <输出文件夹>

放例子 → 出板子 → 检查 → 确认进工程文件夹 → 导出资料包。每一步都经本机接口，和面板点按钮一样。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request


def main(app, py, out):
    out = os.path.abspath(out)
    proj = os.path.join(out, "我的工程")  # 故意带中文
    os.makedirs(proj, exist_ok=True)
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([os.path.join(app, "desktop"), app, os.path.join(app, "lib")]),
        "PYTHONUTF8": "1",
        "PYTHONNOUSERSITE": "1",
    }
    p = subprocess.Popen(
        [py, "-m", "wq_desktop", "--no-browser", "--work", os.path.join(out, "work")],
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

        print("引擎", call("/api/state"))
        d = call("/api/design/example", key="remote-io")
        print("例子", d["status"], d["count"])
        job, t0 = call("/api/design/board", id=d["id"]), time.time()
        while job["state"] == "running":
            time.sleep(3)
            job = call("/api/job", id=job["id"])
        print("出板子 {:.0f} 秒".format(time.time() - t0), json.dumps(job, ensure_ascii=False))
        if job["state"] != "done" or not job["result"]["ok"]:
            raise SystemExit("板子没出成")
        put = call("/api/design/confirm", id=d["id"], folder=proj, person="验收")
        got = call("/api/check", path=put["board"])
        print("检查", got["count"])
        pack = call("/api/export", board=put["board"])
        print("资料包", os.path.getsize(pack["file"]), pack["count"])
        with open(put["board"], "rb") as f:
            print("板子文件 sha256（换行统一后）", hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest())
        if got["count"]["fail"] or pack["count"]["fail"]:
            raise SystemExit("有不通过")
    finally:
        p.kill()
    print("整条路走通")


if __name__ == "__main__":
    main(*sys.argv[1:4])
