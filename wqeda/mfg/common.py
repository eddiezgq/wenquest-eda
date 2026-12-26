# -*- coding: utf-8 -*-
"""生产资料共用的：读规矩、按公差推上下限、分清哪些件上贴片机。"""

from __future__ import annotations

import csv
import functools
import io
import itertools
import os
import re

import yaml

from ..blocks import common as c
from ..package import NO_PLACE

RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.yaml")


@functools.lru_cache(maxsize=1)
def rules():
    with open(RULES, encoding="utf-8") as f:
        return yaml.safe_load(f)


def placed(p):
    """要装到板上的件（不是测试点、网络连接点、安装孔）"""
    return not p["lib"].startswith(NO_PLACE) and not p["fp"].startswith(NO_PLACE)


def tol(value, kind):
    """标注里写了公差用标注的，没写按规矩 → (公差, 从哪来)"""
    m = re.search(r"([0-9.]+)\s*%", str(value))
    if m:
        return float(m.group(1)) / 100, "标注"
    return rules()["tolerance"][kind], "示例公差"


def corners(fn, **nominal):
    """fn(参数…) 在每个参数取上下限时的最小、最大值；nominal = {名字: (标称, 公差)}"""
    keys = list(nominal)
    ends = [(v * (1 - t), v * (1 + t)) for v, t in nominal.values()]
    got = [fn(**dict(zip(keys, one, strict=True))) for one in itertools.product(*ends)]
    return min(got), max(got)


def csv_text(head, rows):
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    return f.getvalue()


def sig(v):
    """统一到 9 位有效数字：解方程的末几位随 CPU 型号变，存档会对不上；远比公差细，不影响判定"""
    return v if v is None else float("{:.9g}".format(v))


def show(v):
    if v is None:
        return "未知"
    if isinstance(v, float):
        return "{:.5g}".format(v)
    return str(v)


def eng(v, unit):
    """给人看：4990 Ω → 4.99k Ω"""
    return "未知" if v is None else "{} {}".format(c.fmt(v), unit).strip()
