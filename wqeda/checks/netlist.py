# -*- coding: utf-8 -*-
"""资料和接线两项（E1，ADR-0007）：只看展开后的电路和功能块说明，不用板子。

    N1 要贴、要采购的件都有物料编号        N2 每个功能块的端口和必接关系都接对了
    N3 数字输出的负载要是从板子的输入口取电，保险丝、防反接二极管带得动（E6；没有这两种块就不列这一项）
    N4 每一路电源供得上下游加起来的电流（E10，ADR-0018；没有供电的块就不列）

N2 查的是“这个功能块该怎么接”：栅极电阻、自举电容、采样线、终端电阻……规则写在 wqeda/blocks/<种类>.yaml。"""

from __future__ import annotations

import re

from .. import supply
from ..blocks import common as c
from ..blocks import docs
from .basic import FAIL, MAX_AT, PASS, UNKNOWN

NOT_BOUGHT = re.compile(r"^(TP|NT|H|FID)\d")  # 测试点、网络连接点、安装孔、定位点：不买、不贴
WHY = {
    "N1": "没有物料编号，这个件进不了物料清单：买不到、也贴不上，板子就少一个件",
    "N2": "功能块接错或漏接，规格算得再对，板子也不工作，还可能烧管子",
    "N3": "输入口只按板子自己的用电选保险丝；负载电流也从这里走，一开输出就烧保险丝",
    "N4": "下游加起来比这一路定的电流多，电压会被拉低，芯片过热或进保护",
}
NAME = {
    "N1": "要贴、要采购的件都有物料编号",
    "N2": "功能块接线",
    "N3": "输入口带得动输出负载",
    "N4": "每一路电源供得上下游",
}


def _r(key, status, value, limit, unit, at=(), detail=""):
    return {
        "key": key,
        "name": NAME[key],
        "status": status,
        "why": WHY[key],
        "value": value,
        "limit": limit,
        "unit": unit,
        "at": list(at)[:MAX_AT],
        "count": len(at),
        "detail": detail,
    }


def n1_items(x):
    need = [q for q in x["parts"] if not NOT_BOUGHT.match(q["ref"])]
    miss = [[q["ref"], q["value"]] for q in need if not q.get("item")]
    if not need:
        return _r("N1", UNKNOWN, None, None, "个", detail="电路里没有要采购的器件")
    return _r(
        "N1",
        FAIL if miss else PASS,
        len(need) - len(miss),
        len(need),
        "个",
        miss,
        "没有物料编号：" + "、".join("{}（{}）".format(*m) for m in miss[:MAX_AT]) if miss else "",
    )


def _want(w):
    if w["kind"] == "between":
        a, b = w["nets"]
        return "要有 {}{} 接在 {} 和 {} 之间{}".format(
            "{} 个 ".format(w["count"]) if w.get("count", 1) > 1 else "",
            w["parts"],
            a,
            b,
            "，第 1 脚接 {}".format(a) if w.get("polar") else "",
        )
    return "{} 的 {} 脚要接 {}".format(w.get("value") or w.get("lib"), w["pin"], w["net"])


def unit_problems(unit, units, parts):
    """一个单元接错、漏接的地方：[(哪一条, 说明)]；parts = 它所在功能块的器件"""
    out, chips = [], {}
    nets = {n for q in parts for n in q["pins"].values()}
    for port, net in (unit.get("ports") or {}).items():
        if net not in nets:
            out.append(("端口 " + port, "没有器件接到 {}".format(net)))
    for w in docs.wiring(unit, units):
        if w["kind"] == "between":
            if len(docs.meets(w, parts)) < w.get("count", 1):
                out.append((w["name"], _want(w)))
        else:
            chips.setdefault((w.get("role") or w.get("param") or w.get("lib"), w["at"]), []).append(w)
    for rules in chips.values():
        # 同一颗器件的几个脚要一起对：只各自成立不算（两相的线对调时，每一条在另一颗上都“成立”）
        hits = [set(docs.meets(w, parts)) for w in rules]
        if set.intersection(*hits):
            continue
        best = max(sorted(set.union(*hits)), key=lambda r: sum(r in h for h in hits), default=None)
        for w, h in zip(rules, hits, strict=True):
            if best not in h:
                out.append((w["name"], _want(w) + ("（{}）".format(best) if best else "")))
    return out


