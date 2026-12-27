# -*- coding: utf-8 -*-
"""拼块（E4 第 1 步）：一张“用哪几种功能块、各几个、参数多少”的单子 → 设计描述。

接线按端口：电源按电压找供它的那块，块和块之间同名的信号直接相连，剩下的信号接主控、由 pins.py 分脚。
AI 只交单子；网络名、位号、引脚都在这里定。纯计算，不联网、不调 AI。"""

from __future__ import annotations

import copy

from .. import blocks
from ..blocks import docs
from . import pins as P

POWER = ("power", "power_stage")


class ComposeError(ValueError):
    """拼不成：带全部原因"""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("；".join(self.problems))


def rail(v):
    """电压 → 网络名：24 → +24V，3.3 → +3V3"""
    a, _, b = "{:g}".format(v).partition(".")
    return "+{}V{}".format(a, b)


def _look(path, spec, params):
    box, _, key = path.partition(".")
    return (spec if box == "spec" else params).get(key)


def _units(picks):
    """单子 → 单元：同一种只有一个时按种类叫，有几个时编 _1、_2，内部网络加同样的后缀"""
    total, seen, out = {}, {}, []
    for q in picks:
        total[q["type"]] = total.get(q["type"], 0) + 1
    for q in picks:
        t = q["type"]
        n = seen[t] = seen.get(t, 0) + 1
        many = total[t] > 1
        u = {"type": t, "id": "{}_{}".format(t, n) if many else t, "params": copy.deepcopy(q.get("params") or {})}
        if many:
            u["suffix"] = "_{}".format(n)
        out.append((u, n if many else None))
    return out


def _numbered(name, n):
    return name if n is None else name + ("_" if name[-1].isdigit() else "") + str(n)


def _wire(units, spec, bad):
    """给每个单元写端口接哪个网络（主控除外）；→ [(单元, 端口, 说明, 网络)]"""
    everyone = [u for u, _ in units]
    rows = []
    for u, n in units:
        if u["type"] == "mcu_core":
            continue
        role = P.roles()["types"][u["type"]]
        u["ports"] = {}
        for port, m in docs.ports(u, everyone).items():
            net = port
            if port in (role.get("rails") or {}):
                v = _look(role["rails"][port], spec, u["params"])
                if v is None:
                    bad.append("{} 的 {} 接哪一路电源定不了：缺 {}".format(u["id"], port, role["rails"][port]))
                    continue
                net = rail(v)
            elif m["kind"] == "signal" or port in (role.get("external") or []):  # 放几个时各接各的
                net = _numbered(port, n)
            u["ports"][port] = net
            rows.append((u, port, m, net))
    return rows


def _check_power(rows, bad):
    """每一路电源有人供、只有一家供"""
    give, take = {}, {}
    for u, port, m, net in rows:
        if m["kind"] in POWER:
            ext = port in (P.roles()["types"][u["type"]].get("external") or [])
            (give if m["dir"] == "out" or ext else take).setdefault(net, []).append(u["id"])
    for net, who in take.items():
        if net not in give:
            bad.append("{} 没有谁供：{} 要用".format(net, "、".join(who)))
    outs = {}
    for u, _, m, net in rows:
        if m["kind"] in POWER and m["dir"] == "out":
            outs.setdefault(u["id"], []).append(net)
    for uid, nets in outs.items():
        if not any(n in take for n in nets):
            bad.append("{} 供的电没有谁用（{}）：多余，去掉".format(uid, "、".join(nets)))
    for net, who in give.items():
        if len(who) > 1:
            bad.append("{} 有不止一家在供：{}".format(net, "、".join(who)))


def _wants(units, rows, bad):
    """接主控的信号，按外设分组。块和块之间已经连上的不再进主控"""
    ends = {}
    for u, _, m, net in rows:
        if m["kind"] in ("signal", *POWER):
            ends.setdefault(net, []).append((u["id"], m["dir"]))
    done = {net for net, es in ends.items() if len({i for i, _ in es}) > 1 and any(d == "out" for _, d in es)}
    wants, named = [], set()
    everyone = [u for u, _ in units]
    for u, _ in units:
        for w in P.roles()["types"][u["type"]].get("mcu") or []:
            each = docs._values(w["each"], u, everyone) if "each" in w else [None]

            def put(s, i, x, u=u):
                s = s if x is None else s.replace("{}", str(x)).replace("#", str(i))
                return u["ports"].get(s, s)

            if "from" in w:
                pins = {}
                for i, x in enumerate(each, 1):
                    pins.update({put(a, i, x): b.replace("#", str(i)) for a, b in w["pins"].items()})
                wants.append({"from": w["from"], "pins": pins})
                named |= set(pins)
            else:
                kind = next(k for k in P.SINGLE if k in w)
                nets = [put(a, i, x) for i, x in enumerate(each, 1) for a in w[kind]]
                wants += [{kind: n} for n in nets]
                named |= set(nets)
    for u, port, m, net in rows:
        if m["kind"] == "signal" and net not in done and net not in named:
            bad.append("{} 的信号 {} 没有去处：别的块不接它，也没写要主控的哪种脚".format(u["id"], port))
    return [w for w in wants if not ("from" not in w and set(w.values()) <= done)]


