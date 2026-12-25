# -*- coding: utf-8 -*-
"""主控引脚分配（E4 第 1 步）：要什么功能、哪些脚能干，逐组试，试不通就退回换一种。同样的输入结果永远一样。纯计算。"""

from __future__ import annotations

import functools
import os
import re

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SINGLE = ("adc", "in", "out", "out_low")
WORDS = {"adc": "模拟输入", "in": "普通输入", "out": "普通输出", "out_low": "上电为低的输出"}


@functools.lru_cache(maxsize=1)
def roles():
    with open(os.path.join(HERE, "roles.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


@functools.lru_cache(maxsize=None)
def table(mcu):
    """{脚号: {name, can}}；没有这颗主控的表返回 None"""
    path = os.path.join(HERE, "mcu", mcu + ".yaml")
    if mcu not in roles()["mcu"] or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["pins"]


def fixed(mcu):
    """{脚号: 网络}：电源、晶振、复位、烧录、启动脚"""
    f = roles()["mcu"][mcu]["fixed"]
    return {n: f[p["name"]] for n, p in table(mcu).items() if p["name"] in f}


def _usable(kind, pin, note):
    if kind == "adc":
        return any(re.fullmatch(r"ADC\d_IN\d+", f) for f in pin["can"])
    return not (kind == "out_low" and pin["name"] in note["pulled_up_at_reset"])


def assign(mcu, wants, only=None):
    """wants = [{from, pins:{网络: 功能}} | {adc|in|out|out_low: 网络}] → ({脚号: 网络}, {外设: [网络]})。
    only = {网络: 脚号}：只许放在指定的脚上（核对已有的板子用）；分不下报 ValueError"""
    tab, note = table(mcu), roles()["mcu"][mcu]
    taken = fixed(mcu)
    free = [n for n in sorted(tab, key=int) if n not in taken]

    def rank(n):  # 先用没有特别毛病的脚
        return (tab[n]["name"] in note["weak"], tab[n]["name"] in note["pulled_up_at_reset"], int(n))

    def spots(w):
        """这一组的全部放法：[(外设或 None, {脚号: 网络})]"""
        if "from" not in w:
            kind = next(k for k in SINGLE if k in w)
            net = w[kind]
            return [
                (None, {n: net})
                for n in sorted(free, key=rank)
                if _usable(kind, tab[n], note) and (not only or only.get(net) == n)
            ]
        out = []
        for unit in w["from"]:
            ways = [{}]
            for net, fn in w["pins"].items():
                ways = [
                    {**m, n: net}
                    for m in ways
                    for n in sorted(free, key=rank)
                    if n not in m and "{}_{}".format(unit, fn) in tab[n]["can"] and (not only or only.get(net) == n)
                ]
            out += [(unit, m) for m in ways]
        return out

    todo = [(w, spots(w)) for w in wants]
    for w, ways in todo:
        if not ways:
            raise ValueError("主控 {} 没有脚能接 {}".format(mcu, describe(w)))
    # 外设组先放、放法少的先放；普通脚最后放，谁都能用
    todo.sort(key=lambda t: ("from" not in t[0], len(t[1])))
    deepest = [0]

    def search(i, pins, used):
        if i == len(todo):
            return pins, used
        deepest[0] = max(deepest[0], i)
        w, ways = todo[i]
        for unit, m in ways:
            if unit in used or any(n in pins for n in m):
                continue
            got = search(i + 1, {**pins, **m}, {**used, unit: list(m.values())} if unit else used)
            if got or "from" not in w and "adc" not in w:
                return got  # 普通脚彼此一样，换一只也放不下更多
        return None

    got = search(0, {}, {})
    if got is None:
        raise ValueError(
            "主控 {} 的脚不够：要接 {} 个信号，空闲 {} 只脚，卡在 {}".format(
                mcu, sum(len(w.get("pins", [1])) for w in wants), len(free), describe(todo[deepest[0]][0])
            )
        )
    pins = {**taken, **got[0]}
    return {n: pins[n] for n in sorted(pins, key=int)}, got[1]


def describe(w):
    if "from" in w:
        return "{}（{}）".format("、".join(w["pins"]), " / ".join(w["from"]))
    kind = next(k for k in SINGLE if k in w)
    return "{}（{}）".format(w[kind], WORDS[kind])
