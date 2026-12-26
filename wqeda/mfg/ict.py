# -*- coding: utf-8 -*-
"""在线测试（ICT，针床）：每个网络从哪扎、每两个网络之间该量出多少。

扎针点从底面选：底面测试点 > 通孔焊盘 > 过孔。**过孔被阻焊盖着就扎不到**，要板厂开窗；这种单独标出来，不算能扎到。
测什么：
  电阻  两端之间的等效电阻：板上全部电阻一起解（电感、保险丝、网络连接点当短路，电容当开路，芯片当没有）
  电容  并在同两个网络上的电容加起来
  二极管  正向压降，只查方向和有没有
  短路  扎得到的网络两两之间不许通（本来就连着小电阻的除外）
上下限 = 按公差把每个电阻推到两头各解一次，再放宽测试机误差。两头挂着芯片的写明“要拿好板学一遍”。
板子没通电时芯片脚对地有保护二极管，量法和学习由测试机做；这里只给该是多少。纯计算。"""

from __future__ import annotations

import numpy as np

from ..blocks import common as c
from .common import csv_text, eng, placed, rules, show, sig, tol

NET_HEAD = ["网络", "扎哪里", "位号.脚", "X_mm", "Y_mm", "说明"]
TEST_HEAD = ["序号", "测什么", "位号", "网络甲", "网络乙", "标称", "下限", "上限", "单位", "说明"]
SHORT = ("Device:L", "Device:Fuse", "NetTie:")
RANK = {"测试点": 0, "通孔焊盘": 1, "过孔（开窗）": 2, "过孔（盖着阻焊）": 3}


def probes(board, x):
    """{网络: {how, name, x, y}}；坐标原点在板子左下角。扎不到的网络 how 为 None"""
    import shapely

    x0, y0 = board.outline_geom.bounds[:2] if board.outline_geom is not None else board.outline[:2]
    windows = [f.geom for f in board.features if f.kind == "opening" and f.layer == "B.Mask"]
    tree = shapely.STRtree(windows)
    tps = {p["ref"] for p in x["parts"] if p["lib"].startswith("Connector:TestPoint")}
    best = {}
    for f in board.features:
        if not f.net or f.net.startswith("unconnected") or f.kind in ("zone", "opening"):
            continue
        best.setdefault(f.net, None)
        if f.layer != "B" or f.kind == "track":
            continue
        ct = f.geom.centroid
        bare = any(windows[i].contains(ct) for i in tree.query(ct))
        if f.kind == "pad" and f.ref in tps and bare:
            how = "测试点"
        elif f.kind == "pth" and bare:
            how = "通孔焊盘"
        elif f.kind == "via":
            how = "过孔（开窗）" if bare else "过孔（盖着阻焊）"
        else:
            continue
        name = "{}.{}".format(f.ref, f.pad) if f.kind != "via" else "过孔"
        at = {"how": how, "name": name, "x": round(ct.x - x0, 3), "y": round(ct.y - y0, 3)}
        old = best[f.net]
        if old is None or (RANK[how], name, at["x"], at["y"]) < (RANK[old["how"]], old["name"], old["x"], old["y"]):
            best[f.net] = at
    return best


class Mesh:
    """板上的电阻网：电感、保险丝、网络连接点两头并成一个点"""

    def __init__(self, parts):
        self.root = {}
        for p in parts:
            if p["lib"].startswith(SHORT) and len(p["pins"]) == 2:
                a, b = p["pins"].values()
                self.root[self.find(a)] = self.find(b)
        self.rs = []
        for p in parts:
            if p["lib"] == "Device:R" and len(p["pins"]) == 2:
                try:
                    v = c.parse(p["value"])
                except ValueError:
                    continue
                a, b = (self.find(n) for n in p["pins"].values())
                if v > 0 and a != b:
                    self.rs.append((a, b, v, tol(p["value"], "R")[0]))

    def find(self, n):
        while self.root.get(n, n) != n:
            n = self.root[n]
        return n

    def between(self, a, b, end=0):
        """a、b 之间的等效电阻；end = −1 / +1：每个电阻都取下限 / 上限（电阻变大等效值只会变大，所以这就是两头）"""
        a, b = self.find(a), self.find(b)
        if a == b:
            return 0.0
        near, todo = {a}, [a]
        links = {}
        for p, q, v, t in self.rs:
            links.setdefault(p, []).append((q, 1 / (v * (1 + end * t))))
            links.setdefault(q, []).append((p, 1 / (v * (1 + end * t))))
        while todo:
            for q, _ in links.get(todo.pop(), []):
                if q not in near:
                    near.add(q)
                    todo.append(q)
        if b not in near:
            return None
        nodes = sorted(near - {b})
        at = {n: i for i, n in enumerate(nodes)}
        g = np.zeros((len(nodes), len(nodes)))
        for n in nodes:
            for q, s in links.get(n, []):
                g[at[n], at[n]] += s
                if q != b:
                    g[at[n], at[q]] -= s
        rhs = np.zeros(len(nodes))
        rhs[at[a]] = 1.0
        return float(np.linalg.solve(g, rhs)[at[a]])


