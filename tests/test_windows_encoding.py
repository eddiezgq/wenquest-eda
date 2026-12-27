"""英文 Windows 的默认编码写不了中文，引擎照样要出得了板子（12-27 Eddie：点“出板子”报 Traceback）"""

import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_a_board_on_an_english_windows(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
    env["PYTHONIOENCODING"] = "cp1252"  # 英文 Windows 上标准输出就是这个编码
    p = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "desktop", "wq_desktop"), "--no-browser", "--work", str(tmp_path)],
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        base, token = json.loads(p.stdout.readline())["url"].split("/#")

        def call(path, **q):
            r = urllib.request.Request(base + path, json.dumps(q).encode(), {"X-WQ-Token": token})
            with urllib.request.urlopen(r, timeout=60) as f:
                return json.load(f)

        d = call("/api/design/example", key="drive-36v")
        job = call("/api/design/board", id=d["id"])
        while job["state"] == "running":
            time.sleep(0.5)
            job = call("/api/job", id=job["id"])
        said = json.dumps(job, ensure_ascii=False)
        assert "UnicodeEncodeError" not in said and "UnicodeDecodeError" not in said
        # 没装 KiCad 的机器出不了板，但中文那行要打得出来、读得回来
        assert job["result"]["ok"] or "没有不通过" in job["result"]["why"], said
    finally:
        p.kill()
