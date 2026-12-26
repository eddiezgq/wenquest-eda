# -*- coding: utf-8 -*-
"""大电流铜皮有没有细脖子（E6）：C2。C1 只看走线宽度，铺铜一律当够宽；这里按铜皮的真实形状看。

分两步：
1. 几何（wide）：把铜皮里放不下“要求线宽”那么大的圆的地方去掉，剩下的铜还能把功率焊盘连起来，就是够宽。
2. 第 1 步断开的，可能是几条窄的并着走，合起来够。这时算电流分布（neck）：各层的铜划成小格，从列在最前的功率焊盘进、
   其余的挨个出，解稳态导电 ∇·(t∇V) = 0。沿电位切成许多段，每段“用掉几成” = 按电流加权的 密度 ÷ 该层允许的密度，
   允许的密度 = 电流 ÷（IPC-2221 要的线宽 × 铜厚）。最大的一段就是最细的脖子，等效宽度 = 外层要的宽度 ÷ 用掉几成。
   格子有误差，斜着走的窄铜会算窄约一成，所以超过 MARGIN 才判不通过。

约定和 C1 一样：列在 board.power_pads 里的焊盘，彼此之间都要能过全部电流。
不管的：离功率焊盘一个线宽以内（电流往焊盘上收拢，那里宽窄由焊盘定）；过孔本身能过多少（设计里没有孔铜厚）。
纯计算：不联网、不调 AI。"""

from __future__ import annotations

import numpy as np

STEP_MM = 0.25
SUB = 4  # 每格再分 4 × 4 看铜盖了几成，线宽不是格子整数倍时也准
MAX_CELLS = 1_500_000
BANDS = 80
OZ_MM = 0.0348
VIA_WALL_MM = 0.02  # 只影响各层怎么分流，不拿来判过孔够不够
VIA_MM, LAYER_GAP_MM = 0.3, 0.5  # 同上：典型孔径、层距
EPS = 1e-3
TOL, MAX_ITER = 1e-4, 20000
MARGIN = 1.1


class Net:
    """一条网络的铜划成格子。cover[层, 行, 列]：这格铜盖了几成"""

    def __init__(self, board, net, layers, step=STEP_MM):
        import shapely
        from shapely.ops import unary_union

        self.layers = layers
        fs = [f for f in board.features if f.net == net and f.layer in layers and f.kind != "opening"]
        self.empty = not fs
        if self.empty:
            return
        b = np.array([f.geom.bounds for f in fs])
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
        area = (x1 - x0) * (y1 - y0) * len(layers)
        step = max(step, (area / MAX_CELLS) ** 0.5)
        nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
        sub = (np.arange(SUB) + 0.5) / SUB
        xs = x0 + (np.arange(nx)[:, None] + sub).ravel() * step
        ys = y0 + (np.arange(ny)[:, None] + sub).ravel() * step
        X, Y = np.meshgrid(xs, ys)

        def cover(geom):
            shapely.prepare(geom)
            c = shapely.contains_xy(geom, X, Y).reshape(ny, SUB, nx, SUB)
            return c.mean(axis=(1, 3))

        self.cover = np.zeros((len(layers), ny, nx))
        self.holes = np.zeros((ny, nx), bool)
        self.pads = {}
        for k, lay in enumerate(layers):
            gs = [f.geom for f in fs if f.layer == lay]
            if gs:
                self.cover[k] = cover(unary_union(gs))
        for f in fs:
            if f.kind in ("via", "pth"):
                c = f.geom.centroid
                self.holes[min(ny - 1, int((c.y - y0) / step)), min(nx - 1, int((c.x - x0) / step))] = True
            if f.kind in ("pad", "pth"):
                m = self.pads.setdefault((f.ref, f.pad), np.zeros_like(self.cover, bool))
                m[layers.index(f.layer)] |= cover(f.geom) >= 0.5
        self.step, self.x0, self.y0 = step, x0, y0


def _edges(net, thick_mm):
    """有铜的格子编号，和格子之间的连线：[(甲, 乙, 电导, 方向)]。方向 2 横、1 竖、0 上下层"""
    on = net.cover > 0
    num = np.full(on.shape, -1)
    num[on] = np.arange(on.sum())
    t = np.array(thick_mm)[:, None, None]
    cond = net.cover * t
    out = []
    for ax in (2, 1, 0):
        lo, hi = [slice(None)] * 3, [slice(None)] * 3
        lo[ax], hi[ax] = slice(None, -1), slice(1, None)
        lo, hi = tuple(lo), tuple(hi)
        both = on[lo] & on[hi]
        if ax:
            g = np.minimum(cond[lo], cond[hi])
        else:
            both = both & net.holes
            g = np.full(both.shape, np.pi * VIA_MM * VIA_WALL_MM / LAYER_GAP_MM)
        out.append((num[lo][both], num[hi][both], g[both], ax))
    return on, num, out


