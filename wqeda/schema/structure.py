# -*- coding: utf-8 -*-
"""按 JSON Schema 文件核对结构（ADR-0006）：本目录的 *.schema.json 是格式的唯一依据，这里只实现它们
用到的那几个关键字，出中文问题清单。

不用第三方库——线上镜像、KiCad 插件、安装包都不用多装东西；tests/test_structure.py 拿 jsonschema 库逐条
对照，两边结论必须一样。schema 里出现没实现的关键字，直接报错，不会悄悄放过。"""

from __future__ import annotations

import functools
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = {
    "object": "映射",
    "array": "列表",
    "string": "文字",
    "number": "数",
    "integer": "整数",
    "boolean": "true / false",
    "null": "null",
}
NOTES = {"$schema", "$id", "title", "description", "default"}
KEYWORDS = set(
    "type const enum pattern minLength minimum exclusiveMinimum maximum required properties additionalProperties "
    "minProperties items prefixItems minItems maxItems anyOf oneOf dependentRequired".split()
)


@functools.lru_cache(maxsize=None)
def schema(name):
    with open(os.path.join(HERE, name + ".schema.json"), encoding="utf-8") as f:
        return json.load(f)


def is_type(v, t):
    if t == "null":
        return v is None
    if t == "boolean":
        return isinstance(v, bool)
    if t == "integer":
        return not isinstance(v, bool) and (isinstance(v, int) or (isinstance(v, float) and v.is_integer()))
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, {"string": str, "array": list, "object": dict}[t])


def check(name, doc):
    """返回问题清单 ["circuit.parts[3].fp：……", ...]；空 = 合格"""
    return ["{}：{}".format(p or "整份文件", m) for p, m in _check(doc, schema(name), "")]


def _show(v):
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= 40 else s[:37] + "…"


def _check(v, s, path):
    if s is True or s == {}:
        return []
    if s is False:
        return [(path, "不该有这一项")]
    unknown = set(s) - KEYWORDS - NOTES
    if unknown:
        raise ValueError("格式文件用了没实现的关键字：{}".format("、".join(sorted(unknown))))
    out = []
    if "type" in s:
        ts = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(is_type(v, t) for t in ts):
            return [(path, "应是{}，现在是 {}".format(" 或 ".join(TYPES[t] for t in ts), _show(v)))]
    if "const" in s and v != s["const"]:
        out.append((path, "应为 {}，现在是 {}".format(_show(s["const"]), _show(v))))
    if "enum" in s and v not in s["enum"]:
        out.append((path, "应是 {} 之一，现在是 {}".format("、".join(_show(e) for e in s["enum"]), _show(v))))
    if isinstance(v, str):
        if len(v) < s.get("minLength", 0):
            out.append((path, "不能是空的"))
        if "pattern" in s and not re.search(s["pattern"], v):
            out.append((path, "写法不对：{}（要符合 {}）".format(_show(v), s["pattern"])))
    if is_type(v, "number"):
        if "minimum" in s and v < s["minimum"]:
            out.append((path, "不能小于 {:g}".format(s["minimum"])))
        if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]:
            out.append((path, "应大于 {:g}".format(s["exclusiveMinimum"])))
        if "maximum" in s and v > s["maximum"]:
            out.append((path, "不能大于 {:g}".format(s["maximum"])))
    if isinstance(v, dict):
        out += _object(v, s, path)
    if isinstance(v, list):
        out += _array(v, s, path)
    for key in ("anyOf", "oneOf"):
        if key in s:
            tries = [_check(v, q, path) for q in s[key]]
            good = sum(1 for t in tries if not t)
            if good == 0:
                best = min(tries, key=len)
                every = [(path, "哪种写法都对不上：" + "；或 ".join(t[0][1] for t in tries))]
                out += best if len(best) == 1 else every
            elif key == "oneOf" and good > 1:
                out.append((path, "同时符合两种写法，分不清是哪一种"))
    return out


def _object(v, s, path):
    out = []
    sub = lambda k: "{}.{}".format(path, k) if path else str(k)  # noqa: E731
    out += [(sub(k), "缺这一项") for k in s.get("required", []) if k not in v]
    if len(v) < s.get("minProperties", 0):
        out.append((path, "不能是空的"))
    for k, need in (s.get("dependentRequired") or {}).items():
        if k in v:
            out += [(sub(n), "写了 {} 就要写这一项".format(k)) for n in need if n not in v]
    props, extra = s.get("properties") or {}, s.get("additionalProperties", True)
    for k, x in v.items():
        if not isinstance(k, str):
            out.append((sub(k), "名字应是文字（加引号）"))
        elif k in props:
            out += _check(x, props[k], sub(k))
        elif extra is False:
            out.append((sub(k), "不认识的字段"))
        else:
            out += _check(x, extra, sub(k))
    return out


def _array(v, s, path):
    out = []
    if len(v) < s.get("minItems", 0):
        out.append((path, "至少要 {} 项，现在 {} 项".format(s["minItems"], len(v))))
    if len(v) > s.get("maxItems", len(v)):
        out.append((path, "最多 {} 项，现在 {} 项".format(s["maxItems"], len(v))))
    pre = s.get("prefixItems") or []
    for i, x in enumerate(v):
        here = "{}[{}]".format(path, i)
        if i < len(pre):
            out += _check(x, pre[i], here)
        elif "items" in s:
            out += _check(x, s["items"], here)
    return out
