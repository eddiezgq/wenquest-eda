# -*- coding: utf-8 -*-
"""换 KiCad 版本时的核对（ADR-0008 第 5 条）：旧产物（git 里某个提交）对新产物（工作区），全部合格才换基准。

    python3 compare_outputs.py --base <提交> --report ../../docs/verification/….md

合格线：物料清单、坐标一字不差；网表逐脚相同；铜、阻焊形状差 0；钻孔的位置和孔径相同；设计规则检查 0 错误、0 未连接。
比的是内容，不比写法（版本号、文件后缀、图形的先后次序不算差别）。要 kicad-cli 和 wqeda 的依赖。"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import sexp  # noqa: E402

ROOT = os.path.dirname(HERE)
BOARDS = ("drv-joint", "drv-joint-b", "ctrl-ls")


def netlist(sch):
    """{网络: {(位号, 引脚)}}；没接的引脚单独一组（KiCad 给它们起的名字各版本不同）"""
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, "n.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, sch], check=True, capture_output=True)
        with open(out, encoding="utf-8") as f:
            doc = sexp.parse(f.read())
    got = defaultdict(set)
    for n in sexp.find(sexp.first(doc, "nets"), "net"):
        name = sexp.first(n, "name")[1].lstrip("/")
        key = "（没接的引脚）" if name.startswith("unconnected-") else name
        got[key] |= {(sexp.first(x, "ref")[1], sexp.first(x, "pin")[1]) for x in sexp.find(n, "node")}
    return dict(got)


def layers(path):
    """光绘包 → {层: 铜或阻焊的形状}"""
    from shapely.ops import unary_union
    from wqeda.readers import gerber
    box = defaultdict(list)
    for f in gerber.read(path).features:
        box[f.layer].append(f.geom)
    return {k: unary_union(v) for k, v in box.items()}


def drills(path):
    """{镀铜 / 不镀铜: 孔 (孔径, x, y) 的计数}"""
    out = {}
    with zipfile.ZipFile(path) as z:
        for fn in z.namelist():
            if not fn.endswith(".drl"):
                continue
            tools, cur, holes = {}, None, Counter()
            for ln in z.read(fn).decode("utf-8", "replace").splitlines():
                m = re.match(r"T(\d+)C([\d.]+)", ln)
                if m:
                    tools[m.group(1)] = float(m.group(2))
                elif re.fullmatch(r"T\d+", ln):
                    cur = tools.get(ln[1:])
                elif ln.startswith("X"):
                    holes[(cur, ln)] += 1
            out["不镀铜" if "NPTH" in fn else "镀铜"] = holes
    return out


def compare(old, new, name):
    rows = []

    def add(item, ok, detail):
        rows.append((item, bool(ok), detail))

    for fn, title in (("bom.csv", "物料清单"), ("pos.csv", "贴片坐标")):
        a, b = (open(os.path.join(d, "out", fn), "rb").read() for d in (old, new))
        add(title, a == b, "一字不差" if a == b else "不同")
    a, b = (netlist(os.path.join(d, "kicad", name + ".kicad_sch")) for d in (old, new))
    diff = [n for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n)]
    add("网表", not diff, "{} 个网络、{} 个引脚，逐脚相同".format(len(a) - ("（没接的引脚）" in a), sum(map(len, a.values())))
        if not diff else "不同的网络：" + "、".join(diff[:10]))
    za, zb = (os.path.join(d, "out", "gerber.zip") for d in (old, new))
    la, lb = layers(za), layers(zb)
    for k in sorted(set(la) | set(lb)):
        if k not in la or k not in lb:
            add("形状 " + k, False, "只有一边有这一层")
            continue
        d = la[k].symmetric_difference(lb[k])
        add("形状 " + k, d.area < 1e-6, "面积 {:.2f} mm²，差 {:.6f} mm²".format(la[k].area, d.area))
        if d.area >= 1e-6:
            rows[-1] = (rows[-1][0], False, rows[-1][2] + "，最厚处 {:.4f} mm".format(2 * thickness(d)))
    da, db = drills(za), drills(zb)
    add("钻孔", da == db, "、".join("{} {} 个".format(k, sum(v.values())) for k, v in sorted(da.items())) + ("，位置和孔径相同" if da == db else "，不同"))
    with open(os.path.join(new, "out", "drc.json"), encoding="utf-8") as f:
        dr = json.load(f)
    add("设计规则检查", dr["errors"] == 0 and dr["unconnected"] == 0, "错误 {}、未连接 {}、警告 {}".format(dr["errors"], dr["unconnected"], dr["warnings"]))
    return rows


def thickness(g):
    """差别区域最厚处的一半（mm）：一直往里缩到没有为止"""
    lo, hi = 0.0, 5.0
    for _ in range(24):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if not g.buffer(-m).is_empty else (lo, m)
    return lo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="旧产物在哪个提交")
    ap.add_argument("--report")
    a = ap.parse_args()
    ver = subprocess.run(["kicad-cli", "version"], capture_output=True, text=True).stdout.strip()
    text, bad = [], 0
    with tempfile.TemporaryDirectory() as t:
        p = subprocess.run(["git", "-C", ROOT, "archive", a.base, "."], check=True, capture_output=True)
        subprocess.run(["tar", "-x", "-C", t], input=p.stdout, check=True)
        for n in BOARDS:
            rows = compare(os.path.join(t, n), os.path.join(ROOT, n), n)
            bad += sum(1 for r in rows if not r[1])
            text += ["", "## " + n, "", "| 项 | 结论 | 说明 |", "| --- | --- | --- |"]
            text += ["| {} | {} | {} |".format(i, "合格" if ok else "**不合格**", d) for i, ok, d in rows]
    base = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", a.base], capture_output=True, text=True).stdout.strip()
    head = ["# KiCad 换版本核对：产物对照", "", "由 `designs/tools/compare_outputs.py` 生成（合格线见 ADR-0008 第 5 条）。", "",
            "- 旧产物：提交 `{}`；新产物：KiCad {} 重新导出".format(base, ver), "- 结论：**{}**".format("全部合格" if not bad else "{} 项不合格".format(bad))]
    out = "\n".join(head + text) + "\n"
    print(out)
    if a.report:
        os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(out)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
