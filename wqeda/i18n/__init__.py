# -*- coding: utf-8 -*-
"""程序写的中文 → 英文（en.yaml 面板用，pack.yaml 资料包用，library.yaml 建库命令用）。

只管显示：判定、记录都不看这里。译不出的原样返回，不猜。"""

from __future__ import annotations

import csv
import functools
import html
import io
import os
import re

import yaml

CJK = re.compile("[\u3400-\u9fff]")
PUNCT = str.maketrans({"，": ", ", "；": "; ", "：": ": ", "、": ", ", "（": " (", "）": ")", "。": ". "})


@functools.lru_cache(maxsize=1)
def _book():
    from ..blocks import docs

    b = {"exact": {}, "patterns": [], "terms": {}}
    # 同一句两份都有时，用 en.yaml 的（面板上看到的）
    for name in ("schematic.yaml", "library.yaml", "pack.yaml", "en.yaml"):
        with open(os.path.join(os.path.dirname(__file__), name), encoding="utf-8") as f:
            one = yaml.safe_load(f)
        for k in ("exact", "terms"):
            b[k].update(one[k])
        b["patterns"] += one["patterns"]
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
    if s.endswith("。") and s[:-1] in exact:
        return exact[s[:-1]] + "."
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
    for cut in ("。", "；", "、"):
        if cut in s.strip(cut):
            return {"。": ". ", "；": "; ", "、": ", "}[cut].join(_one(x) for x in s.split(cut) if x)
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


def shown(s):
    """写在图上的字：出板子时界面是英文（WQ_LANG=en）就译成英文。译不全的（人写的需求）原样写"""
    return en(s) if os.environ.get("WQ_LANG") == "en" else s


def frame_title(s, room=60):
    """图框里的标题只有一行，约放得下 60 个字母（汉字和全角标点算两个），长了会伸出图框。
    只截 AI 起草时照抄需求的那种，末尾加省略号；全文在原理图首页上"""
    said = shown(s)
    if not s.startswith("AI 起草") or sum(1 + (ord(c) > 0x2E7F) for c in said) <= room:
        return said
    out, used = "", 2
    for c in said:
        used += 1 + (ord(c) > 0x2E7F)
        if used > room:
            break
        out += c
    if out[-1:].isascii() and out[-1:].isalnum() and said[len(out)].isascii() and said[len(out)].isalnum():
        head, _, word = out.rpartition(" ")
        out = head if len(word) < 20 else out  # 别把一个英文词切成两半；没有空格的长串照截
    return out.rstrip(" ,，、。:：") + " …"


def en_cell(s):
    """一格里用“；”“：”隔开的几句各译各的：有一句是资料（规格书原名、人写的说明）译不了，别的照译"""
    if en(s) != s or not CJK.search(s):
        return en(s)
    for cut, to in (("；", "; "), ("：", ": ")):
        if cut in s:
            return to.join(en_cell(x) for x in s.split(cut))
    return s


def en_html(page):
    """网页里的字逐段译，标签和数不动"""
    head, css, rest = page.partition("</style>")
    lead, open_, style = head.partition("<style>")

    def one(m):
        raw = html.unescape(m[1])
        core = raw.strip()
        if not core:
            return m[0]
        new = en_cell(core)
        new = new if CJK.search(new) else _tidy(new)  # 没有汉字的格子里也会有全角逗号
        return ">" + html.escape(raw.replace(core, new), quote=False) + "<"

    turn = functools.partial(re.sub, ">([^<]+)<", one)
    return turn(lead).replace("lang='zh-CN'", "lang='en'") + open_ + style + css + turn(rest)


def en_md(text):
    """markdown 逐行译：表格逐格，标题、列表、加粗的记号不动"""

    def line(s):
        if s.startswith("|"):
            return "| " + " | ".join(en_cell(c.strip()) for c in s.strip("|").split("|")) + " |"
        m = re.fullmatch(r"(#+ |- )?(\*\*(?=[^*]+\*\*$))?(.*?)(\*\*)?", s)
        if m[2] and m[4]:
            return (m[1] or "") + "**" + en_cell(m[3]) + "**"
        lead = m[1] or ""
        return lead + en_cell(s[len(lead) :])

    return "\n".join(line(s) for s in text.split("\n"))


def en_csv(text):
    """表格逐格译；头上的 BOM 留着，Excel 才认得"""
    bom = text[:1] if text[:1] == "\ufeff" else ""
    out = io.StringIO()
    rows = csv.reader(io.StringIO(text[len(bom) :]))
    csv.writer(out, lineterminator="\n").writerows([en_cell(c) for c in r] for r in rows)
    return bom + out.getvalue()
