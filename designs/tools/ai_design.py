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

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--out", required=True)
    ap.add_argument("--route", action="store_true")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as f:
        book = yaml.safe_load(f)
    case = next(c for c in book["cases"] if c["key"] == a.case)
    left = iter(case["answers"])
    houses = loop.load_houses(ROOT)
    rec = loop.run(case["requirement"], lambda *_: next(left), houses, parts.Devices.load(), a.case.upper(), by=book["by"])
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "说明.md"), "w", encoding="utf-8") as f:
        f.write(loop.summary(rec))
    with open(os.path.join(a.out, "record.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print(a.case, loop.WORDS[rec["status"]], rec["count"])
    if rec["status"] != "ready":
        return 0
    from wqeda.gen import autoboard, autoplace
    try:
        doc, how = autoboard.plan(rec["design"], houses, boxes())
    except autoplace.PlaceError as e:  # 电路没问题，板子太小或太挤：说清楚，停下
        with open(os.path.join(a.out, "说明.md"), "a", encoding="utf-8") as f:
            f.write("\n## 板子摆不下\n\n{}。改大板子或减少路数再来。\n".format(e))
        print("板子摆不下：", e)
        return 1
    bad = design.validate_design(doc)
    count, fails = loop.evaluate(doc, parts.Devices.load())
    print("板子层：{}；格式问题 {}；不通过 {}".format(how, bad or "无", [x["id"] for x in fails] or "无"))
    path = os.path.join(a.out, "design.yaml")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# AI 起草，未经硬件验证，不能直接投产。由 designs/tools/ai_design.py 生成。\n")
        yaml.safe_dump(doc, f, allow_unicode=True, sort_keys=False, width=200)
    if bad or fails:
        return 1
    if a.route and how != "none":
        with open(os.path.join(a.out, "parts.yaml"), "w", encoding="utf-8") as f:
            f.write("# 器件表：AI 起草的板子没有逐个选型号，型号见物料清单的数值栏\nparts: []\n")
        old = os.path.join(ROOT, "designs", "drv-joint", "kicad", "drv-joint.kicad_pcb")
        go = ["--copy", old] if how == "copy" else ["--route"]
        return subprocess.call([sys.executable, os.path.join(HERE, "mc_comm_build.py"), *go],
                               env={**os.environ, "WQ_MC_DESIGN": os.path.abspath(path)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
