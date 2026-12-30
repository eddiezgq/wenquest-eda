# -*- coding: utf-8 -*-
"""板子层自动写全（E4 第 4 步）：摆放、安装孔、铺铜、线宽分类、约束、测试点。

两条路：低压控制板用积木自动摆（autoplace）；电机驱动板和现有驱动板用的块完全一样时，整层照抄它的摆放。
别的板子（市电类）没有自动摆放，只出原理图和计算书。规则都照主控通信板，是示例值。"""

from __future__ import annotations

import copy
import functools
import math
import os
import re

import yaml

from .. import blocks
from ..compose import pins as P
from ..schema import design
from . import autoplace

POWER_RAILS = ("VIN_RAW", "VIN_F", "SW")
NO_PROBE = ("SW", "SW_CB", "FB")  # 开关点、自举、反馈：多一段线会引入干扰


def plan(doc, houses, box):
    """→ (板子层写全的新设计, 走的哪条路)；路 = auto / copy / none"""
    if not autoplace.can_place(doc):
        return _auto(doc, houses["mc-comm"], box), "auto"
    old = houses["drv-joint"]
    if sorted(u["type"] for u in blocks.units(doc)) == sorted(u["type"] for u in blocks.units(old)):
        return _copy(doc, old), "copy"
    return copy.deepcopy(doc), "none"


def _mcu(doc):
    return next((u for b in doc["blocks"] for u in b.get("units") or [] if u["type"] == "mcu_core"), None)


def _copy(doc, old):
    """块一样：板子层照抄；主控引脚也照抄（板子是照那套引脚摆的），信号对不上就不抄"""
    new = copy.deepcopy(doc)
    a, b = _mcu(new)["params"], _mcu(old)["params"]
    if set(a["pin_map"].values()) == set(b["pin_map"].values()):
        a["pin_map"] = dict(b["pin_map"])
    new["board"] = copy.deepcopy(old["board"])
    for k in ("footprints", "nets", "ict_test_points", "back_end_items"):
        if k in old["circuit"]:
            new["circuit"][k] = copy.deepcopy(old["circuit"][k])
    return new


def _auto(doc, house, box):
    new = copy.deepcopy(doc)
    where, holes = autoplace.place(new, house, box)
    _repin(new, where)
    parts, bd = design.all_parts(new), new["board"]
    nets = sorted({n for q in parts for n in q["pins"].values()})
    power = [n for n in new["circuit"]["nets"]["power"] if n != "GND"]
    loads = [u for u in blocks.units(new) if u["type"] == "dio_out_low"]
    by_unit = dict(blocks.generate_by_unit(new))
    pours, pads, amps, outs = [], {}, {}, []
    for u in loads:
        ps, net = by_unit[u["id"]], u["ports"]["VLOAD"]
        diodes = [q["ref"] for q in ps if q["ref"][0] == "D"]
        outs += sorted({q["pins"]["2"] for q in ps if q["ref"][0] == "D"})
        pads[net] = [[ps[0]["ref"], "1"]] + [[d, "1"] for d in diodes]
        amps[net] = round(u["params"]["i_out_a"] * len(diodes), 3)
        pours.append({"net": net, "layer": "F.Cu", "points": _load_pour(where, ps[0]["ref"], diodes)})
    bd.update(holes=[list(h) for h in holes], placement={r: list(v) for r, v in where.items()})
    if pours:
        bd.update(pours=pours, power_pads=pads)
    if outs3 := {u["ports"]["VIN"] for u in blocks.units(new) if u["type"] == "dc_output"}:
        rails, ends = _rails(new, by_unit)
        amps.update(rails)
        bd["power_pads"] = {**pads, **ends}
    new["circuit"]["nets"]["high_current"] = amps
    thin = {"+3V3"} - outs3  # 3.3 V 要往板外供电时，线也要宽
    wide = [n for n in nets if re.sub(r"_\d+$", "", n) in POWER_RAILS or n in power and n not in thin and n not in pads]
    three, two = ["F.Cu", "In2.Cu", "B.Cu"], ["F.Cu", "B.Cu"]
    bd["net_classes"] = [
        {"name": "Power", "track_mm": 0.5, "clearance_mm": 0.2, "nets": wide, "layers": three},
        *(
            [{"name": "Load", "track_mm": 0.5, "clearance_mm": 0.2, "nets": [*pads, *outs], "layers": two}]
            if pads
            else []
        ),
        {"name": "Supply", "track_mm": 0.3, "clearance_mm": 0.15, "nets": sorted(thin & set(nets)), "layers": three},
        {"name": "Ground", "track_mm": 0.3, "clearance_mm": 0.15, "nets": ["GND"]},
    ]
    bd["net_classes"] = [k for k in bd["net_classes"] if k["nets"]]
    for k in ("stackup", "rules"):
        bd[k] = copy.deepcopy(house["board"][k])
    bd["thermal"] = {k: v for k, v in house["board"]["thermal"].items() if k != "heat"}
    bd["thermal"]["ambient_c"] = new["spec"]["ambient_c"]
    bd["thermal"]["heat"] = _heat(new, by_unit)
    bd["constraints"] = _constraints(new, house, by_unit)
    tht = {n for q in parts if q["ref"][0] == "J" for n in q["pins"].values()}
    probe = sorted(set(nets) - tht - set(power) - {"GND"} - {n for n in nets if n.split("_")[0] in NO_PROBE})
    if outs3:  # 电源板：没有直插焊盘的那几路电源也给测试点
        probe = sorted({*probe, *(set(power) - tht)})
    if outs3 and not _mcu(new):  # 只有电源的板子网络少，不许扎针的占比大：别的每个网络都要扎得到
        live = {n for n in nets if not n.startswith("NC")}
        banned = {n for n in live if n.split("_")[0] in NO_PROBE}
        bd["rules"]["ict_coverage_min"] = math.floor((1 - len(banned) / len(live)) * 1000) / 1000
        bd["rules"]["source"] = (
            "只有电源的板子：开关点、自举、反馈不许加测试点，其余网络个个要扎得到；这几个由功能测试量输出电压来验"
        )
    new["circuit"]["ict_test_points"] = {
        "ref_start": 10, "lib": "Connector:TestPoint", "fp": "TestPoint:TestPoint_Pad_D1.0mm",
        "block": "mcu" if _mcu(new) else "power", "power_block": "power", "note": "ICT 测试点", "nets": probe,
    }  # fmt: skip
    return new


