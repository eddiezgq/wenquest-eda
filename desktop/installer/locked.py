# -*- coding: utf-8 -*-
"""装好、没填授权码：状态能看，别的都不给做（accept.ps1 用）：python locked.py <安装文件夹>"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

app = os.path.join(sys.argv[1], "wenquest", "desktop", "wq_desktop")
p = subprocess.Popen(
    [os.path.join(sys.argv[1], "bin", "pythonw.exe"), app, "--no-browser", "--work", tempfile.mkdtemp()],
    stdout=subprocess.PIPE,
    text=True,
)
try:
    base, token = json.loads(p.stdout.readline())["url"].split("/#")

    def call(path, body=None):
        r = urllib.request.Request(base + path, json.dumps(body or {}).encode(), {"X-WQ-Token": token})
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                return f.status, json.load(f)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    code, s = call("/api/state")
    print("版本", s["release"], "授权", s["licence"])
    assert code == 200 and s["licence"]["need"] and not s["licence"]["ok"]
    assert call("/api/examples")[0] == 403 and call("/api/library")[0] == 403
    assert call("/api/licence", {"code": "WQ1.e30.e30"})[0] == 400
finally:
    p.kill()
