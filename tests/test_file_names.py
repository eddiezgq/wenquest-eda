# -*- coding: utf-8 -*-
"""仓库里的文件名在 Windows 上都能用（E5 第 1 步：有个 aux.kicad_sch，Windows 上整个仓库取不下来）。"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".git", ".route", "__pycache__", ".pytest_cache", ".ruff_cache"}


def test_names_work_on_windows():
    bad = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for f in dirs + files:
            if re.match(r"(?i)(aux|con|nul|prn|com[1-9]|lpt[1-9])(\.|$)", f) or re.search(r'[<>:"|?*\\]|[ .]$', f):
                bad.append(os.path.join(d, f))
        if len({f.lower() for f in dirs + files}) != len(dirs + files):
            bad.append("{}：只差大小写的重名".format(d))
    assert bad == []
