# -*- coding: utf-8 -*-
"""主控通信板 MC-COMM 的布局（E3）：每个器件的位置写在这里，算好以后写进设计描述 board.placement。

    python3 mc_comm_place.py          # 查外框不重叠、不出板边，写回 ../mc-comm/design.yaml（只改 board.placement 这一段）

分区：左边电源，上边数字输入，下边数字输出，右边三个通信口，中间主控。数字量每路一列，八列完全一样。二极管、电解电容只用 0°、90°（工艺检查 F7）。
坐标是器件原点（mm，板子左上角为 0，y 向下），角度按 KiCad（逆时针为正）。示例设计，未经硬件验证。"""
from __future__ import annotations

import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import mc_comm as D  # noqa: E402

from wqeda.gen import placement as PM  # noqa: E402

FPDIR = os.path.join(os.path.dirname(HERE), "libs", "kicad9", "footprints")

# 电源：输入从左上进，往下是降压，再往下是线性稳压
POS = {
    "J90": (5.7, 13.0, 270), "F90": (12.0, 13.0, 90), "D90": (17.4, 13.0, 90), "D91": (23.6, 13.0, 90),
    "C90": (25.4, 24.0, 0), "C91": (14.5, 21.5, 0),
    "U90": (12.0, 36.0, 0), "C92": (17.6, 38.2, 270), "C93": (12.0, 32.6, 180), "D92": (19.5, 32.8, 0),
    "L90": (28.0, 35.5, 0), "C94": (28.0, 42.0, 0), "R91": (6.6, 36.9, 180), "R92": (6.6, 39.2, 180), "R90": (12.0, 39.8, 0),
    "U91": (17.0, 52.0, 0), "C95": (9.0, 53.5, 90), "C96": (24.6, 52.0, 270),
}
# 主控：顺时针转 90°，输入脚朝上、输出脚朝下、通信脚朝右
POS.update({
    "U10": (50.0, 39.0, 270), "Y1": (51.0, 29.4, 0), "C47": (54.6, 29.4, 270), "C48": (47.6, 29.4, 270),
    "C46": (45.8, 32.0, 90), "C40": (54.0, 32.8, 180), "C44": (57.4, 35.2, 0), "C41": (42.6, 39.2, 270), "C45": (41.0, 40.0, 270),
    "C42": (42.6, 42.6, 270), "C43": (54.6, 45.6, 0), "R30": (57.4, 37.4, 0),
    "TP1": (63.5, 28.0, 0), "TP2": (63.5, 31.0, 0), "TP3": (63.5, 34.0, 0), "TP4": (63.5, 37.0, 0), "TP5": (63.5, 40.0, 0),
})
# 通信：三行，收发器 → 终端电阻、偏置 → 防静电 → 接插件
for k, (u, j, d, y) in enumerate((("U13", "J5", "D93", 17.0), ("U92", "J91", "D94", 34.5), ("U192", "J191", "D194", 53.0))):
    POS.update({u: (76.0, y, 0), d: (86.6, y, 180)})
    n = 100 if k == 2 else 0
    if k == 0:
        POS.update({"J5": (95.1, y + 3.75, 90), "C55": (73.4, y - 3.6, 180), "C56": (73.4, y + 3.6, 180), "R35": (82.6, y, 270)})
    else:
        POS.update({j: (94.3, y + 5.25, 90), "C{}".format(97 + n): (77.6, y - 3.8, 0), "R{}".format(93 + n): (73.6, y + 3.8, 0),
                    "R{}".format(94 + n): (82.6, y, 270), "R{}".format(95 + n): (82.6, y - 3.8, 180),
                    "R{}".format(96 + n): (82.6, y + 3.8, 0)})
# 数字输入（上边，端子第 1 脚在右）、数字输出（下边，端子第 1 脚在左）：每路一列，列距 4.2 mm
STEP = 4.2
POS.update({"J92": (65.75, 5.6, 180), "J93": (34.25, 74.4, 0)})
for i in range(8):
    x = 64.7 - STEP * i
    POS.update({"R{}".format(100 + 3 * i): (x + 0.85, 13.4, 270), "C{}".format(100 + i): (x - 0.85, 13.4, 90),
                "R{}".format(101 + 3 * i): (x + 0.85, 16.8, 270), "R{}".format(102 + 3 * i): (x - 0.85, 16.8, 90),
                "Q{}".format(100 + i): (x, 20.6, 270)})
    x = 35.3 + STEP * i
    POS.update({"D{}".format(100 + i): (x, 65.2, 90), "Q{}".format(120 + i): (x, 59.0, 270),
                "R{}".format(130 + 2 * i): (x - 0.85, 54.8, 270), "R{}".format(131 + 2 * i): (x + 0.85, 54.8, 90)})


def main():
    fps = {p["ref"]: p["fp"] for p in D.PARTS}
    place = {r: (round(x, 2), round(y, 2), a, "F") for r, (x, y, a) in POS.items()}
    keep = {r: D.X["placement"][r] for r in fps if r not in place and r in D.X["placement"]}  # 测试点由布线后那一步放
    bad = PM.problems(pcbnew, FPDIR, fps, place, D.X["board_mm"], D.X["holes"])
    ict = {p["ref"] for p in D.PARTS if p["note"] == (D.DOC["circuit"].get("ict_test_points") or {}).get("note")}
    miss = sorted(set(fps) - set(place) - set(keep) - ict)
    for b in bad + ["没有位置：" + r for r in miss]:
        print(b)
    PM.write(D.DESIGN_PATH, {**place, **keep})
    print("摆好 {} 个器件；问题 {} 处".format(len(place), len(bad) + len(miss)))
    return 1 if bad or miss else 0


if __name__ == "__main__":
    sys.exit(main())
