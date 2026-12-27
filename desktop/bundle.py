# -*- coding: utf-8 -*-
"""把引擎收成一个文件夹（E5 第 2 步）：python desktop/bundle.py 输出文件夹 [安装包版本号]

只带跑起来要的：wqeda、器件库、符号封装、三块样板的设计描述、出图程序、例子、面板。
第三方库另装进 lib/（见 requirements.txt）。
用 KiCad 自带的 Python 运行，电脑上不用装 Python。"""

from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKE = [
    "wqeda",
    "parts",
    "mcp_server",
    "desktop/wq_desktop",
    "desktop/help/zh",
    "desktop/help/en",
    "desktop/wq-library.cmd",
    "desktop/library-shell.cmd",
    "examples/factories",
    "examples/ai-design/cases.yaml",
    "examples/demo",
    "designs/tools",
    "designs/libs",
    "designs/drv-joint/design.yaml",
    "designs/drv-joint/kicad/drv-joint.kicad_pcb",
    "designs/drv-joint/kicad/drv-joint.kicad_pro",
    "designs/drv-joint-b/variant.yaml",
    "designs/ctrl-ls/design.yaml",
    "designs/ctrl-ls/safety.yaml",
    "designs/mc-comm/design.yaml",
    "designs/mc-comm/parts.yaml",
]


def main(out, release=None):
    if os.path.exists(out):
        raise SystemExit("{} 已经有了，先删掉".format(out))
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", ".route")
    for p in TAKE:
        a, b = os.path.join(ROOT, p), os.path.join(out, p)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        if os.path.isdir(a):
            shutil.copytree(a, b, ignore=skip)
        else:
            shutil.copy2(a, b)
    if release:
        with open(os.path.join(out, "desktop", "RELEASE"), "w", encoding="utf-8") as f:
            f.write(release)
    n = sum(len(fs) for _, _, fs in os.walk(out))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("{} 个文件，{:.1f} MB".format(n, size / 1e6))


if __name__ == "__main__":
    main(*sys.argv[1:3])
