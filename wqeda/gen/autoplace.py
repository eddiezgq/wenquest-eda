# -*- coding: utf-8 -*-
"""自动摆放（E4 第 4 步）：把低压控制板的功能块当积木摆进板框。

每种块的摆法照主控通信板抄，接插件那一块只在自己那条边上滑动，其余随便放；用退火找不重叠、连线短的摆法。
随机数种子固定，同样的设计摆出来一样。摆不下就报错，并说差多少。只量外框、不联网、不调 AI。"""

from __future__ import annotations

import functools
import math
import os
import random

import numpy as np
import yaml

from .. import blocks
from . import placement as PM

GAP = 0.5  # 积木之间至少留多少 mm
EDGE = 0.55  # 外框到板边
HOLE = 4.5  # 安装孔中心到两边的距离


@functools.lru_cache(maxsize=1)
def rules():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tiles.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


class PlaceError(ValueError):
    pass


def can_place(doc):
    """→ 不能自动摆的功能块种类"""
    return sorted({u["type"] for u in blocks.units(doc)} - set(rules()["types"]))


class Tile:
    """一块积木：几个件的相对位置和外框，(0, 0) 是这一块外框的左上角"""

    def __init__(self, name, edge, parts, extra=()):
        self.name, self.edge, self.parts, self.extra = name, edge, parts, list(extra)
        # parts = [(位号, x, y, 角度, 外框)]，外框是绝对坐标
        boxes = np.array([p[4] for p in parts] + self.extra, float)
        x0, y0 = boxes[:, 0].min(), boxes[:, 1].min()
        self.boxes = boxes - [x0, y0, x0, y0]
        self.w, self.h = self.boxes[:, 2].max(), self.boxes[:, 3].max()
        self.at = {p[0]: (p[1] - x0, p[2] - y0, p[3]) for p in parts}


def _house_units(house):
    """{种类: ([位号…按生成顺序], 单元)}：同一种有几个时取头一个"""
    out = {}
    types = {u["id"]: u["type"] for u in blocks.units(house)}
    for uid, ps in blocks.generate_by_unit(house):
        out.setdefault(types.get(uid), [q["ref"] for q in ps])
    return out


