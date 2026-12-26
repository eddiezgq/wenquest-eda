# -*- coding: utf-8 -*-
"""程序写的中文 → 英文（en.yaml）。只管显示：判定、文件、记录都不看这里。译不出的原样返回，不猜。"""

from __future__ import annotations

import functools
import os
import re

import yaml

CJK = re.compile("[\u3400-\u9fff]")
PUNCT = str.maketrans({"，": ", ", "；": "; ", "：": ": ", "、": ", ", "（": " (", "）": ")", "。": ". "})


@functools.lru_cache(maxsize=1)
def _book():
    from ..blocks import docs

    with open(os.path.join(os.path.dirname(__file__), "en.yaml"), encoding="utf-8") as f:
        b = yaml.safe_load(f)
    names = {d["name"]: d["name_en"] for d in docs.load().values()}
    pats = sorted(b["patterns"], key=lambda p: len(p) < 3)  # 写了 first 的先试
    return (
        b["exact"],
        names,
        [(re.compile(p[0]), p[1]) for p in pats],
        sorted(b["terms"].items(), key=lambda t: -len(t[0])),
    )


def _tidy(s):
    s = re.sub(r" {2,}", " ", s.translate(PUNCT))
    s = re.sub(r"\)(?=[≥≤])", ") ", s)
    return re.sub(r"\( ", "(", re.sub(r" ([,;:.)])", r"\1", s)).strip()


def _one(s):
    exact, names, pats, terms = _book()
    if not CJK.search(s):
        return _tidy(s)
    if s in exact or s in names:
        return exact[s] if s in exact else names[s]
    for n, e in names.items():  # “块名（单元）：检查项”
        m = re.match(re.escape(n) + r"(?:（([A-Za-z0-9_-]+)）)?[： ](.+)", s, re.S)
        if m:
            return "{}{}: {}".format(e, " ({})".format(m[1]) if m[1] else "", _one(m[2]))
    for pat, to in pats:
        m = pat.fullmatch(s)
        if m:
            return re.sub(r"\\(\d)", lambda g, m=m: _one(m.group(int(g[1])) or ""), to)
    m = re.fullmatch(r"(.+)（([A-Za-z0-9_-]+)）", s)
    if m and CJK.search(m[1]) and _one(m[1]) != m[1]:
        return "{} ({})".format(_one(m[1]), m[2])
    for cut in ("。", "；"):
        if cut in s.strip(cut):
            return {"。": ". ", "；": "; "}[cut].join(_one(x) for x in s.split(cut) if x)
    out = s
    for zh, e in terms:
        out = out.replace(zh, e)
    return s if CJK.search(out) else _tidy(out)


@functools.lru_cache(maxsize=20000)
def en(s):
    """一句话译成英文；译不全的原样返回"""
    if not isinstance(s, str) or not CJK.search(s):
        return s
    out = _one(s)
    return s if CJK.search(out) else out
