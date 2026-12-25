# -*- coding: utf-8 -*-
"""工厂能不能做这种板子（E1，ADR-0007 第 4 条）：层数、铜厚、板厚对照工艺能力表。纯计算。

    F9 层数        F10 铜厚        F11 板厚
层数读板子文件（光绘也有）；铜厚、板厚写在设计描述的叠层里，光绘里没有，没给就判未知。"""

from __future__ import annotations

from ..schema.capability import ITEMS
from ..schema.capability import value as cap_value
from .basic import EPS, FAIL, PASS, UNKNOWN

WHY = {
    "F9": "层数超过板厂能做的，板厂会退单，或者转给别家做、交期和价钱都变",
    "F10": "铜越厚蚀刻越难，超过板厂能力就做不了；擅自做薄，大电流的线会过热",
    "F11": "板厚超出范围做不了；厚度不对，接插件、外壳也装不上",
}
NAME = {"F9": "层数", "F10": "铜厚", "F11": "板厚"}


def _r(key, status, value=None, limit=None, unit="", detail=""):
    return {
        "key": key,
        "name": NAME[key],
        "status": status,
        "why": WHY[key],
        "value": value,
        "limit": limit,
        "unit": unit,
        "at": [],
        "count": 0,
        "detail": detail,
    }


def _judge(key, cap, item, have, miss):
    lim, unit = cap_value(cap, item), ITEMS[item][1]
    if have is None:
        return _r(key, UNKNOWN, None, None, unit, miss)
    if lim is None:
        return _r(key, UNKNOWN, have, None, unit, "工艺能力表没填“{}”".format(item))
    if isinstance(lim, list):
        ok, show = lim[0] - EPS <= have <= lim[1] + EPS, "{:g}–{:g}".format(*lim)
    else:
        ok, show = have <= lim + EPS, lim
    return _r(key, PASS if ok else FAIL, have, show, unit)


def run(board, cap, design=None):
    """design = expand() 的结果；工厂端只有光绘时不给"""
    st = (design or {}).get("stackup") or {}
    oz = [v for v in (st.get("outer_oz"), st.get("inner_oz") if board.copper_layers > 2 else None) if v is not None]
    miss = "没有叠层资料（设计描述的 board.stackup）" if design else "光绘里没有这一项：要客户写明"
    return [
        _judge("F9", cap, "layers_max", board.copper_layers or None, "板子文件里没认出铜层"),
        _judge("F10", cap, "copper_oz_max", max(oz) if oz else None, miss),
        _judge("F11", cap, "thickness_mm", st.get("thickness_mm"), miss),
    ]
