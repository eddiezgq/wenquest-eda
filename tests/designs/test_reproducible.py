# -*- coding: utf-8 -*-
"""产物一致（ADR-0008 第 4 条第一层，每次 PR 都跑，不要 KiCad）：由设计描述重新写一遍原理图文件、物料清单、计算书，
和提交的一字不差。改了设计或生成程序却没重新导出，这里会红；光绘、图片等要 KiCad 的由 kicad.yml 核对。"""
import os
import shutil
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DES = os.path.join(REPO, "designs")
TOOLS = os.path.join(DES, "tools")
RUN = """
import sys
sys.path.insert(0, {tools!r})
which, out = sys.argv[1:]
if which == "mc-comm":
    import mc_comm_build
import build, ctrl_ls_build as C
if which in ("ctrl-ls", "mc-comm"):
    C.KDIR = out
    C.schematic()
    C.bom(out + "/bom.csv")
else:
    if which == "drv-joint-b":
        build.use_rev_b()
    build.KDIR = out
    build.schematic()
    build.bom(out + "/bom.csv")
"""


def _read(path):
    with open(path, "rb") as f:
        return f.read()


@pytest.mark.parametrize("name", ["drv-joint", "drv-joint-b", "ctrl-ls", "mc-comm"])
def test_schematic_and_bom_are_current(name, tmp_path):
    r = subprocess.run([sys.executable, "-c", RUN.format(tools=TOOLS), name, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    made = sorted(f for f in os.listdir(tmp_path) if f != "bom.csv")
    kept = os.path.join(DES, name, "kicad")
    assert sorted(f for f in os.listdir(kept) if f.endswith(".kicad_sch")) == [f for f in made if f.endswith(".kicad_sch")]
    for f in made:
        assert _read(os.path.join(tmp_path, f)) == _read(os.path.join(kept, f)), f + "：重新运行 designs/tools/build_all.sh 再提交"
    assert _read(os.path.join(tmp_path, "bom.csv")) == _read(os.path.join(DES, name, "out", "bom.csv"))


@pytest.mark.skipif(shutil.which("ngspice") is None, reason="没有 ngspice")
@pytest.mark.parametrize("name", ["drv-joint", "ctrl-ls", "mc-comm"])
def test_calculation_book_is_current(name, tmp_path):
    from wqeda import calcbook
    calcbook.write(os.path.join(DES, name, "design.yaml"), str(tmp_path))
    for f in ("calc.md", "calc.html"):
        assert _read(os.path.join(tmp_path, f)) == _read(os.path.join(DES, name, "calc", f)), f


def test_vendored_libraries_are_complete():
    r = subprocess.run([sys.executable, os.path.join(TOOLS, "vendor_libs.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr[-1500:]