def n2_wiring(doc, x):
    units = [u for b in doc["blocks"] for u in b.get("units") or []]
    if not units:
        return _r("N2", UNKNOWN, None, None, "处", detail="设计描述里没有功能块单元，不知道该怎么接")
    bad, blind, n = [], [], 0
    for b in doc["blocks"]:
        mine = [q for q in x["parts"] if q["block"] == b["key"]]
        for u in b.get("units") or []:
            if u["type"] not in docs.load():
                blind.append(u["type"])
                continue
            n += len(docs.wiring(u, units)) + len(u.get("ports") or {})
            if mine or docs.wiring(u, units):
                bad += [[u["id"], what, why] for what, why in unit_problems(u, units, mine)]
    text = "；".join("{}：{}，{}".format(*a) for a in bad[:MAX_AT])
    if blind:
        text += ("；" if text else "") + "没有说明文件的功能块：" + "、".join(blind)
    return _r("N2", FAIL if bad else UNKNOWN if blind else PASS, n - len(bad), n, "处", bad, text)


def n3_load(doc, x):
    """负载电源和输入口后面的电源是不是同一条线：是，就按板子用电 + 全部输出同时开来查"""
    units = [u for b in doc["blocks"] for u in b.get("units") or []]
    ins = [u for u in units if u["type"] == "dc_input"]
    outs = [u for u in units if u["type"] == "dio_out_low"]
    if not ins or not outs:
        return None
    spec, m = doc["spec"], doc["spec"]["derating"]
    worst, words, bad = PASS, [], []
    have = need = None
    for u in ins:
        vin = u["ports"]["VIN"]
        mine = [q for q in outs if q["ports"]["VLOAD"] == vin]
        if not mine:
            continue
        load = sum(len(q["params"]["channels"]) * q["params"]["i_out_a"] for q in mine)
        if spec.get("i_in_a") is None:
            worst = UNKNOWN
            words.append("规格没写板子自己用多少电（i_in_a）")
            continue
        amps = spec["i_in_a"] + load
        for key, k, what in (("fuse", m["fuse"], "保险丝"), ("d_reverse", m["diode"], "防反接二极管")):
            got = c.rating(u["params"][key], "A")
            if got is None or got < k * amps:
                worst = FAIL if got is not None else UNKNOWN if worst != FAIL else worst
                bad.append([u["id"], what])
                have, need = got, round(k * amps, 3)
                words.append(
                    "{} {}：板子 {:g} A 加负载 {:g} A，留 {:g} 倍要 {:g} A".format(
                        what, u["params"][key], spec["i_in_a"], load, k, k * amps
                    )
                )
    if not bad and worst == PASS and all(q["ports"]["VLOAD"] not in {u["ports"]["VIN"] for u in ins} for q in outs):
        words.append("负载电源从输出端子单独进，不经过输入口的保险丝")
    return _r("N3", worst, have, need, "A", bad, "；".join(words))


def n4_supply(doc):
    """每一路电源：下游已知的电流加起来，不超过这一路定的；有下游没数据又没超，判未知"""
    rows = supply.chains([u for b in doc["blocks"] for u in b.get("units") or []], doc["spec"])
    if not rows:
        return None
    over = [r for r in rows if r["have"] is not None and r["need"] > r["have"] + 1e-9]
    dim = [r for r in rows if r not in over and (r["blind"] or r["have"] is None)]
    worst = max(over or rows, key=lambda r: r["need"] / r["have"] if r["have"] else 0)
    words = [
        "{} 这一路定 {:g} A，下游要 {:.3g} A：{}".format(
            r["net"], r["have"], r["need"], "、".join("{} {:.3g} A".format(i, a) for i, a in r["rows"] if a is not None)
        )
        for r in over
    ]
    words += ["{} 上 {} 用多少电没有数据".format(r["net"], "、".join(r["blind"])) for r in dim if r["blind"]]
    words += ["{} 这一路能给多少没写".format(r["net"]) for r in dim if r["have"] is None]
    status = FAIL if over else UNKNOWN if dim else PASS
    bad = [[r["id"], r["net"]] for r in over]
    have = None if worst["have"] is None else round(worst["have"], 3)
    return _r("N4", status, have, round(worst["need"], 3), "A", bad, "；".join(words))


def run(doc, x):
    return [r for r in (n1_items(x), n2_wiring(doc, x), n3_load(doc, x), n4_supply(doc)) if r]