def _rails(doc, by_unit):
    """电源板每一路的电流，和电流从哪只焊盘到哪只焊盘 → ({网络: 安培}, {网络: [[位号, 脚]]})"""
    amps, ends = {}, {}

    def pick(u, letter, pin):
        return [[q["ref"], pin] for q in by_unit[u["id"]] if re.fullmatch(letter + r"\d+", q["ref"])]

    us = blocks.units(doc)
    for u in us:  # 供的那头
        if u["type"] == "dc_input":
            net = u["ports"]["VIN"]
            amps[net], ends[net] = doc["spec"]["i_in_a"], [q for q in pick(u, "D", "1")][:1]
        elif u["type"] in ("buck", "ldo"):
            net = u["ports"]["VOUT"]
            amps[net] = u["params"]["i_out_a"]
            ends[net] = pick(u, "L", "2") if u["type"] == "buck" else pick(u, "U", "2")
    for u in us:  # 用的那头
        if u["type"] in ("buck", "ldo") and u["ports"]["VIN"] in ends:
            ends[u["ports"]["VIN"]] += pick(u, "U", "5" if u["type"] == "buck" else "3")
        elif u["type"] == "dc_output" and u["ports"]["VIN"] in ends:
            ends[u["ports"]["VIN"]] += pick(u, "J", "1")
    return amps, ends


def _load_pour(where, j, diodes):
    """负载电源的铺铜：横条盖住各路续流二极管的阴极，左边一竖条接到端子第 1 脚（尺寸照主控通信板）"""
    jx, jy = where[j][:2]
    xs, y = [where[d][0] for d in diodes], where[diodes[0]][1] + 2.0
    a, b, c = jx - 4.25, jx - 1.25, max(xs) + 1.9
    pts = [[a, y - 1.6], [c, y - 1.6], [c, y + 1.4], [b, y + 1.4], [b, jy - 0.8], [jx + 1.65, jy - 0.8],
           [jx + 1.65, jy + 2.2], [a, jy + 2.2]]  # fmt: skip
    return [[round(x, 2), round(v, 2)] for x, v in pts]


def _heat(doc, by_unit):
    out = []
    for u in blocks.units(doc):
        want = {"ldo": ("U", "p_loss"), "dio_out_low": ("Q", "p_cond")}.get(u["type"])
        if want:
            refs = [q["ref"] for q in by_unit[u["id"]] if q["ref"][0] == want[0]]
            out.append({"model": "calc", "refs": refs, "item": "{}.{}".format(u["id"], want[1])})
    return out


