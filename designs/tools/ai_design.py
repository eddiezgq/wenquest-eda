# -*- coding: utf-8 -*-
"""自主设计从需求到板子（E4）：读 examples/ai-design/cases.yaml 里录好的回答，跑流程，写出设计描述、记录和一页说明；
能自动摆的接着布线、出图、检查。

    python3 ai_design.py remote-io --out 目录 [--route]

产物都标“AI 起草，未经硬件验证”。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
LIB = os.path.join(ROOT, "lib")  # 桌面版的第三方库放这里；KiCad 自带的 Python 不认 PYTHONPATH（E5 在 Windows 上查出）
if os.path.isdir(LIB):
    sys.path.insert(0, LIB)
import yaml  # noqa: E402
from sexp import FPDIR  # noqa: E402

from wqeda import parts  # noqa: E402
from wqeda.ai import loop  # noqa: E402
from wqeda.schema import design  # noqa: E402


def boxes():
    """box(封装, x, y, 角度) → 外框；同一种封装只读一次"""
    import pcbnew

    from wqeda.gen import placement as PM
    seen = {}

    def box(fp, x, y, rot):
        if (fp, rot) not in seen:
            seen[fp, rot] = PM.courtyard(pcbnew, FPDIR, fp, 0, 0, rot)
        a = seen[fp, rot]
        return x + a[0], y + a[1], x + a[2], y + a[3]

    return box


def save(rec, out):
    """记录和一页说明"""
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "说明.md"), "w", encoding="utf-8") as f:
        f.write(loop.summary(rec))
    with open(os.path.join(out, "record.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


PASSES = (40, 60, 25)  # 自动布线碰运气：同一块板有时差一根没连上，换个遍数走法就不同（12-28 当一回用户时主控通信板碰到）


def lay(go, path, out):
    """布线、出图、检查。没布通就从头换个走法再来，最多三遍 → 退出码"""
    drc = os.path.join(out, "out", "drc.json")
    with open(path, encoding="utf-8") as f:
        fresh = f.read()  # 布线时会把测试点位置写回设计描述，重来要用原来的
    for n, passes in enumerate(PASSES if "--route" in go else (None,), 1):
        with open(path, "w", encoding="utf-8") as f:
            f.write(fresh)
        if os.path.exists(drc):
            os.remove(drc)
        more = ["--passes", str(passes)] if passes else []
        code = subprocess.call([sys.executable, os.path.join(HERE, "mc_comm_build.py"), *go, *more],
                               env={**os.environ, "WQ_MC_DESIGN": os.path.abspath(path)})
        if code == 0 or not os.path.exists(drc):  # 成了；或者没走到检查，再来也一样
            break
        print("第 {} 遍没布通".format(n), flush=True)
    return code


def board(rec, out, route):
    """没有不通过的设计 → 板子层写全；route 时接着布线、出图、检查。→ 退出码"""
    from wqeda.gen import autoboard, autoplace
    try:
        doc, how = autoboard.plan(rec["design"], loop.load_houses(ROOT), boxes())
    except autoplace.PlaceError as e:  # 电路没问题，板子太小或太挤：说清楚，停下
        with open(os.path.join(out, "说明.md"), "a", encoding="utf-8") as f:
            f.write("\n## 板子摆不下\n\n{}。改大板子或减少路数再来。\n".format(e))
        print("板子摆不下：", e)
        return 1
    bad = design.validate_design(doc)
    _, fails = loop.evaluate(doc, parts.Devices.load())
    print("板子层：{}；格式问题 {}；不通过 {}".format(how, bad or "无", [x["id"] for x in fails] or "无"))
    path = os.path.join(out, "design.yaml")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# AI 起草，未经硬件验证，不能直接投产。由 designs/tools/ai_design.py 生成。\n")
        yaml.safe_dump(doc, f, allow_unicode=True, sort_keys=False, width=200)
    if bad or fails:
        return 1
    if how == "none":
        print("这类板子不自动摆放，只到原理图和计算书")
    if not route or how == "none":
        return 0
    with open(os.path.join(out, "parts.yaml"), "w", encoding="utf-8") as f:
        f.write("# 器件表：AI 起草的板子没有逐个选型号，型号见物料清单的数值栏\nparts: []\n")
    old = os.path.join(ROOT, "designs", "drv-joint", "kicad", "drv-joint.kicad_pcb")
    go = ["--copy", old] if how == "copy" else ["--route"]
    return lay(go, path, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case", nargs="?", help="cases.yaml 里的哪一条")
    ap.add_argument("--record", help="不跑流程，直接用这份记录（MCP 工具用）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--route", action="store_true")
    a = ap.parse_args()
    if a.record:
        with open(a.record, encoding="utf-8") as f:
            rec = json.load(f)
    else:
        with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as f:
            book = yaml.safe_load(f)
        case = next(c for c in book["cases"] if c["key"] == a.case)
        left = iter(case["answers"])
        rec = loop.run(case["requirement"], lambda *_: next(left), loop.load_houses(ROOT), parts.Devices.load(),
                       a.case.upper(), by=book["by"])
    save(rec, a.out)
    print(rec["name"], loop.WORDS[rec["status"]], rec["count"])
    return board(rec, a.out, a.route) if rec["status"] == "ready" else 0


if __name__ == "__main__":
    sys.exit(main())
