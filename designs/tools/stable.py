# -*- coding: utf-8 -*-
"""板子文件里的编号（uuid）按内容重发（E3）：KiCad 每次新建都给随机编号，文件里的先后又按编号排，
同样的板子存两次就不一样。编号改成由内容算出来，重新布线两次得到的文件才能一字不差。"""
from __future__ import annotations

import re
import uuid

import sexp

SPACE = uuid.UUID("6f1c0a52-3f0e-5c55-9a65-1f5e0b8f9d10")  # 随便定的一个固定值


def _canon(node):
    """不看编号、不看先后的内容"""
    if not isinstance(node, list):
        return repr(str(node))
    if node and node[0] == "uuid":
        return ""
    kids = [_canon(k) for k in node]
    if any(isinstance(k, list) for k in node):
        kids = kids[:1] + sorted(kids[1:])
    return "(" + " ".join(kids) + ")"


def _walk(node, parent, out):
    own = next((k[1] for k in node if isinstance(k, list) and len(k) == 2 and k[0] == "uuid"), None)
    me = parent
    if own is not None:
        me = parent + _canon(node)
        out.append((me, own))
    for k in node:
        if isinstance(k, list):
            _walk(k, me, out)


def renumber(path):
    """重发编号，返回改了几个"""
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    rows, new, seen = [], {}, {}
    _walk(sexp.parse(txt), "", rows)
    for key, old in rows:  # 内容完全一样的几件（重叠的线）：编号按第几件区分，换了先后也还是同一组编号
        n = seen[key] = seen.get(key, 0) + 1
        new[old] = str(uuid.uuid5(SPACE, "{}#{}".format(key, n)))
    txt = re.sub(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", lambda m: new.get(m.group(0), m.group(0)), txt)
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)
    return len(new)