def _constraints(doc, house, by_unit):
    """照主控通信板的约束，换成这块板的位号；这里没有的块，它的约束不带"""
    old, first = {u["id"]: u["type"] for u in blocks.units(house)}, {}
    for uid, ps in blocks.generate_by_unit(house):
        first.setdefault(old[uid], [q["ref"] for q in ps])
    out = []
    for u in blocks.units(doc):
        if u["type"] not in first or u["id"] not in by_unit:
            continue
        name = dict(zip(first[u["type"]], [q["ref"] for q in by_unit[u["id"]]], strict=False))
        for k in house["board"]["constraints"]:
            if k["kind"] == "near" and k["ref"] in name and k["to"] in name:
                a, b = name[k["ref"]], name[k["to"]]
                text = k["name"].replace(k["ref"], a).replace(k["to"], b)
                out.append({**k, "key": "near-" + a, "ref": a, "to": b, "name": text})
            elif k["kind"] == "loop" and set(k["refs"]) <= set(name):
                now = {"+24V": u["ports"].get("VIN", "+24V"), "GND": "GND"}
                nets = [now.get(n, n + u["suffix"]) for n in k["nets"]]
                out.append({**k, "key": k["key"] + u["suffix"], "refs": [name[r] for r in k["refs"]], "nets": nets})
    done = {k["key"] for k in out}
    out += [
        k
        for u in blocks.units(doc)
        for k in near_rules(u["type"], by_unit.get(u["id"]) or [])
        if k["key"] not in done
    ]
    edge = next(k for k in house["board"]["constraints"] if k["kind"] == "edge")
    refs = [q["ref"] for ps in by_unit.values() for q in ps if q["ref"][0] == "J"]
    return [*out, {**edge, "refs": refs}]


def near_rules(kind, parts):
    """near_rules.yaml 里这种块的“靠近”规则，换成这一块的位号"""
    by = {}
    for q in parts:
        by.setdefault(re.match("[A-Z]+", q["ref"])[0], []).append(q["ref"])
    out = []
    for r in _near_table().get(kind, []):
        if r.get("each"):
            pairs = list(zip(by.get(r["ref"], []), by.get(r["to"], []), strict=False))
        else:
            a, b = (by.get(r[k][0], [])[int(r[k][1:]) - 1 :][:1] for k in ("ref", "to"))
            pairs = list(zip(a, b, strict=False))
        for a, b in pairs:
            out.append(
                {
                    "key": "near-" + a, "kind": "near",
                    "name": "{}：{} 到 {} 第 {} 脚".format(r["name"], a, b, r["pin"]),
                    "ref": a, "to": b, "pin": r["pin"], "max_mm": r["max_mm"], "source": "示例值",
                }
            )  # fmt: skip
    return out


@functools.lru_cache(maxsize=1)
def _near_table():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "near_rules.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def _repin(doc, where):
    """普通输入输出脚彼此一样：摆好以后重新挑脚，让线短、少交叉。外设用的脚不动"""
    u = _mcu(doc)
    if u is None:
        return
    mcu, pm = u["params"]["mcu"], dict(u["params"]["pin_map"])
    tab, note = P.table(mcu), P.roles()["mcu"][mcu]
    role, out_low = set(), set()
    for v in blocks.units(doc):
        for w in P.roles()["types"][v["type"]].get("mcu") or []:
            for kind in ("in", "out", "out_low"):
                for name in w.get(kind, []):
                    head = name.replace("{}", "")
                    hit = {n for p, n in v["ports"].items() if (p.startswith(head) if "{}" in name else p == name)}
                    role |= hit
                    out_low |= hit if kind == "out_low" else set()
    nets = sorted(n for n in pm.values() if n in role)
    x0, y0, rot = where["U10"][:3]
    ends = {
        n: [where[q["ref"]] for q in design.all_parts(doc) if q["ref"] != "U10" and n in q["pins"].values()]
        for n in nets
    }

    def at(pin):
        """LQFP-48 第几脚在哪：1–12 左、13–24 下、25–36 右、37–48 上，再按芯片角度转"""
        k, s = (int(pin) - 1) % 12, (int(pin) - 1) // 12
        a = -2.75 + 0.5 * k
        x, y = ((-4.2, a), (a, 4.2), (4.2, -a), (-a, -4.2))[s]
        for _ in range(int(rot) // 90 % 4):
            x, y = y, -x
        return x0 + x, y0 + y

    busy = {p for p, n in pm.items() if n not in role}
    free = [p for p in sorted(tab, key=int) if p not in busy and tab[p]["name"] not in note["weak"]]
    if len(free) < len(nets):
        return

    def cost(n, p):
        if n in out_low and tab[p]["name"] in note["pulled_up_at_reset"]:
            return 1e6
        x, y = at(p)
        return min(abs(x - e[0]) + abs(y - e[1]) for e in ends[n])

    slots = list(nets) + [None] * (len(free) - len(nets))
    better = True
    while better:  # 两两对调，直到没有更短的
        better = False
        for i in range(len(free)):
            for j in range(i + 1, len(free)):
                now = sum(cost(slots[k], free[k]) for k in (i, j) if slots[k])
                new = sum(cost(n, p) for n, p in ((slots[j], free[i]), (slots[i], free[j])) if n)
                if new < now - 1e-6:
                    slots[i], slots[j], better = slots[j], slots[i], True
    keep = {p: n for p, n in pm.items() if n not in role}
    keep.update({p: n for p, n in zip(free, slots, strict=True) if n})
    u["params"]["pin_map"] = {p: keep[p] for p in sorted(keep, key=int)}
