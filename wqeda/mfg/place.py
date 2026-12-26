# -*- coding: utf-8 -*-
"""贴片程序（通用格式）：每个贴片件的位号、料号、坐标、角度、面、外形、吸嘴、先后。

坐标原点在板子左下角、y 向上、单位 mm；
底面的件，x 也照顶面的方向写，导入时要选“底面镜像”。
外形从封装名里的尺寸来，名字里没有的查 rules.yaml；都没有写“未知”。吸嘴只给“最大外径 = 外形短边”，具体型号由机器定。
先后：高速机先贴小件、多功能机后贴大件；同一档里按行来回走，少走空路。各家机器格式不同，这里不冒充。"""

from __future__ import annotations

import re

from .common import csv_text, placed, rules, show

HEAD = ["顺序", "位号", "料号", "数值", "封装", "面", "X_mm", "Y_mm", "角度", "机器", "外形长_mm", "外形宽_mm",
        "吸嘴最大外径_mm", "有方向"]  # fmt: skip
POLAR = ("Device:D", "Device:C_Polarized", "Device:LED", "Diode:")
ROW_MM = 10.0


def body(fp):
    """封装名 → (长, 宽)，读不出来 None"""
    m = re.search(r"_(\d{2})(\d{2})Metric", fp)
    if m:
        return int(m.group(1)) / 10, int(m.group(2)) / 10
    m = re.search(r"_([0-9.]+)x([0-9.]+)(?:mm|$|_)", fp)
    if m and not fp.startswith("CP_Elec"):
        return float(m.group(1)), float(m.group(2))
    m = re.match(r"CP_Elec_([0-9.]+)x", fp)  # 铝电解：直径 × 高，底座按直径算
    if m:
        return float(m.group(1)), float(m.group(1))
    for pat, size in rules()["place"]["body"].items():
        if re.search(pat, fp):
            return tuple(size)
    return None


def through_hole(board):
    """只有通孔焊盘的位号：不上贴片机。芯片底下的散热过孔也读成通孔焊盘，所以有贴片焊盘的不算"""
    smd = {f.ref for f in board.features if f.kind == "pad"}
    return {f.ref for f in board.features if f.kind == "pth" and f.ref} - smd


def run(x, board):
    """→ {rows: [每个件], later: 后焊的位号, missing: 没坐标的位号, fiducials: 定位点, unknown_body: 外形未知的位号}"""
    w, h = x["board_mm"]
    tht = through_hole(board)
    multi = re.compile("|".join(rules()["place"]["multi"]))
    rows, later, miss = [], [], []
    for p in x["parts"]:
        if not placed(p):
            continue
        if p["ref"] in tht:
            later.append(p["ref"])
            continue
        if p["ref"] not in x["placement"]:
            miss.append(p["ref"])
            continue
        px, py, rot, side = x["placement"][p["ref"]]
        fp = p["fp"].split(":")[1]
        size = body(fp)
        rows.append(
            {
                "ref": p["ref"],
                "item": p["item"],
                "value": p["value"],
                "fp": fp,
                "side": side,
                "x": round(px, 3),
                "y": round(h - py, 3),
                "rot": round(rot % 360, 1),
                "machine": "多功能" if multi.search(fp) else "高速",
                "body": size,
                "nozzle": min(size) if size else None,
                "polar": p["lib"].startswith(POLAR) or len(p["pins"]) > 2,
            }
        )

    def order(r):
        area = r["body"][0] * r["body"][1] if r["body"] else 1e9
        # 面积分档：同一档里才按位置走
        tier = next(i for i, a in enumerate((1.0, 2.0, 6.0, 30.0, float("inf"))) if area <= a)
        line = int(r["y"] // ROW_MM)
        return (r["side"] != "F", r["machine"] != "高速", tier, line, r["x"] if line % 2 == 0 else -r["x"], r["ref"])

    rows.sort(key=order)
    for i, r in enumerate(rows, 1):
        r["n"] = i
    fid = [
        {"ref": p["ref"], "x": x["placement"][p["ref"]][0], "y": h - x["placement"][p["ref"]][1]}
        for p in x["parts"]
        if p["fp"].startswith("Fiducial:") and p["ref"] in x["placement"]
    ]
    return {
        "board_mm": [w, h],
        "rows": rows,
        "later": sorted(later),
        "missing": sorted(miss),
        "fiducials": fid,
        "unknown_body": [r["ref"] for r in rows if r["body"] is None],
    }


def to_csv(got):
    return csv_text(
        HEAD,
        [
            [r["n"], r["ref"], r["item"] or "未知", r["value"], r["fp"], "顶" if r["side"] == "F" else "底",
             r["x"], r["y"], r["rot"], r["machine"], *(r["body"] or ("未知", "未知")), show(r["nozzle"]),
             "是" if r["polar"] else ""]
            for r in got["rows"]
        ],
    )  # fmt: skip
