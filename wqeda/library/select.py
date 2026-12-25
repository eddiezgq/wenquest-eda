# -*- coding: utf-8 -*-
"""选型核对（E2 第 6 步）：把库里同品类的型号逐个放进功能块重算，列出够用的、待核对的、判不了的、不够的。

只列，不替人换。结论全由计算器定，不调 AI、不联网。"""

from __future__ import annotations

import copy

from .. import blocks
from ..blocks import docs
from ..schema import design as D
from . import categories

GROUPS = ("够用", "待核对", "判不了", "不够")
RANK = {"fail": 3, "unknown": 2, "pending": 1, "pass": 0}


def part_params(unit):
    """这个单元里哪些参数是器件型号"""
    return [k for k, m in docs.load()[unit["type"]]["params"].items() if m.get("is_part") and k in unit["params"]]


def _checks(doc, unit_id, devices):
    d = {"derating": doc["spec"]["derating"], "devices": devices}
    # 计算器之间靠 d 传中间量（母线电流、散热……），所以整份设计按顺序算，只取这个单元的
    parts, out = D.all_parts(doc), {}
    for u in blocks.units(doc):
        _, checks = blocks.CALCULATORS[u["type"]](u, doc["spec"], d, parts)
        if u["id"] == unit_id:
            out = {i: c for i, c in enumerate(checks)}
    return out


def _key(p, now):
    """关键参数和现用的并排：[(名称, 单位, 这个, 现用)]。导通电阻大十几倍、耐压照样够的管子，要让人一眼看见"""
    out = []
    for k, m in categories()[p["category"]].items():
        a, b = ((x["params"].get(k) or {}).get("value") for x in (p, now))
        if m.get("key") and (a is not None or b is not None):
            out.append((m["name"], m["unit"], a, b))
    return out


def _margin(c):
    need, have = c.get("need"), c.get("have")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (need, have)) and need:
        return have / need
    return None


def candidates(doc, unit_id, param, devices):
    """→ {current, rows: [{part, group, package, checks: [{name, status, need, have, unit, margin}]}]}"""
    unit = next((u for b in doc["blocks"] for u in b.get("units") or [] if u["id"] == unit_id), None)
    if unit is None:
        raise ValueError("设计里没有单元 {}".format(unit_id))
    if param not in part_params(unit):
        raise ValueError("{} 里能换型号的参数是：{}".format(unit_id, "、".join(part_params(unit)) or "没有"))
    now = unit["params"][param]
    entry = devices.entries.get(now)
    if entry is None:
        raise ValueError("库里没有现在用的 {}，不知道是哪个品类；先把它建进库".format(now))
    rows = []
    for name, p in sorted(devices.entries.items()):
        if p["category"] != entry["category"]:
            continue
        trial = copy.deepcopy(doc)
        u = next(u for b in trial["blocks"] for u in b.get("units") or [] if u["id"] == unit_id)
        u["params"][param] = name
        try:
            checks = _checks(trial, unit_id, devices)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            rows.append({"part": name, "group": "判不了", "why": "算不下去：{}".format(e), "checks": []})
            continue
        worst = max((RANK[c["status"]] for c in checks.values()), default=2)
        fp = (p.get("envelope") or {}).get("footprint")
        old = (entry.get("envelope") or {}).get("footprint")
        rows.append(
            {
                "part": name,
                "maker": p.get("maker", ""),
                "group": {0: "够用", 1: "待核对", 2: "判不了", 3: "不够"}[worst],
                "why": "",
                "key": _key(p, entry),
                "package": "没录" if not fp or not old else "相同" if fp == old else "不同（{}）".format(fp),
                "checks": [
                    {k: c.get(k) for k in ("name", "status", "need", "have", "unit")} | {"margin": _margin(c)}
                    for c in checks.values()
                ],
            }
        )
    rows.sort(key=lambda r: (GROUPS.index(r["group"]), r["part"]))
    return {"unit": unit_id, "param": param, "current": now, "category": entry["category"], "rows": rows}


ZH = {"pass": "通过", "fail": "不通过", "unknown": "未知", "pending": "待核对"}


def _v(x):
    return "—" if x is None else "{:.4g}".format(x) if isinstance(x, float) else str(x)


def to_markdown(res):
    L = ["# 选型核对：{} 的 {}".format(res["unit"], res["param"]), ""]
    L += ["现在用 {}。只列，不替你换。".format(res["current"]), ""]
    L += ["**“够用”只说计算书里的判定都过了。没算发热，没核对引脚；封装不同的要改板子。**", ""]
    L += ["换之前看关键参数，再重出报告看温升。", ""]
    for g in GROUPS:
        hit = [r for r in res["rows"] if r["group"] == g]
        L += ["## {}（{} 个）".format(g, len(hit)), ""]
        for r in hit:
            L += ["**{}**{}{}".format(r["part"], "（现用）" if r["part"] == res["current"] else "",
                                      "，封装" + r["package"] if r.get("package") else ""), ""]
            if r["why"]:
                L += [r["why"], ""]
                continue
            if r["key"] and r["part"] != res["current"]:
                L += ["关键参数（括号里是现用的）：" + "；".join(
                    "{} {}（{}）{}".format(n, _v(a), _v(b), u) for n, u, a, b in r["key"]), ""]
            L += ["| 判定 | 要求 | 实有 | 倍数 | 结论 |", "|---|---|---|---|---|"]
            for c in r["checks"]:
                u = " " + c["unit"] if c["unit"] else ""
                L.append("| {} | {}{} | {}{} | {} | {} |".format(
                    c["name"], _v(c["need"]), u, _v(c["have"]), u if c["have"] is not None else "",
                    _v(c["margin"]), ZH[c["status"]]))
            L.append("")
    return "\n".join(L)
