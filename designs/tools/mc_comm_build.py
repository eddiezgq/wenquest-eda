# -*- coding: utf-8 -*-
"""主控通信板 MC-COMM 的产物（E3）：原理图 → 板子 → 自动布线 → 检查 → 制造文件。导出和核对用平缝机控制器那套程序（ctrl_ls_build.py）。

    python3 mc_comm_build.py --route      # 重新布线（要 Freerouting：FREEROUTING_JAR），布完接着导出
    python3 mc_comm_build.py              # 不布线，沿用已有板子重新导出

示例设计，未经硬件验证，不能直接投产。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import build as B  # noqa: E402
import ctrl_ls_build as C  # noqa: E402
import mc_comm as D  # noqa: E402
import stable  # noqa: E402

NAME = "mc-comm"
PROJ = os.path.dirname(os.path.abspath(D.DESIGN_PATH))
C.D, C.NAME, C.PROJ, C.DATE, C.STAGE = D, NAME, PROJ, "2026-12-25", "E3 主控通信板"
C.KDIR, C.OUT, C.TMP = (os.path.join(PROJ, n) for n in ("kicad", "out", ".route"))
B.KDIR, B.NAME, B.PROJ = C.KDIR, NAME, PROJ
B.CLASSES = {q["name"]: (q["track_mm"], q["clearance_mm"], q["nets"]) for q in D.X["net_classes"]}
PCB = os.path.join(C.KDIR, NAME + ".kicad_pcb")
COMPANY = "问渠电子（示例设计，未经硬件验证，不能直接投产）"


def route(jar, passes):
    from shapely.geometry import box

    from wqeda.gen import board as gb
    from wqeda.gen import route_fit as RF
    gb.FPDIR = C.FPDIR
    title = {"title": D.TITLE, "company": COMPANY, "rev": "示例 A", "date": C.DATE}
    ict = {q["ref"] for q in ict_parts()}  # 底面测试点布完线再放
    x = {**D.X, "parts": [q for q in D.X["parts"] if q["ref"] not in ict]}
    board, _, keep = gb.prepare(x, PCB, title)
    silk(board)
    os.makedirs(C.TMP, exist_ok=True)
    print("布线（段、过孔）：", gb.autoroute(board, C.TMP, jar, gb.classes_of(D.X), passes=passes, keepouts=keep))
    print("去掉重复的线：", RF.dedupe(board))
    class_of, clearance = C._rules()
    width = {n: q["track_mm"] for q in D.X["net_classes"] for n in q["nets"]}
    lays = {n: q.get("layers") or ["F.Cu", "In2.Cu", "B.Cu"] for q in D.X["net_classes"] for n in q["nets"]}
    print("补线：", RF.finish(board, class_of, clearance, lambda n: width.get(n, 0.25),
                             lambda n: lays.get(n, ["F.Cu", "In2.Cu", "B.Cu"])))
    print("用不上的线头：", RF.drop_dangling(board))
    print("差一点点的线收细：", RF.shrink_close(board, clearance))
    print("同网络细缝补上：", RF.close_slivers(board))
    testpoints(board, box, gb, RF, clearance)
    board.BuildConnectivity()
    gb.fill_zones(board)
    C.pcbnew().SaveBoard(PCB, board)
    print("编号按内容重发：", stable.renumber(PCB))


def ict_parts():
    rule = D.DOC["circuit"].get("ict_test_points") or {}
    return [p for p in D.PARTS if p["ref"].startswith("TP") and p["note"] == rule.get("note")]


def silk(board):
    """板子密：小件和安装孔的位号放装配层，丝印只留接插件、芯片、二极管和测试点的，字高 0.8 mm"""
    m = C.pcbnew()
    for fp in board.GetFootprints():
        t = fp.Reference()
        if fp.GetReference()[0] in "RCQH":
            t.SetLayer(m.F_Fab)
        t.SetTextSize(m.VECTOR2I(m.FromMM(0.8), m.FromMM(0.8)))
        t.SetTextThickness(m.FromMM(0.12))


def testpoints(board, box, gb, RF, clearance):
    """设计描述里要的 ICT 测试点放到底面，位置写回设计描述"""
    from wqeda.gen import placement as PM
    todo = [(p["ref"], p["pins"]["1"], p["fp"]) for p in ict_parts()]
    ox, oy = gb.ORIGIN
    w, h = D.X["board_mm"]
    placed, failed = RF.add_test_points(board, todo, gb.load_fp, clearance, box(ox, oy, ox + w, oy + h), [])
    print("测试点：放好 {} 个；放不下：{}".format(len(placed), failed or "无"))
    place = {r: v for r, v in D.X["placement"].items() if r not in {t[0] for t in todo}}
    place.update({r: (round(x - ox, 2), round(y - oy, 2), 0, "B") for r, (x, y) in placed.items()})
    PM.write(D.DESIGN_PATH, place)


def dump(name, data):
    with open(os.path.join(C.OUT, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def export(refill):
    os.makedirs(C.OUT, exist_ok=True)
    C.schematic()
    B._project_settings()
    nc = C.netcheck(C.exports())
    dump("netcheck.json", nc)
    n_bom = C.bom(os.path.join(C.OUT, "bom.csv"))
    if refill:
        C.refill()
    C.board_exports()
    dr = B.drc()
    dump("drc.json", dr)
    s = C.summary(nc, n_bom, (dr, []))
    print("原理图 {} 页、器件 {}、网络 {}；网表核对 {}；物料清单 {} 行".format(
        len(D.SHEETS), len(D.PARTS), s["nets"], "通过" if nc["pass"] else "不通过 {}".format(nc["problems"][:5]), n_bom))
    print("设计规则检查：错误 {}、警告 {}、未连接 {}".format(dr["errors"], dr["warnings"], dr["unconnected"]))
    return 0 if nc["pass"] and dr["errors"] == 0 and dr["unconnected"] == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", action="store_true")
    ap.add_argument("--refill", action="store_true", help="铺铜重新填（刚布完线时自动带上）")
    ap.add_argument("--passes", type=int, default=40)
    a = ap.parse_args()
    if not a.route:
        return export(a.refill)
    jar = os.environ.get("FREEROUTING_JAR") or os.path.join(HERE, "freerouting-1.9.0.jar")
    route(jar, a.passes)
    # 导出和检查换一个新进程：KiCad 的工程设置在同一进程里会沿用布线前读到的旧值
    # 第二遍不重填：KiCad 存过板子以后工程文件要再写一次才稳定
    me = [sys.executable, os.path.abspath(__file__)]
    return subprocess.call([*me, "--refill"]) or subprocess.call(me)


if __name__ == "__main__":
    sys.exit(main())
