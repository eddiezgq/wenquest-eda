# -*- coding: utf-8 -*-
"""功能块说明（E1，格式 wqeda.block/1.0）：本目录每种功能块一份 <种类>.yaml——端口、参数、包络、必接关系。
这里读它们、按一块板的参数展开（每相一套、每路一套的端口），核对单元的参数和端口。纯计算，不联网、不调 AI。"""

from __future__ import annotations

import functools
import glob
import os
import re

import yaml

from ..schema import structure

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = {"number": "number", "integer": "integer", "string": "string", "list": "array", "map": "object"}


@functools.lru_cache(maxsize=1)
def load():
    """{种类: 说明}；格式不对直接报错（这些文件随程序走，不是用户写的）"""
    out = {}
    for path in sorted(glob.glob(os.path.join(HERE, "*.yaml"))):
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        bad = structure.check("block", d)
        if bad:
            raise ValueError("{}：{}".format(os.path.basename(path), "；".join(bad)))
        out[d["type"]] = d
    return out


def _values(name, unit, units):
    """重复用的那组值：先看自己的参数，没有就看同一块板别的单元（驱动、采样跟着半桥的相走）"""
    for u in [unit] + list(units):
        v = (u.get("params") or {}).get(name)
        if isinstance(v, dict):
            return list(dict.fromkeys(str(x) for x in v.values()))  # 主控引脚分配表：接了哪些网络
        if isinstance(v, list):
            return [x[1] if isinstance(x, list) else x for x in v]  # [名称, 网络] 取网络
    return []


def ports(unit, units=()):
    """{端口名: 说明}：带 each 的按这块板的参数展开；固定端口排前面，重复的端口不盖掉它们"""
    d = load()[unit["type"]]
    out = {k: v for k, v in d["ports"].items() if "each" not in v}
    for k, v in d["ports"].items():
        for x in _values(v["each"], unit, units) if "each" in v else ():
            out.setdefault(k.replace("{}", str(x)), v)
    return out


def wiring(unit, units=()):
    """这个单元的必接关系，展开成一条一条；网络名按单元的端口接法换成板上的名字"""
    d, net, tail = load()[unit["type"]], unit.get("ports") or {}, unit.get("suffix", "")
    out = []
    for w in d.get("wiring") or []:
        for x in _values(w["each"], unit, units) if "each" in w else [None]:
            def put(s, x=x):
                s = s if x is None else s.replace("{}", str(x))
                return net.get(s, s + tail)

            r = {**w, "name": w["name"] + ("" if x is None else "（{}）".format(x)), "at": x}
            r.pop("each", None)
            if "nets" in w:
                r["nets"] = [put(s) for s in w["nets"]]
            if "net" in w:
                r["net"] = put(w["net"])
            if "param" in w:
                r["value"] = unit["params"].get(w["param"])
            out.append(r)
    return out


def meets(rule, parts):
    """满足这条必接关系的器件位号（parts = 这个单元所在功能块的器件）"""
    hit = []
    for q in parts:
        pins = q["pins"]
        if rule["kind"] == "pin":
            same = q.get("value") == rule["value"] if "value" in rule else q.get("lib") == rule.get("lib")
            if same and pins.get(str(rule["pin"])) == rule["net"]:
                hit.append(q["ref"])
        elif re.fullmatch(re.escape(rule["parts"]) + r"\d.*", q["ref"]):
            a, b = rule["nets"]
            if (pins.get("1"), pins.get("2")) == (a, b) if rule.get("polar") else set(pins.values()) == {a, b}:
                hit.append(q["ref"])
    return hit


def check_unit(unit, units=()):
    """单元的参数、端口和说明对不对得上 → 问题清单"""
    t, p = unit.get("type"), []
    d = load().get(t)
    if d is None:
        return ["不认识的功能块种类 {}".format(t)]
    who = "单元 {}（{}）".format(unit.get("id") or t, d["name"])
    prm = unit.get("params") or {}
    for k, m in d["params"].items():
        if m.get("required", True) and k not in prm:
            p.append("{}缺参数 {}（{}）".format(who, k, m.get("note", "")))
    for k, v in prm.items():
        m = d["params"].get(k)
        if m is None:
            p.append("{}有不认识的参数 {}".format(who, k))
        elif not structure.is_type(v, KINDS[m["type"]]):
            p.append("{}的参数 {} 应是{}".format(who, k, structure.TYPES[KINDS[m["type"]]]))
        elif "min" in m and v < m["min"] or "max" in m and v > m["max"]:
            p.append("{}的参数 {} = {} 超出范围".format(who, k, v))
    want, have = ports(unit, units), unit.get("ports")
    if have is not None and not p:
        p += ["{}的端口 {} 没写接哪个网络".format(who, k) for k in want if k not in have]
        p += ["{}没有端口 {}".format(who, k) for k in have if k not in want]
    return p
