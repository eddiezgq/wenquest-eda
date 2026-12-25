# -*- coding: utf-8 -*-
"""双读核对（E2 决定 3）：同一份规格书，AI 用两种办法各读一遍；这里只做核对，不调 AI、不联网。

一项参数要过四关才算“核对过”：
  1. 两遍都读到，换成基本单位后数值相同；
  2. 各自引用的原文，真在它说的那一页上；
  3. 原文里真有这个数，那一页上真有这个单位；
  4. 数值在这一品类的合理范围里。
任何一关不过，这一项进待办，不写进器件文件。"""

from __future__ import annotations

import re

from . import categories
from .units import convert

NUM = re.compile(r"[-+−–]?\d[\d,]*(?:\.\d+)?|[-+−–]?\.\d+")
FIELDS = ("value", "min", "max")


def squash(s):
    """去掉空白、统一几种长得一样的符号：不同办法取出来的文字，差别只在这些地方"""
    s = re.sub(r"\s+", "", str(s))
    s = re.sub(r"[\x00-\x1f\u200b\ufeff]", "", s)  # 有的规格书里夹着看不见的控制符
    # 减号、短横；希腊 μ（U+03BC）→ µ（U+00B5）；欧姆号（U+2126）→ 希腊 Ω（U+03A9）；序数号 º → 度
    for a, b in (("\u2212", "-"), ("\u2013", "-"), ("\u03bc", "\u00b5"), ("\u2126", "\u03a9"), ("º", "°"), ("℃", "°C")):
        s = s.replace(a, b)
    return s


def _numbers(s):
    out = set()
    for t in NUM.findall(re.sub(r"[−–]", "-", str(s))):
        try:
            out.add(abs(float(t.replace(",", "").lstrip("+"))))
        except ValueError:
            pass
    return out


def check_one(key, got, pages):
    """一遍读数里的一项：→ (换算后的 {value|min|max: 数}, 问题)"""
    m = categories_of(got["category"]).get(key)
    if m is None:
        return None, "参数表里没有这一项"
    page = pages.get(got.get("page"))
    if page is None:
        return None, "没有第 {} 页".format(got.get("page"))
    quote = got.get("quote") or ""
    if len(squash(quote)) < 3 or squash(quote) not in squash(page):
        return None, "引用的原文不在第 {} 页上".format(got["page"])
    out = {}
    for f in FIELDS:
        x = got.get(f)
        if x is None:
            continue
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return None, "{} 不是数".format(x)
        if abs(float(x)) not in _numbers(quote):
            return None, "引用的原文里没有 {:g} 这个数".format(x)
        try:
            out[f] = convert(x, got.get("unit"), m["unit"])
        except ValueError as e:
            return None, str(e)
        if not m["lo"] <= out[f] <= m["hi"]:
            return None, "{:g} {} 不像真的（{}）".format(out[f], m["unit"], m["name"])
    if not out:
        return None, "没有数值"
    unit = squash(got.get("unit") or "")
    if unit and unit not in squash(page):
        return None, "第 {} 页上没有单位 {}".format(got["page"], got["unit"])
    return out, None


def categories_of(c):
    return categories()[c]


def _same(a, b):
    return set(a) == set(b) and all(abs(a[k] - b[k]) <= 1e-9 * max(abs(a[k]), abs(b[k]), 1e-30) for k in a)


def settle(category, first, second, pages, today, wanted=None):
    """first、second：{键: {value|min|max, unit, page, quote, condition?, kind?}}，读不到的键不写。
    pages：{页码: 文字}。→ {params: 写进器件文件的参数, todo: [{key, name, why}]}"""
    table = categories_of(category)
    params, todo = {}, []
    for key in wanted or table:
        m = table[key]
        a, b = (dict(r[key], category=category) if r.get(key) else None for r in (first, second))
        if a is None and b is None:
            if m.get("key") is True:
                todo.append({"key": key, "name": m["name"], "why": "两遍都没读到：规格书里可能没有，或只在图上"})
            continue
        if a is None or b is None:
            todo.append({"key": key, "name": m["name"], "why": "只有第{}遍读到".format("二" if a is None else "一")})
            continue
        (x, p), (y, q) = check_one(key, a, pages), check_one(key, b, pages)
        if p or q:
            why = "；".join("第{}遍：{}".format(n, w) for n, w in (("一", p), ("二", q)) if w)
        elif not _same(x, y):
            show = ["、".join("{} {:g}".format(k, v) for k, v in d.items()) for d in (x, y)]
            why = "两遍不一样：{}；{}（{}）".format(*show, m["unit"])
        else:
            params[key] = {
                **x,
                "unit": m["unit"],
                **({"kind": a["kind"]} if a.get("kind") else {}),
                **({"condition": a["condition"]} if a.get("condition") else {}),
                "where": "p.{}".format(a["page"]),
                "checked": True,
                "checked_on": today,
                "checked_by": "双读核对",
            }
            continue
        todo.append({"key": key, "name": m["name"], "why": why})
    return {"params": params, "todo": todo}