def tiles(doc, house, box):
    """设计 → [积木]。box(封装, x, y, 角度) → 外框"""
    place, known, out = house["board"]["placement"], _house_units(house), []
    types = {u["id"]: u["type"] for u in blocks.units(doc)}
    pitch = rules()["terminal_pitch_mm"]
    for uid, ps in blocks.generate_by_unit(doc):
        t = types[uid]
        base = known.get(t)
        for i, rule in enumerate(rules()["types"][t]):
            rows, extra = [], []
            if "at" in rule:
                rows = [(q, *at) for q, at in zip(ps, rule["at"], strict=True)]
                extra = [tuple(e) for e in rule.get("text", [])]  # 印字的地方，别的件、别的字不能进来
            elif "channel" in rule:
                n, step = rule["channel"]["parts"], rule["channel"]["pitch"]
                count = (len(ps) - 1) // n
                mid = place[base[1]][0]  # 第一路第一个件的 x；端子中心对着各列的中心
                cols = [q for k in range(n) for q in [place[base[1 + k]][0]]]
                mid = (min(cols) + max(cols)) / 2 + step * (count - 1) / 2
                jx, jy, ja = place[base[0]][:3]
                half = pitch * (count + 1) / 2
                rows.append((ps[0], mid + math.copysign(half, -step), jy, ja))
                for k, q in enumerate(ps[1:]):
                    x, y, a = place[base[1 + k % n]][:3]
                    rows.append((q, x + step * (k // n), y, a))
                if t == "dio_out_low":  # 负载电源铺铜的竖条在端子左边，别的件不能进来
                    x1 = mid - half
                    extra.append((x1 - 4.4, place[base[4]][1] - 1, x1 - 1.1, jy + 2.2))
            else:
                for r, q in zip(base, ps, strict=True):
                    if r in rule.get("refs", [r]):
                        rows.append((q, *place[r][:3]))
            parts = [(q["ref"], x, y, a, box(q["fp"], x, y, a)) for q, x, y, a in rows]
            out.append(Tile("{}#{}".format(uid, i), rule.get("edge"), parts, extra))
    return out


def _span(t, w, h):
    """这一块能放的范围：(x 最小, x 最大, y 最小, y 最大)"""
    x, y = [EDGE, w - EDGE - t.w], [EDGE, h - EDGE - t.h]
    if t.edge in ("left", "right"):
        x = [x[0 if t.edge == "left" else 1]] * 2
    if t.edge in ("top", "bottom"):
        y = [y[0 if t.edge == "top" else 1]] * 2
    return x[0], x[1], y[0], y[1]


def _nets(doc, ts):
    """[(权, [(积木号, x, y)])]：地不算；电源线权小；接主控普通脚的，主控那头按芯片中心算（脚随后再挑）"""
    where = {r: (i, *t.at[r][:2]) for i, t in enumerate(ts) for r in t.at}
    nets = {}
    from ..schema import design

    for q in design.all_parts(doc):
        if q["ref"] in where:
            for n in set(q["pins"].values()):
                nets.setdefault(n, []).append(where[q["ref"]])
    power = set(doc["circuit"]["nets"]["power"])
    out = []
    for n, ends in sorted(nets.items()):
        if n != "GND" and len({e[0] for e in ends}) > 1:
            out.append((0.4 if n in power else 1.0, ends))
    return out


def arrange(doc, ts, size, holes, seed=1, steps=60000):
    """退火：→ (每块左上角 [(x, y)], 重叠面积 mm², 连线长 mm)"""
    w, h = size
    rnd = random.Random(seed)
    spans = [_span(t, w, h) for t in ts]
    for t, s in zip(ts, spans, strict=True):
        if s[0] > s[1] + 1e-6 or s[2] > s[3] + 1e-6:
            raise PlaceError("{} 要 {:.0f} × {:.0f} mm，板子 {:g} × {:g} mm 放不下".format(t.name, t.w, t.h, w, h))
    pos = [[(s[0] + s[1]) / 2, (s[2] + s[3]) / 2] for s in spans]
    hole = np.array([(x - PM.HOLE_R, y - PM.HOLE_R, x + PM.HOLE_R, y + PM.HOLE_R) for x, y in holes], float)
    big = [t.boxes + [-GAP / 2, -GAP / 2, GAP / 2, GAP / 2] for t in ts]
    nets = _nets(doc, ts)
    of = [[k for k, (_, ends) in enumerate(nets) if any(e[0] == i for e in ends)] for i in range(len(ts))]

    def clash(i):
        """第 i 块和别的块、安装孔重叠多少"""
        x, y = pos[i]
        a = big[i] + [x, y, x, y]
        rest = [hole] + [
            big[j] + [*pos[j], *pos[j]]
            for j in range(len(ts))
            if j != i
            and pos[j][0] < x + ts[i].w + GAP
            and x < pos[j][0] + ts[j].w + GAP
            and pos[j][1] < y + ts[i].h + GAP
            and y < pos[j][1] + ts[j].h + GAP
        ]
        b = np.concatenate(rest)
        dx = np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0])
        dy = np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1])
        return float((np.clip(dx, 0, None) * np.clip(dy, 0, None)).sum())

    def length(k):
        g, ends = nets[k]
        xs, ys = [pos[i][0] + x for i, x, _ in ends], [pos[i][1] + y for i, _, y in ends]
        return g * (max(xs) - min(xs) + max(ys) - min(ys))

    best = None
    movable = [i for i, s in enumerate(spans) if s[1] - s[0] > 0.01 or s[3] - s[2] > 0.01]
    for step in range(steps):
        heat = (1 - step / steps) ** 2
        i = rnd.choice(movable)
        old, s = list(pos[i]), spans[i]
        j = rnd.choice(movable) if rnd.random() < 0.12 and ts[i].edge is None else i
        before = clash(i) + (clash(j) if j != i else 0), sum(length(k) for k in {*of[i], *of[j]})
        oldj = list(pos[j])
        if j != i and ts[j].edge is None:  # 两块换位置
            pos[i], pos[j] = (
                [min(max(oldj[a], s[2 * a]), s[2 * a + 1]) for a in (0, 1)],
                [min(max(old[a], spans[j][2 * a]), spans[j][2 * a + 1]) for a in (0, 1)],
            )
        else:
            j = i
            for a, d in ((0, w), (1, h)):
                pos[i][a] = min(max(pos[i][a] + rnd.gauss(0, 0.4 + 0.35 * d * heat), s[2 * a]), s[2 * a + 1])
        after = clash(i) + (clash(j) if j != i else 0), sum(length(k) for k in {*of[i], *of[j]})
        weight = 2 + 60 * (step / steps)
        cost = weight * (after[0] - before[0]) + 0.5 * (after[1] - before[1])
        if cost > 0 and rnd.random() >= math.exp(-cost / (40 * heat + 0.02)):
            pos[i], pos[j] = old, oldj if j != i else old
        if step % 50 == 0 or step == steps - 1:
            bad = sum(clash(k) for k in range(len(ts)))
            total = sum(length(k) for k in range(len(nets)))
            if best is None or (round(bad, 2), total) < (round(best[1], 2), best[2]):
                best = [list(p) for p in pos], bad, total
    return best


def place(doc, house, box, tries=6, steps=60000):
    """→ (位置 {位号: (x, y, 角度, 面)}, 安装孔)。摆不下报 PlaceError"""
    no = can_place(doc)
    if no:
        raise PlaceError("这些功能块还不会自动摆：" + "、".join(blocks.NAMES[t][0] for t in no))
    w, h = doc["board"]["outline_mm"]
    holes = [[HOLE, HOLE], [w - HOLE, HOLE], [HOLE, h - HOLE], [w - HOLE, h - HOLE]]
    ts = tiles(doc, house, box)
    got = None
    for seed in range(1, tries + 1):
        one = arrange(doc, ts, (w, h), holes, seed, steps)
        if got is None or (round(one[1], 2), one[2]) < (round(got[1], 2), got[2]):
            got = one
    if got[1] > 0.02:
        area = sum(float(((t.boxes[:, 2] - t.boxes[:, 0]) * (t.boxes[:, 3] - t.boxes[:, 1])).sum()) for t in ts)
        raise PlaceError(
            "板子 {:g} × {:g} mm 摆不下：试了 {} 次还重叠 {:.1f} mm²；器件外框共 {:.0f} mm²，板子 {:.0f} mm²".format(
                w, h, tries, got[1], area, w * h
            )
        )
    out = {}
    for t, (x, y) in zip(ts, got[0], strict=True):
        out.update({r: (round(float(x + a), 2), round(float(y + b), 2), rot, "F") for r, (a, b, rot) in t.at.items()})
    return out, holes
