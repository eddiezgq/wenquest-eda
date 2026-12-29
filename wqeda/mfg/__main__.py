# -*- coding: utf-8 -*-
"""python3 -m wqeda.mfg <design.yaml | variant.yaml> --board <kicad_pcb | board-model.json.gz> --out <文件夹>

写出：贴片程序.csv、扎针表.csv、在线测试.csv、功能测试.csv、生产资料.md、mfg.json、产品包.json。
板子旁边 out/ 里有光绘、物料清单、坐标的，产品包里记下它们的校验码。"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .. import parts
from ..schema import design as D
from . import fct, ict, place, product

NOTICE = (
    "未经硬件验证。通用格式，不是某一家机器的程序；公差、探针规则是示例值（wqeda/mfg/rules.yaml），"
    "上线前按自己的治具和测试机改。"
)


def attached(path):
    """旁边器件表 parts.yaml 里写了装在谁身上的附件"""
    p = os.path.join(os.path.dirname(os.path.abspath(path)), "parts.yaml")
    rows = D.read_yaml(p)["parts"] if os.path.isfile(p) else []
    return [r for r in rows if r.get("mount_of") and r.get("qty_per_board")]


def load(path):
    if D.read_yaml(path).get("format") == D.VARIANT_FORMAT:
        base, var = D.load_variant(path)
        return D.apply_variant(base, var)[0], D.expand(base, var)
    doc = D.load_design(path)
    return doc, D.expand(doc)


def build(path, board, devices=None):
    return make(*load(path), board, devices)


def make(doc, x, board, devices=None):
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
    return "\n".join(["# 生产资料：{} {}".format(m["name"], m["rev"]), "", "> " + m["notice"], "", *summary(m)]) + "\n"


def summary(m, mark="##"):
    """一页说明的正文：贴片、在线测试、功能测试；板子报告里也用它"""
    p, i, f = m["place"], m["ict"], m["fct"]
    fid = (
        "有 {} 个".format(len(p["fiducials"])) if p["fiducials"] else "**没有**，贴片机要靠它对准，要在板子上加两到三个"
    )
    names = {"高速": 0, "多功能": 0}
    for r in p["rows"]:
        names[r["machine"]] += 1
    L = [
        mark + " 贴片", "",
        "- 贴片件 {} 个：高速机 {}、多功能机 {}；后焊 {} 个：{}".format(
            len(p["rows"]), names["高速"], names["多功能"], len(p["later"]), "、".join(p["later"]) or "无"),
        "- 光学定位点：" + fid,
        "- 外形未知：{}".format("、".join(p["unknown_body"]) or "无"),
    ]  # fmt: skip
    if p["missing"]:
        L.append("- **没有坐标**：" + "、".join(p["missing"]))
    L += ["", mark + " 在线测试", "",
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
    L += ["", mark + " 功能测试", "", "- {} 步，其中 {} 步的限值要人定（第 {} 步）".format(
        len(f["steps"]), len(f["open"]), "、".join(map(str, f["open"])) or "无")]  # fmt: skip
    if f["no_method"]:
        L.append("- **没有测试办法、要人写的功能块**：" + "、".join(u["name"] for u in f["no_method"]))
    if f["mains"]:
        L.append("- **接市电的板子**：耐压、绝缘、接地测试按安规另做，这里没有。没有资质的人不要碰带电的板子")
    return L


# 英文界面用的文件名。内容还是中文的带 -zh，英文版另在资料包的 English 文件夹里
EN_NAMES = {
    "贴片程序.csv": "placement-zh.csv",
    "扎针表.csv": "probes-zh.csv",
    "在线测试.csv": "in-circuit-test-zh.csv",
    "功能测试.csv": "functional-test-zh.csv",
    "生产资料.md": "production-summary-zh.md",
    "mfg.json": "mfg.json",
    "产品包.json": "product-package.json",
}


def write(out, m, path=None, lang="zh"):
    """path：设计描述；给了就一起出产品包。lang：文件名用哪种语言（内容不变）"""
    os.makedirs(out, exist_ok=True)
    named = {n: e if lang == "en" else n for n, e in EN_NAMES.items()}
    files = {
        "贴片程序.csv": place.to_csv(m["place"]),
        "扎针表.csv": ict.nets_csv(m["ict"]),
        "在线测试.csv": ict.tests_csv(m["ict"]),
        "功能测试.csv": fct.to_csv(m["fct"]),
        "生产资料.md": page(m),
        "mfg.json": json.dumps(m, ensure_ascii=False, indent=1) + "\n",
    }
    raw = {n: t.encode("utf-8-sig" if n.endswith(".csv") else "utf-8") for n, t in files.items()}  # BOM：Excel 不乱码
    raw = {named[n]: b for n, b in raw.items()}
    if path:
        doc, x = load(path)
        near = os.path.join(os.path.dirname(os.path.abspath(path)), "out")
        extra = {}
        for n in ("gerber.zip", "bom.csv", "pos.csv"):
            if os.path.isfile(os.path.join(near, n)):
                with open(os.path.join(near, n), "rb") as f:
                    extra[n] = f.read()
        tables = {n: b for n, b in raw.items() if n.endswith(".csv")}
        pack = product.build(m, doc, x, sorted({**extra, **tables}.items()), attached(path))
        raw[named["产品包.json"]] = (json.dumps(pack, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    for n in {*EN_NAMES, *EN_NAMES.values()} - set(named.values()):  # 换了语言再导出，别留两份
        if os.path.isfile(os.path.join(out, n)):
            os.remove(os.path.join(out, n))
    for n, b in raw.items():
        with open(os.path.join(out, n), "wb") as f:
            f.write(b)
    return sorted(raw)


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
    print("写出", "、".join(write(a.out, m, a.design)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
