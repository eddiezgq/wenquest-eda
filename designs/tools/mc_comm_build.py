# -*- coding: utf-8 -*-
"""主控通信板 MC-COMM 的产物（E3）：原理图 → 板子 → 自动布线 → 检查 → 制造文件。导出和核对用平缝机控制器那套程序（ctrl_ls_build.py）。

    python3 mc_comm_build.py --route      # 重新布线（要 Freerouting：FREEROUTING_JAR），布完接着导出
    python3 mc_comm_build.py              # 不布线，沿用已有板子重新导出

示例设计，未经硬件验证，不能直接投产。"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
LIB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "lib")  # 桌面版的第三方库放这里；KiCad 自带的 Python 不认 PYTHONPATH（E5 在 Windows 上查出）
if os.path.isdir(LIB):
    sys.path.insert(0, LIB)
import build as B  # noqa: E402
import ctrl_ls_build as C  # noqa: E402
import mc_comm as D  # noqa: E402
import stable  # noqa: E402

from wqeda.i18n import frame_title, shown  # noqa: E402

PROJ = os.path.dirname(os.path.abspath(D.DESIGN_PATH))
NAME = os.path.basename(PROJ)  # 工程名跟着文件夹；仓库里的就是 mc-comm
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
    os.makedirs(C.KDIR, exist_ok=True)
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
    poured = {"GND", *(q[0] for q in D.X["pours"])}  # 这几个网络靠铺铜连

    def left():
        return [n for n in sorted(D.nets()) if n not in poured and len(RF._pieces(board, n)) > 1]

    mended = ()
    if left():
        print("还没连上：", left())
        RF.finish(board, class_of, clearance, lambda n: width.get(n, 0.25), lambda n: lays.get(n, ["F.Cu", "In2.Cu", "B.Cu"]),
                  skip=poured)
        w_, h_ = D.X["board_mm"]
        area = box(gb.ORIGIN[0], gb.ORIGIN[1], gb.ORIGIN[0] + w_, gb.ORIGIN[1] + h_)
        zones = [(RF._poly(z.Outline()), set(z.GetLayerSet().CuStack())) for z in board.Zones() if z.GetNetname() != "GND"]
        got = RF.preroute(board, left(), class_of, clearance, lambda n: width.get(n, 0.25),
                          lambda n: lays.get(n, ["F.Cu", "In2.Cu", "B.Cu"]), area, zones)
        mended = got[2]
        print("按网格找路补上：", got[0], "；还差：", left() or "无")
    print("用不上的线头：", RF.drop_dangling(board, keep=mended))
    print("差一点点的线收细：", RF.shrink_close(board, clearance))
    print("同网络细缝补上：", RF.close_slivers(board))
    testpoints(board, box, gb, RF, clearance)
    print("测试点的线留下的细缝补上：", RF.close_slivers(board))
    fiducials(board, box, gb, RF)
    board.BuildConnectivity()
    gb.fill_zones(board)
    C.pcbnew().SaveBoard(PCB, board)
    print("编号按内容重发：", stable.renumber(PCB))


def copy_board(src):
    """块和摆放都照现有板子抄的（autoboard 的 copy）：布好的线也照抄，只换标注。网表有一处不一样就不许抄"""
    from wqeda.gen import board as gb
    m = C.pcbnew()
    board = m.LoadBoard(src)
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    bad = []
    for p in D.PARTS:
        fp = fps.get(p["ref"])
        if fp is None or fp.GetFPID().GetUniStringLibItemName() != p["fp"].split(":")[1]:
            bad.append(p["ref"])
            continue
        fp.SetValue(shown(p["value"]))
        for pad in fp.Pads():
            want = p["pins"].get(pad.GetNumber())
            if want and want not in D.NC_NETS and pad.GetNetname() != want:
                bad.append("{}.{}".format(p["ref"], pad.GetNumber()))
    extra = [r for r in fps if not re.fullmatch(r"(H|FID)\d+", r) and r not in {p["ref"] for p in D.PARTS}]
    if bad or extra:
        raise SystemExit("和现有板子对不上，不能照抄布线：{}".format(bad + extra))
    tb = board.GetTitleBlock()
    tb.SetTitle(frame_title(D.TITLE))
    tb.SetCompany(shown(COMPANY))
    tb.SetRevision(shown(tb.GetRevision()))
    tb.SetDate(C.DATE)
    os.makedirs(C.KDIR, exist_ok=True)
    gb.fill_zones(board)
    m.SaveBoard(PCB, board)
    print("布线照抄 {}：{} 个件逐脚一致".format(os.path.basename(src), len(D.PARTS)))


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


def fiducials(board, box, gb, RF):
    """设计描述没写光学定位点的：布完线找三处空地放上，位置写回设计描述"""
    from wqeda import readback
    if D.X["fiducials"]:  # 摆器件时已经放好了
        return
    w, h = D.X["board_mm"]
    ox, oy = gb.ORIGIN
    spots = [(round(x - ox, 2), round(y - oy, 2)) for x, y in RF.fiducial_spots(board, box(ox, oy, ox + w, oy + h))]
    gb.add_fiducials(board, spots)
    with open(D.DESIGN_PATH, encoding="utf-8") as f:
        text = f.read()
    with open(D.DESIGN_PATH, "w", encoding="utf-8") as f:
        f.write(readback.set_fiducials(text, spots))
    print("光学定位点：", spots or "没有空地")


def patch():
    """板子已经布好线：只补设计描述里新加的底面测试点和光学定位点，原来的线不动"""
    from shapely.geometry import box

    from wqeda.gen import board as gb
    from wqeda.gen import route_fit as RF
    m = C.pcbnew()
    gb.FPDIR = C.FPDIR
    board = m.LoadBoard(PCB)
    ref_of = {p["pins"]["1"]: p["ref"] for p in ict_parts()}
    have = [fp for fp in board.GetFootprints() if fp.GetReference()[:2] == "TP" and fp.GetLayer() == m.B_Cu]
    for fp in have:  # 位号按网络名排，加了新的会往后挪
        fp.SetReference(ref_of[fp.GetValue()])
    done = {fp.GetReference() for fp in have}
    todo = [(p["ref"], p["pins"]["1"], p["fp"]) for p in ict_parts() if p["ref"] not in done]
    _, clearance = C._rules()
    testpoints(board, box, gb, RF, clearance, todo)
    print("细缝补上：", RF.close_slivers(board))
    fiducials(board, box, gb, RF)
    board.BuildConnectivity()
    gb.fill_zones(board)
    m.SaveBoard(PCB, board)
    print("编号按内容重发：", stable.renumber(PCB))


def testpoints(board, box, gb, RF, clearance, todo=None):
    """设计描述里要的 ICT 测试点放到底面，位置写回设计描述。todo：只补这几个"""
    from wqeda.gen import placement as PM
    every = [(p["ref"], p["pins"]["1"], p["fp"]) for p in ict_parts()]
    todo = every if todo is None else todo
    ox, oy = gb.ORIGIN
    w, h = D.X["board_mm"]
    area = box(ox, oy, ox + w, oy + h)
    placed, failed = RF.add_test_points(board, todo, gb.load_fp, clearance, area, [])
    for wider in ({}, {"pour_ok": True}):  # 板子挤时找远一点；再不行可以放进别的低压网络的铺铜里
        if failed:
            more, failed = RF.add_test_points(board, [t for t in todo if t[0] in failed], gb.load_fp, clearance, area, [],
                                              reach=30.0, tries=120, **wider)
            placed.update(more)
    print("测试点：放好 {} 个；放不下：{}".format(len(placed), failed or "无"))
    if failed and os.environ.get("WQ_MC_DESIGN"):  # 自主设计的板子：放不下的从单子里去掉，剩下的重新编号，覆盖率由检查判
        placed = _drop(board, todo, placed, set(failed))
        every = [(r,) for r in placed]
    place = {r: v for r, v in D.X["placement"].items() if not (v[3] == "B" and r.startswith("TP"))}
    mm = C.pcbnew().ToMM
    where = {fp.GetReference(): (fp.GetPosition(), -fp.GetOrientationDegrees() % 360) for fp in board.GetFootprints()}
    place.update({r: (round(mm(where[r][0].x) - ox, 2), round(mm(where[r][0].y) - oy, 2), where[r][1], "B")
                  for r in (t[0] for t in every) if r in where})
    PM.write(D.DESIGN_PATH, place)


def _drop(board, todo, placed, failed):
    """放不下的测试点从设计描述里去掉；剩下的位号按新单子重排，板上的一起改"""
    import yaml
    with open(D.DESIGN_PATH, encoding="utf-8") as f:
        head, doc = f.readline(), yaml.safe_load(f)
    keep = [t for t in todo if t[0] not in failed]
    rule = doc["circuit"]["ict_test_points"]
    rule["nets"] = sorted(t[1] for t in keep)
    new = {t[0]: "TP{}".format(rule["ref_start"] + rule["nets"].index(t[1])) for t in keep}
    for fp in list(board.GetFootprints()):
        if fp.GetReference() in new:
            fp.SetReference(new[fp.GetReference()])
    with open(D.DESIGN_PATH, "w", encoding="utf-8") as f:
        f.write(head)
        yaml.safe_dump(doc, f, allow_unicode=True, sort_keys=False, width=200)
    return {new[r]: v for r, v in placed.items()}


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
    ap.add_argument("--patch", action="store_true", help="不重新布线，只补新加的底面测试点和光学定位点")
    ap.add_argument("--copy", help="照抄这块布好线的板子，只换标注")
    a = ap.parse_args()
    if a.copy:
        copy_board(a.copy)
    elif a.patch:
        patch()
    elif not a.route:
        return export(a.refill)
    jar = os.environ.get("FREEROUTING_JAR") or os.path.join(HERE, "freerouting-1.9.0.jar")
    if a.route:
        route(jar, a.passes)
    # 导出和检查换一个新进程：KiCad 的工程设置在同一进程里会沿用布线前读到的旧值
    # 第二遍不重填：KiCad 存过板子以后工程文件要再写一次才稳定
    me = [sys.executable, os.path.abspath(__file__)]
    return subprocess.call([*me, "--refill"]) or subprocess.call(me)


if __name__ == "__main__":
    sys.exit(main())