def solve(n, edges, src, snk):
    """n 个格子、连线、进和出的格子 → 电位（进 1、出 0）；进出不连通返回 None。共轭梯度法"""
    a = np.concatenate([e[0] for e in edges])
    b = np.concatenate([e[1] for e in edges])
    g = np.concatenate([e[2] for e in edges])
    diag = np.bincount(a, g, n) + np.bincount(b, g, n)
    free = ~src & ~snk & (diag > 0)

    def lap(v):
        f = g * (v[a] - v[b])
        return np.bincount(a, f, n) - np.bincount(b, f, n)

    v = src.astype(float)
    r = np.where(free, -lap(v), 0.0)
    m = np.where(free, 1.0 / np.where(diag > 0, diag, 1.0), 0.0)
    z = m * r
    p, rz = z.copy(), float(r @ z)
    first = rz
    for _ in range(MAX_ITER):
        if rz <= first * TOL * TOL:
            break
        q = np.where(free, lap(p), 0.0)
        step = rz / float(p @ q)
        v += step * p
        r -= step * q
        z = m * r
        new = float(r @ z)
        p = z + new / rz * p
        rz = new
    else:
        return None
    return v


def wide(board, net, need):
    """去掉窄处以后的铜：[(层, 多边形, 种类, 位号, 脚)]。need：每层要的线宽"""
    from shapely.ops import unary_union

    fs = [f for f in board.features if f.net == net and f.layer in need and f.kind != "opening"]
    out = []
    for lay, w in need.items():
        mine = [f for f in fs if f.layer == lay]
        for f in mine:
            if f.kind != "zone" and (f.kind != "track" or f.width >= w - EPS):
                out.append((lay, f.geom, f.kind, f.ref, f.pad))
        r = w / 2 - EPS
        u = unary_union([f.geom for f in mine]).buffer(-r).buffer(r)
        out += [(lay, g, "zone", "", "") for g in getattr(u, "geoms", [u]) if not g.is_empty]
    return out


def neck(board, net, want, layers, need_mm, thick_mm, step=None):
    """want：功率焊盘 [(位号, 脚)]；need_mm、thick_mm：每层要的线宽、铜厚。
    → 从第一个功率焊盘到其余每个各算一遍，[{to, use, width_mm, at, layer}]，use > 1 就是不够；
    use 为 None：两个焊盘挨着，中间没有要查的铜。
    解不出来、有焊盘不在这条网络上或不连通，返回 None"""
    w = Net(board, net, layers, step or min(STEP_MM, max(0.05, need_mm[0] / 5)))
    want = [tuple(p) for p in want]
    if w.empty or len(want) < 2 or any(p not in w.pads or not w.pads[p].any() for p in want):
        return None
    on, num, edges = _edges(w, thick_mm)
    n = int(on.sum())
    lay, row, col = np.nonzero(on)
    cov = w.cover[on]
    need = np.array(need_mm)
    out = []
    src = w.pads[want[0]][on]
    for p in want[1:]:
        snk = w.pads[p][on] & ~src
        if not src.any() or not snk.any():
            return None
        v = solve(n, edges, src, snk)
        if v is None:
            return None
        flow = np.zeros((3, n))
        tot = 0.0
        for a, b, g, ax in edges:
            f = g * (v[a] - v[b])
            tot += float(f[src[a] & ~src[b]].sum() - f[src[b] & ~src[a]].sum())
            flow[ax] += (np.bincount(a, f, n) + np.bincount(b, f, n)) / 2
        if tot <= 1e-6 * max(thick_mm):  # 几乎没有电流：不连通
            return None
        k = np.hypot(flow[1], flow[2])  # 每格流过的电流
        use = k / (w.step * cov) / tot * need[lay]  # 1 = 正好用满 IPC 要的宽度
        ends = np.zeros_like(on)
        ends[on] = src | snk
        far = ~_grow(ends.any(axis=0), max(need_mm) / w.step)[row, col]
        band = np.clip((v * BANDS).astype(int), 0, BANDS - 1)
        load = np.bincount(band[far], k[far], BANDS)
        most = np.bincount(band, k, BANDS)
        num_ = np.bincount(band[far], (k * use)[far], BANDS)
        good = load > 0.5 * most  # 这一段的电流大半在焊盘跟前时，剩下的角落不代表这一段
        if not good.any():
            out.append({"to": p, "use": None, "width_mm": None, "at": None, "layer": None})
            continue
        r = np.where(good, num_ / np.where(load > 0, load, 1), 0.0)
        b = int(r.argmax())
        c = int(np.where(far & (band == b), k, -1).argmax())
        out.append(
            {
                "to": p,
                "use": float(r[b]),
                "width_mm": need_mm[0] / float(r[b]),
                "at": [
                    round(float(w.x0 + (col[c] + 0.5) * w.step), 2),
                    round(float(w.y0 + (row[c] + 0.5) * w.step), 2),
                ],
                "layer": layers[lay[c]],
            }
        )
    return out


def _grow(m, r):
    """平面上往外长 r 格"""
    k = int(np.ceil(r))
    out = m.copy()
    ny, nx = m.shape
    for dy in range(max(-k, 1 - ny), min(k, ny - 1) + 1):
        half = r * r - dy * dy
        if half < 0:
            continue
        s = int(half**0.5)
        rowm = np.zeros_like(m)
        rowm[max(0, dy) : ny + min(0, dy)] = m[max(0, -dy) : ny - max(0, dy)]
        c = np.cumsum(np.pad(rowm.astype(int), ((0, 0), (s + 1, s))), axis=1)
        out |= (c[:, 2 * s + 1 :] - c[:, :nx]) > 0
    return out