def _busy(parts):
    """挂着芯片、管子的网络"""
    skip = ("Device:R", "Device:C", "Device:L", "Device:Fuse", "NetTie:", "Connector", "MountingHole:")
    return {n for p in parts if placed(p) and not p["lib"].startswith(skip) for n in p["pins"].values()}


def run(x, board):
    parts, r = x["parts"], rules()
    at = probes(board, x)
    good = {n for n, p in at.items() if p and RANK[p["how"]] < 3}
    busy, mesh, m = _busy(parts), Mesh(parts), r["measure_margin"]
    tests, blind = [], []

    def add(kind, refs, a, b, nom, lo, hi, unit, note=""):
        lost = [n for n in (a, b) if n not in good]
        if lost:
            blind.append({"refs": refs, "kind": kind, "nets": lost})
            return
        nom, lo, hi = sig(nom), sig(lo), sig(hi)
        tests.append(
            {"kind": kind, "refs": refs, "a": a, "b": b, "nominal": nom, "lo": lo, "hi": hi, "unit": unit, "note": note}
        )

    def learn(a, b):
        return "两头挂着芯片，要拿好板学一遍" if {a, b} & busy else ""

    seen = {}
    for p in parts:
        if p["lib"] == "Device:R" and len(p["pins"]) == 2:
            seen.setdefault(tuple(sorted(p["pins"].values())), []).append(p["ref"])
    for (a, b), refs in seen.items():
        nom = mesh.between(a, b)
        if not nom:
            continue
        add(
            "电阻", refs, a, b, nom, mesh.between(a, b, -1) * (1 - m), mesh.between(a, b, 1) * (1 + m), "Ω", learn(a, b)
        )
    caps = {}
    for p in parts:
        if p["lib"].startswith("Device:C") and len(p["pins"]) == 2:
            caps.setdefault(tuple(sorted(mesh.find(n) for n in p["pins"].values())), []).append(p)
    for ps in caps.values():
        a, b = ps[0]["pins"].values()
        lo = hi = nom = 0.0
        for p in ps:
            v = c.parse(p["value"])
            t = tol("", "C_electrolytic" if p["lib"].startswith("Device:C_Pol") else "C_ceramic")[0]
            nom, lo, hi = nom + v, lo + v * (1 - t), hi + v * (1 + t)
        many = "{} 只并在一起，少一只小的量不出来".format(len(ps)) if len(ps) > 1 else ""
        add("电容", [p["ref"] for p in ps], a, b, nom, lo * (1 - m), hi * (1 + m), "F", many)
    for p in parts:
        if p["lib"].startswith(("Device:D", "Diode:")) and len(p["pins"]) == 2 and {"1", "2"} == set(p["pins"]):
            k, a = p["pins"]["1"], p["pins"]["2"]  # 1 脚阴极
            if mesh.find(a) != mesh.find(k):
                add("二极管", [p["ref"]], a, k, None, *r["diode_vf"], "V", "甲接正；反过来不许通")
    close = [(a, b) for i, a in enumerate(sorted(good)) for b in sorted(good)[i + 1 :] if _tight(at[a], at[b], r)]
    low = sorted(
        "{} — {}".format(a, b)
        for a, b in seen
        if a in good and b in good and (mesh.between(a, b) or 0) < 5 * r["isolation_ohm"]
    )
    return {
        "nets": at,
        "covered": round(len(good) / max(1, len(at)), 3),
        "need_window": sorted(n for n, p in at.items() if p and RANK[p["how"]] == 3),
        "no_access": sorted(n for n, p in at.items() if p is None),
        "tests": tests,
        "untested": blind,
        "close": close,
        "short": {"ohm": r["isolation_ohm"], "nets": len(good), "skip": low},
    }


def _tight(p, q, r):
    return (p["x"] - q["x"]) ** 2 + (p["y"] - q["y"]) ** 2 < r["probe"]["pitch_min_mm"] ** 2


def nets_csv(got):
    rows = []
    for n, p in sorted(got["nets"].items()):
        if p is None:
            rows.append([n, "扎不到", "", "", "", "底面没有测试点、通孔或过孔"])
        else:
            rows.append(
                [n, p["how"], p["name"], p["x"], p["y"], "要板厂在底面阻焊上开窗" if RANK[p["how"]] == 3 else ""]
            )
    return csv_text(NET_HEAD, rows)


def tests_csv(got):
    rows = [
        [
            i,
            t["kind"],
            " ".join(t["refs"]),
            t["a"],
            t["b"],
            show(t["nominal"]),
            show(t["lo"]),
            show(t["hi"]),
            t["unit"],
            t["note"],
        ]
        for i, t in enumerate(got["tests"], 1)
    ]
    s = got["short"]
    rows.append(
        [
            len(rows) + 1,
            "短路",
            "",
            "扎得到的 {} 个网络".format(s["nets"]),
            "两两之间",
            "",
            show(s["ohm"]),
            "",
            "Ω",
            "本来就小的除外：" + "；".join(s["skip"]) if s["skip"] else "",
        ]
    )
    return csv_text(TEST_HEAD, rows)


__all__ = ["run", "probes", "Mesh", "nets_csv", "tests_csv", "eng"]
