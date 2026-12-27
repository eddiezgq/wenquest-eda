# -*- coding: utf-8 -*-
"""把引擎收成一个文件夹（E5 第 2 步）：python desktop/bundle.py 输出文件夹 [安装包版本号] [--edition cn]

只带跑起来要的：wqeda、器件库、符号封装、三块样板的设计描述、出图程序、例子、面板。
第三方库另装进 lib/（见 requirements.txt）。
用 KiCad 自带的 Python 运行，电脑上不用装 Python。

--edition cn 是国内版（E8）：不带 ai_intl.py，AI 只剩 DeepSeek；收完再扫一遍，还有那家的名字就不出包。"""

from __future__ import annotations

import argparse
import os
import re
import shutil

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


NOT_IN_CN = re.compile("claude|anthropic", re.I)
RECORDED = "AI 事先作答并录下，不是接口调用"


def make_cn(out):
    """收好的国际版 → 国内版"""
    os.remove(os.path.join(out, "desktop", "wq_desktop", "ai_intl.py"))
    with open(os.path.join(out, "desktop", "EDITION"), "w", encoding="utf-8") as f:
        f.write("cn")
    for lang in ("zh", "en"):
        page = os.path.join(ROOT, "desktop", "help", "cn-{}.html".format(lang))
        shutil.copy2(page, os.path.join(out, "desktop", "help", lang, "index.html"))
    # 例子的出处和注释、英文词表里的那一条
    for p in ("examples/ai-design/cases.yaml", "examples/demo/greenhouse.yaml", "examples/demo/packing.yaml"):
        _lines(os.path.join(out, p), lambda ln: "by: " + RECORDED if ln.startswith("by:") else None)
    _lines(os.path.join(out, "wqeda", "i18n", "en.yaml"), lambda ln: None)
    left = scan(out)
    if left:
        raise SystemExit("国内版里还有不该有的字样：\n" + "\n".join(left))


def _lines(path, change):
    """有那家名字的行：change 给了新写法就换，没给就删"""
    with open(path, encoding="utf-8") as f:
        rows = [change(ln) if NOT_IN_CN.search(ln) else ln for ln in f.read().split("\n")]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(ln for ln in rows if ln is not None))


def scan(out):
    """每个文件的名字和内容（图片、压缩包也按字节扫）"""
    raw = re.compile(NOT_IN_CN.pattern.encode(), re.I)
    left = []
    for d, _, fs in os.walk(out):
        for n in fs:
            with open(os.path.join(d, n), "rb") as f:
                if NOT_IN_CN.search(n) or raw.search(f.read()):
                    left.append(os.path.relpath(os.path.join(d, n), out))
    return sorted(left)


def main(out, release=None, edition=None):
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
    if edition == "cn":
        make_cn(out)
    n = sum(len(fs) for _, _, fs in os.walk(out))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("{} 个文件，{:.1f} MB".format(n, size / 1e6))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="把引擎收成一个文件夹")
    ap.add_argument("out")
    ap.add_argument("release", nargs="?")
    ap.add_argument("--edition", choices=["intl", "cn"], default="intl")
    a = ap.parse_args()
    main(a.out, a.release, a.edition)
