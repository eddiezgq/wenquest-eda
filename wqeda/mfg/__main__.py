# -*- coding: utf-8 -*-
"""python3 -m wqeda.mfg <design.yaml | variant.yaml> --board <kicad_pcb | board-model.json.gz> --out <文件夹>

写出：贴片程序.csv、扎针表.csv、在线测试.csv、功能测试.csv、生产资料.md、mfg.json。"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .. import parts
from ..schema import design as D
from . import fct, ict, place

NOTICE = (
    "未经硬件验证。通用格式，不是某一家机器的程序；公差、探针规则是示例值（wqeda/mfg/rules.yaml），"
    "上线前按自己的治具和测试机改。"
)


def load(path):
    if D.read_yaml(path).get("format") == D.VARIANT_FORMAT:
        base, var = D.load_variant(path)
        return D.apply_variant(base, var)[0], D.expand(base, var)
    doc = D.load_design(path)
    return doc, D.expand(doc)


def build(path, board, devices=None):
    doc, x = load(path)
    return {
        "format": "wqeda.mfg/1.0",
        "name": x["name"],
        "rev": x["rev"],
        "notice": NOTICE,
        "place": place.run(x, board),
        "ict": ict.run(x, board),
        "fct": fct.run(doc, devices or parts.Devices.load()),
    }


def page(m):
    p, i, f = m["place"], m["ict"], m["fct"]
    fid = (
        "有 {} 个".format(len(p["fiducials"])) if p["fiducials"] else "**没有**，贴片机要靠它对准，要在板子上加两到三个"
    )
    names = {"高速": 0, "多功能": 0}
    for r in p["rows"]:
        names[r["machine"]] += 1
    L = [
        "# 生产资料：{} {}".format(m["name"], m["rev"]), "", "> " + m["notice"], "",
        "## 贴片", "",
        "- 贴片件 {} 个：高速机 {}、多功能机 {}；后焊 {} 个：{}".format(
            len(p["rows"]), names["高速"], names["多功能"], len(p["later"]), "、".join(p["later"]) or "无"),
        "- 光学定位点：" + fid,
        "- 外形未知：{}".format("、".join(p["unknown_body"]) or "无"),
    ]  # fmt: skip
    if p["missing"]:
        L.append("- **没有坐标**：" + "、".join(p["missing"]))
    L += ["", "## 在线测试", "",
          "- {} 个网络，现在扎得到 {:.0f} %".format(len(i["nets"]), 100 * i["covered"])]  # fmt: skip
    if i["need_window"]:
        L.append(
            "- **只有过孔、过孔又被阻焊盖着，要板厂在底面开窗（{} 个）**：{}".format(
                len(i["need_window"]), "、".join(i["need_window"])
            )
        )
    if i["no_access"]:
        L.append("- 怎么都扎不到：" + "、".join(i["no_access"]))
    kinds = {}
    for t in i["tests"]:
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    L.append("- 测试：{}，外加短路测试".format("、".join("{} {} 条".format(k, n) for k, n in kinds.items())))
    if i["untested"]:
        L.append("- 因为扎不到而没测的：{} 条（{}）".format(
            len(i["untested"]), "、".join(" ".join(b["refs"]) for b in i["untested"])))  # fmt: skip
    if i["close"]:
        L.append("- 探针太近：" + "、".join("{}–{}".format(*c) for c in i["close"]))
    L += ["", "## 功能测试", "", "- {} 步，其中 {} 步的限值要人定（第 {} 步）".format(
        len(f["steps"]), len(f["open"]), "、".join(map(str, f["open"])) or "无")]  # fmt: skip
    if f["no_method"]:
        L.append("- **没有测试办法、要人写的功能块**：" + "、".join(u["name"] for u in f["no_method"]))
    if f["mains"]:
        L.append("- **接市电的板子**：耐压、绝缘、接地测试按安规另做，这里没有。没有资质的人不要碰带电的板子")
    return "\n".join(L) + "\n"


def write(out, m):
    os.makedirs(out, exist_ok=True)
    files = {
        "贴片程序.csv": place.to_csv(m["place"]),
        "扎针表.csv": ict.nets_csv(m["ict"]),
        "在线测试.csv": ict.tests_csv(m["ict"]),
        "功能测试.csv": fct.to_csv(m["fct"]),
        "生产资料.md": page(m),
        "mfg.json": json.dumps(m, ensure_ascii=False, indent=1) + "\n",
    }
    for n, text in files.items():
        with open(os.path.join(out, n), "w", encoding="utf-8-sig" if n.endswith(".csv") else "utf-8", newline="") as f:
            f.write(text)  # 表格带 BOM：Excel 直接打开不乱码
    return sorted(files)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m wqeda.mfg")
    ap.add_argument("design")
    ap.add_argument("--board", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.board.endswith(".gz"):
        from .. import model_io

        board = model_io.load(a.board)
    else:
        from ..readers import kicad

        board = kicad.read(a.board)
    m = build(a.design, board)
    print("写出", "、".join(write(a.out, m)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
