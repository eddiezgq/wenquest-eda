# -*- coding: utf-8 -*-
"""规格书上的“数 + 单位” → 品类参数表的基本单位（mΩ → Ω、nC → C……）。认不出就报错，不猜。"""

from __future__ import annotations

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
SAME = {
    "\u03a9": ["\u03a9", "ohm", "Ohm", "ohms", "Ohms", "OHM"],
    "V": ["V", "VDC", "VAC", "Vdc", "Vac", "Vrms", "VRMS", "V(rms)"],
    "A": ["A", "Arms", "ARMS", "A(rms)", "Ar.m.s.", "A.r.m.s.", "A r.m.s."],
    "℃": ["℃", "°C", "ºC", "degC", "C"],
    "K/W": ["K/W", "℃/W", "°C/W", "ºC/W", "C/W"],
    "V/V": ["V/V", ""],
    "%": ["%"],
    "A²s": ["A²s", "A2s", "A²sec", "A2sec", "A² sec", "A2 sec"],
    "s": ["s", "sec"],
    "h": ["h", "hours", "hrs"],
    "": [""],
}
NO_PREFIX = {"℃", "K/W", "V/V", "%", "A²s", "", "h"}
SQUARE = {"m²": {"m²": 1, "m2": 1, "cm²": 1e-4, "cm2": 1e-4, "mm²": 1e-6, "mm2": 1e-6}}
LENGTH = {"mm": {"mm": 1, "cm": 10, "in": 25.4, "inch": 25.4}, "m": {"m": 1, "cm": 1e-2, "mm": 1e-3}}


def factor(unit, base):
    """unit 换成 base 要乘多少"""
    u = (unit or "").strip().replace("\u2126", "\u03a9")  # 欧姆号有两个编码，长得一样
    base = base.replace("\u2126", "\u03a9")
    for table in (SQUARE, LENGTH):
        if base in table:
            if u in table[base]:
                return table[base][u]
            raise ValueError("单位 {} 换不成 {}".format(unit, base))
    names = SAME.get(base, [base])
    if u in names:
        return 1.0
    if base not in NO_PREFIX and u[:1] in PREFIX and u[1:].strip() in [n for n in names if n]:
        return PREFIX[u[0]]
    raise ValueError("单位 {} 换不成 {}".format(unit, base))


def convert(x, unit, base):
    v = x * factor(unit, base)
    return float("{:.12g}".format(v))
