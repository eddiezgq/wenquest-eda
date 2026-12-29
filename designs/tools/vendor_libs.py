# -*- coding: utf-8 -*-
"""把四块板子用到的符号、封装从 KiCad 官方库里抽出来，放进 ../libs/kicad9/（ADR-0008：不靠系统里装的库，换电脑、换小版本产物不变）。

    python3 vendor_libs.py            # 从系统里装的 KiCad 官方库抽（KICAD9_SYMBOL_DIR、KICAD9_FOOTPRINT_DIR 可指定）
    python3 vendor_libs.py --check    # 只核对：用到的都在、没有多余的

加了新器件、用到新的符号或封装时重新运行。官方库许可是 CC-BY-SA 4.0 带例外条款，见 ../libs/kicad9/README.md。"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import sexp  # noqa: E402
from sexp import Sym  # noqa: E402

SYS_SYM = os.environ.get("KICAD9_SYMBOL_DIR", "/usr/share/kicad/symbols")
SYS_FP = os.environ.get("KICAD9_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
HOLE_FP = "MountingHole:MountingHole_3.2mm_M3_Pad"  # wqeda/gen/board.py 的安装孔
LED_FP = "LED_SMD:LED_0603_1608Metric"
FID_FP = "Fiducial:Fiducial_1mm_Mask2mm"  # 同上，光学定位点


# KiCad 9 里换了库的符号：设计描述里的旧名字 → 现在在哪个库（内容取新库的，名字照设计描述，设计不用改）
MOVED = {("Device", "Q_NMOS_GDS"): "Transistor_FET"}


def used():
    """四块板子用到的 (符号 {库: {名字}}, 封装 {库: {名字}})；工程自带的 wq 库不算"""
    import ctrl_ls
    import drv_joint
    import drv_joint_b
    import mc_comm
    syms, fps = {}, {}
    for d in (drv_joint, drv_joint_b, ctrl_ls, mc_comm):
        for p in d.PARTS:
            for ident, box in ((p["lib"], syms), (p["fp"], fps)):
                lib, name = ident.split(":", 1)
                if lib != "wq":
                    box.setdefault(lib, set()).add(name)
    for n in range(2, 17):  # 端子 2–16 位都备着：自主设计（E4）的输入输出路数由需求定
        syms.setdefault("Connector", set()).add("Screw_Terminal_01x{:02d}".format(n))
        fps.setdefault("TerminalBlock_Phoenix", set()).add(
            "TerminalBlock_Phoenix_PT-1,5-{0}-3.5-H_1x{0:02d}_P3.50mm_Horizontal".format(n))
    syms.setdefault("Device", set()).add("LED")  # 电源输出的指示灯（E10），样板里没有
    for one in (HOLE_FP, FID_FP, LED_FP):
        lib, name = one.split(":")
        fps.setdefault(lib, set()).add(name)
    return syms, fps


def _library(path):
    with open(path, encoding="utf-8") as f:
        return sexp.parse(f.read())


def with_parents(doc, names):
    """要的符号 + 它们 extends 的母符号，按库里原来的顺序"""
    by = {e[1]: e for e in sexp.find(doc, "symbol")}
    want = set()
    for n in names:
        while n not in want:
            want.add(n)
            ext = sexp.first(by[n], "extends")
            if ext:
                n = ext[1]
    return [e for e in sexp.find(doc, "symbol") if e[1] in want]


def vendor(syms, fps):
    root = sexp.LIBDIR
    for sub in ("symbols", "footprints"):
        shutil.rmtree(os.path.join(root, sub), ignore_errors=True)
        os.makedirs(os.path.join(root, sub))
    for lib, names in sorted(syms.items()):
        doc = _library(os.path.join(SYS_SYM, lib + ".kicad_sym"))
        head = [e for e in doc[1:] if not (isinstance(e, list) and e[0] == "symbol")]
        moved = [n for n in sorted(names) if (lib, n) in MOVED]
        extra = [e for n in moved for e in with_parents(_library(os.path.join(SYS_SYM, MOVED[lib, n] + ".kicad_sym")), {n})]
        with open(os.path.join(root, "symbols", lib + ".kicad_sym"), "w", encoding="utf-8") as f:
            f.write(sexp.dump([Sym("kicad_symbol_lib")] + head + with_parents(doc, names - set(moved)) + extra) + "\n")
    for lib, names in sorted(fps.items()):
        os.makedirs(os.path.join(root, "footprints", lib + ".pretty"))
        for n in sorted(names):
            shutil.copy(os.path.join(SYS_FP, lib + ".pretty", n + ".kicad_mod"), os.path.join(root, "footprints", lib + ".pretty"))


def check(syms, fps):
    """[问题]：缺的、多的"""
    root, bad = sexp.LIBDIR, []
    for lib, names in syms.items():
        path = os.path.join(root, "symbols", lib + ".kicad_sym")
        have = {e[1] for e in sexp.find(_library(path), "symbol")} if os.path.exists(path) else set()
        bad += ["缺符号 {}:{}".format(lib, n) for n in sorted(names - have)]
        if have and not names - have:
            need = {e[1] for e in with_parents(_library(path), names)}
            bad += ["多余的符号 {}:{}".format(lib, n) for n in sorted(have - need)]
    want = {(lib, n) for lib, names in fps.items() for n in names}
    have = {(d[:-7], f[:-10]) for d in os.listdir(os.path.join(root, "footprints"))
            for f in os.listdir(os.path.join(root, "footprints", d))}
    bad += ["缺封装 {}:{}".format(*k) for k in sorted(want - have)] + ["多余的封装 {}:{}".format(*k) for k in sorted(have - want)]
    bad += ["多余的符号库 " + f for f in sorted(os.listdir(os.path.join(root, "symbols"))) if f[:-10] not in syms]
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    syms, fps = used()
    if not a.check:
        vendor(syms, fps)
    bad = check(syms, fps)
    print("符号 {} 个、封装 {} 个；{}".format(sum(map(len, syms.values())), sum(map(len, fps.values())), "；".join(bad) or "齐全"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
