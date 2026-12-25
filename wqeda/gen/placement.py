# -*- coding: utf-8 -*-
"""布局核对和写回（E3）：器件外框不重叠、不出板边、让开安装孔；位置写进设计描述的 board.placement 段，别的字不动。"""

from __future__ import annotations

import itertools
import os
import re

HOLE_R = 3.6  # 安装孔焊盘半径 3.2 + 余量


def courtyard(pcbnew, fpdir, fpid, x, y, rot):
    """器件占地外框（没有占地层时用外形）：(左, 上, 右, 下)，mm"""
    lib, name = fpid.split(":", 1)
    f = pcbnew.FootprintLoad(os.path.join(fpdir, lib + ".pretty"), name)
    if f is None:
        raise KeyError(fpid)
    f.SetOrientationDegrees(rot)
    f.BuildCourtyardCaches()
    c = f.GetCourtyard(pcbnew.F_CrtYd)
    b = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    mm = pcbnew.ToMM
    return x + mm(b.GetX()), y + mm(b.GetY()), x + mm(b.GetRight()), y + mm(b.GetBottom())


def problems(pcbnew, fpdir, fps, place, size, holes, edge=0.5):
    """[问题一句话]。edge：器件外框到板边至少多少 mm（示例值，和工艺检查 F8 的示例工厂一致）"""
    box = {r: courtyard(pcbnew, fpdir, fps[r], *place[r][:3]) for r in place if r in fps}
    out = ["设计里没有这个位号：" + r for r in place if r not in fps]
    for (a, p), (b, q) in itertools.combinations(sorted(box.items()), 2):
        dx, dy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
        if dx > 0.01 and dy > 0.01:
            out.append("{} 和 {} 重叠 {:.2f} × {:.2f} mm".format(a, b, dx, dy))
    w, h = size
    for r, p in sorted(box.items()):
        over = max(-p[0], -p[1], p[2] - w, p[3] - h)
        if over > -edge + 0.001:
            out.append("{} 离板边 {:.2f} mm，不到 {:g}".format(r, -over, edge))
        for i, (hx, hy) in enumerate(holes):
            dx, dy = max(p[0] - hx, 0, hx - p[2]), max(p[1] - hy, 0, hy - p[3])
            if (dx * dx + dy * dy) ** 0.5 < HOLE_R:
                out.append("{} 离安装孔 {} 太近".format(r, i + 1))
    return out


def _key(r):
    m = re.match(r"([A-Z]+)(\d+)", r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def write(path, place):
    """只改 board.placement 段（其余原样，注释也在）"""
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    body = "  placement:\n" + "".join(
        "    {}: [{:g}, {:g}, {:g}, {}]\n".format(r, *place[r]) for r in sorted(place, key=_key)
    )
    txt, n = re.subn(r"(?m)^  placement:.*\n(?:    .*\n)*", lambda _: body, txt)
    if n != 1:
        raise ValueError("设计描述里要有且只有一段 board.placement")
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)
