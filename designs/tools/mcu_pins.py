# -*- coding: utf-8 -*-
"""主控引脚能干什么的表（E4 决定 2）：从 KiCad 官方符号的“复用功能”抽出来，写进 wqeda/compose/mcu/。不手抄、不凭记忆。

    python3 mcu_pins.py            # 重写
    python3 mcu_pins.py --check    # 只核对和仓库里的一样"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sexp  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "wqeda", "compose", "mcu")
MCUS = {"STM32G431CBT6": "MCU_ST_STM32G4:STM32G431CBTx"}
HEAD = """# {mcu} 每个引脚能干什么。由 designs/tools/mcu_pins.py 从 KiCad 9.0.9 官方符号 {sym} 抽出，不要手改。
# 没对照厂家规格书（checked: false）：投板前要对着规格书的复用功能表再看一遍。
format: wqeda.mcu-pins/1.0
mcu: {mcu}
source: {{where: 'KiCad 9.0.9 官方符号 {sym}', checked: false}}
pins:
"""


def _pins(node, out):
    if not isinstance(node, list):
        return
    if node and node[0] == "pin":
        sub = {k[0]: k[1] for k in node if isinstance(k, list) and k[0] in ("name", "number")}
        out[str(sub["number"])] = (str(sub["name"]), [str(k[1]) for k in node if isinstance(k, list) and k[0] == "alternate"])
        return
    for k in node:
        _pins(k, out)


def text(mcu, sym):
    pins = {}
    _pins(sexp.symbol(sym), pins)
    return HEAD.format(mcu=mcu, sym=sym) + "".join(
        "  '{}': {{name: {}, can: [{}]}}\n".format(n, pins[n][0], ", ".join(sorted(pins[n][1]))) for n in sorted(pins, key=int))


def main():
    bad = 0
    for mcu, sym in MCUS.items():
        path, want = os.path.join(OUT, mcu + ".yaml"), text(mcu, sym)
        if "--check" in sys.argv:
            with open(path, encoding="utf-8") as f:
                bad += f.read() != want
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(want)
    print("引脚表 {} 份，{}".format(len(MCUS), "有 {} 份和符号对不上".format(bad) if bad else "一致"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