def _offsets(doc, bad):
    """同一种放几个时给后面的错开位号：每次加 100，直到不和别人撞"""
    taken = {q["ref"] for q in doc["circuit"]["parts"]}
    units = [u for b in doc["blocks"] for u in b["units"]]
    one = {"spec": doc["spec"], "circuit": {"generate": None}}
    for u in units:
        if u["type"] not in blocks.GENERATORS:
            continue
        one["blocks"] = [{"key": "x", "units": [{**u, "ref_offset": 0}]}]
        one["circuit"]["generate"] = [u["type"]]
        refs = [q["ref"] for q in blocks.generate(one)]
        for k in range(0, 1000, 100):
            mine = {r.rstrip("0123456789") + str(int(r.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) + k) for r in refs}
            if not mine & taken:
                break
        else:
            bad.append("{} 的位号错不开".format(u["id"]))
        if k:
            u["ref_offset"] = k
        taken |= mine


def compose(name, spec, picks, board, notice="", mcu_note="主控（示例选型）"):
    """picks = [{type, params}]，要几个就写几条。→ 设计描述；拼不成报 ComposeError"""
    known = P.roles()["types"]
    bad = ["没有这种功能块：{}".format(q.get("type")) for q in picks if q.get("type") not in known]
    have = {q.get("type") for q in picks}
    for _, need in blocks.MULTI.values():
        if have & set(need) and not set(need) <= have:
            say = ["、".join(blocks.NAMES[t][0] for t in ts) for ts in (need, [t for t in need if t not in have])]
            bad.append("{} 要一起用，缺 {}".format(*say))
    if bad:
        raise ComposeError(bad)
    spec, units = copy.deepcopy(spec), _units(picks)
    rows = _wire(units, spec, bad)
    cores = [u for u, _ in units if u["type"] == "mcu_core"]
    if cores:  # 主控自己用 3.3 V
        rows += [(cores[0], "+3V3", {"kind": "power", "dir": "in"}, "+3V3")]
    _check_power(rows, bad)
    wants = _wants(units, rows, bad)
    if len(cores) > 1:
        bad.append("主控只能放一颗，单子里有 {} 颗".format(len(cores)))
    elif wants and not cores:
        bad.append("有信号要接主控，单子里没有主控：{}".format("、".join(P.describe(w) for w in wants[:4])))
    elif cores:
        mcu = cores[0]["params"].get("mcu")
        if mcu not in P.roles()["mcu"]:
            bad.append("没有主控 {} 的引脚表，有表的是 {}".format(mcu, "、".join(P.roles()["mcu"])))
        elif not bad:
            try:
                pin_map, _ = P.assign(mcu, wants)
            except ValueError as e:
                raise ComposeError([str(e)]) from None
            p = cores[0]["params"]
            p.setdefault("mcu_note", mcu_note)
            p["pin_map"] = pin_map
            p["required_nets"] = [n for w in wants if "from" in w for n in w["pins"]] + ["SWDIO", "SWCLK", "NRST"]
            cores[0]["ports"] = {n: n for n in docs.ports(cores[0])}
    if bad:
        raise ComposeError(bad)
    doc = _doc(name, spec, [u for u, _ in units], rows, board, notice)
    _offsets(doc, bad)
    if bad:
        raise ComposeError(bad)
    items = {q["item"] for q in blocks.generate(doc) if str(q["item"] or "").startswith("CONN")}
    doc["circuit"]["back_end_items"] = sorted(items)
    return doc


def _doc(name, spec, units, rows, board, notice):
    pages, types = P.roles()["pages"], P.roles()["types"]
    sheets = [
        {"key": k, **v, "units": [u for u in units if types[u["type"]]["page"] == k]}
        for k, v in pages.items()
        if any(types[u["type"]]["page"] == k for u in units)
    ]
    gen, multi = [], {t: g for g, (_, need) in blocks.MULTI.items() for t in need}
    for u in (u for s in sheets for u in s["units"]):
        g = multi.get(u["type"], u["type"])
        if g not in gen and (g in blocks.GENERATORS or g in blocks.MULTI):
            gen.append(g)
    power = list(dict.fromkeys(net for _, _, m, net in rows if m["kind"] == "power"))
    return {
        "format": "wqeda.design/1.1",
        "name": name,
        "rev": "A",
        "title": None,
        "notice": notice or "示例设计，未经硬件验证，不能直接投产。",
        "spec": spec,
        "blocks": sheets,
        "circuit": {
            "generate": gen,
            "parts": [],
            "footprints": {},
            "nets": {"nc": [], "power": [*power, "GND"], "high_current": {}},
            "back_end_items": [],
        },
        "board": {**copy.deepcopy(board), "placement": {}},
    }
