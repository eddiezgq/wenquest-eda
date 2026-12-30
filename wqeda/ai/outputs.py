# -*- coding: utf-8 -*-
"""电源板：需求写了几路输出，单子里就不能少（ADR-0021）。纯函数，只看需求原文和单子。

认三种说法，认不出的不猜、不报：
  总路数    “三路输出”“输出 3 路”“出三路”“two outputs”
  某电压几路 “两路 5 V”“5 V 两路”“two 5 V outputs”
  电压配电流 “12 V 0.3 A”“5 V at 0.4 A”“5V/0.4A”
只报少、不报多：多放的要引用原话，别处已经在查。"""

import re

WORDS = {w: i for i, w in enumerate("one two three four five six seven eight".split(), 1)}
CN = {**{c: i for i, c in enumerate("一二三四五六七八九", 1)}, "两": 2, "十": 10}
N = r"(?<![\d.])(\d{1,2}|[一二两三四五六七八九十]|" + "|".join(WORDS) + ")"
V = r"(\d+(?:\.\d+)?)v"
IN = r"(?!(直流)?(输入|进|in|供电))"
TOTAL = [N + r"路(电源|供电)?输出", r"(?:输出|出)" + N + "路", N + r"(?:power|supply)?outputs?(?![a-z])"]
EACH = [(N + r"路" + V + IN, 1, 2), (N + r"(?:x|×)?" + V + r"(?:output|rail|supply|supplies)", 1, 2)]
AFTER = (r"(?<![\d.])" + V + N + "路(?!(电源|供电)?输出)", 2, 1)  # “24 V 三路输出”的 24 V 是进线
PAIR = r"(?<![\d.])(\d+(?:\.\d+)?)v[,，、/@]?(?:at)?(\d+(?:\.\d+)?)a(?!h)"


def _n(s):
    return CN.get(s) or WORDS.get(s) or int(s)


def said(text):
    """需求（已去空白、转小写）里写了什么 → (总路数, {电压: 几路}, [(电压, 电流, 原话)])"""
    total = max((_n(m[1]) for p in TOTAL for m in re.finditer(p, text)), default=0)
    each = {}
    for p, n, v in (*EACH, AFTER):
        got = {}
        for m in re.finditer(p, text):
            got[float(m[v])] = got.get(float(m[v]), 0) + _n(m[n])
        for k, c in got.items():  # 同一件事换个说法再说一遍，不加倍
            each[k] = max(each.get(k, 0), c)
    pairs = []
    for m in re.finditer(PAIR, text):
        after, before = text[m.end() :], text[: m.start()]
        if not re.match("(直流)?(输入|进|input)", after) and not re.search("(输入|进线?|input)$", before):
            pairs.append((float(m[1]), float(m[2]), m[0]))
    return total, each, pairs


def missing(text, picks):
    """单子里少了哪几路 → [说明]。picks 是全部 dc_output：[{count, params}]"""
    total, each, pairs = said(text)
    have = sum(q["count"] for q in picks)
    out = []
    if have < total:
        out.append("需求写了 {} 路电源输出，只放了 {} 路".format(total, have))
    if any("v_out" not in q["params"] for q in picks):
        return out  # 有的电压还空着，没法一路一路对
    for v, n in sorted(each.items()):
        got = sum(q["count"] for q in picks if q["params"]["v_out"] == v)
        if got < n:
            out.append("需求写了 {} 路 {:g} V，只放了 {} 路".format(n, v, got))
    for v, i, quote in pairs:
        same = [q["params"] for q in picks if q["params"]["v_out"] == v]
        if not any("i_out_a" not in p or p["i_out_a"] == i for p in same):
            out.append("需求里的“{}”没有对应的电源输出".format(quote))
    return list(dict.fromkeys(out))
