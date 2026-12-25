# -*- coding: utf-8 -*-
"""建库（E2）：品类参数表、缺什么、录错没有。纯计算，不联网、不调 AI。"""

from __future__ import annotations

import functools
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


@functools.lru_cache(maxsize=1)
def categories():
    with open(os.path.join(HERE, "categories.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def _label(category, k):
    rows = categories()[category]
    need = rows[k].get("key")
    return " 或 ".join(rows[q]["name"] for q in need) if isinstance(need, list) else rows[k]["name"]


def key_names(category):
    return [_label(category, k) for k, m in categories()[category].items() if m.get("key")]


def missing(part):
    """这个器件缺哪些关键参数：[(键, 名称)]。key 写成列表的，有其中一个就算有"""
    have = part.get("params") or {}
    out = []
    for k, m in categories()[part["category"]].items():
        need = m.get("key")
        if need and not any(q in have for q in (need if isinstance(need, list) else [k])):
            out.append((k, _label(part["category"], k)))
    return out


def suspicious(part):
    """单位不对、数值离谱的参数：[说明]。多半是单位换错或小数点错"""
    out = []
    for k, m in categories()[part["category"]].items():
        p = (part.get("params") or {}).get(k)
        if p is None:
            continue
        if p.get("unit") != m["unit"]:
            out.append("{}（{}）的单位应是 {}，现在是 {}".format(k, m["name"], m["unit"], p.get("unit")))
            continue
        for v in (p.get("value"), p.get("min"), p.get("max")):
            for x in v if isinstance(v, list) else [v]:
                if isinstance(x, (int, float)) and not m["lo"] <= x <= m["hi"]:
                    out.append("{}（{}）= {:g} {} 不像真的".format(k, m["name"], x, m["unit"]))
    return out
