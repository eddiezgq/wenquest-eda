# -*- coding: utf-8 -*-
"""旧格式（/1）→ 1.0（ADR-0006）。直接改文字，注释和排版都留着；改完自己核对：
结构合格、设计描述展开结果逐字相同，才写回去。

    python3 -m wqeda.schema.migrate design.yaml variant.yaml …          # 设计描述、变体、工艺能力表
    python3 -m wqeda.schema.migrate parts/X.yaml --category mosfet      # 器件要说明品类
    python3 -m wqeda.schema.migrate factory.yaml --source "工厂 2027-01 填报"
        # 能力表要说明出处；示例表自动写“示例值”
"""

from __future__ import annotations

import argparse
import re
import sys

import yaml

from .. import parts
from ..blocks import docs
from . import capability, design

UNIT = re.compile(r"^(\s*)- type:\s*([a-z][a-z0-9_]*)\s*$")


def _flow(d, indent, width=118):
    """{a: b, …}，太长就折行"""
    q = lambda s: s if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s) else "'{}'".format(s)  # noqa: E731
    lines, cur = [], "{"
    items = ["{}: {}".format(q(k), q(v)) for k, v in d.items()]
    for i, it in enumerate(items):
        it += ", " if i < len(items) - 1 else "}"
        if len(indent) + len(cur) + len(it) > width:
            lines.append(cur.rstrip())
            cur = " "
        cur += it
    lines.append(cur if items else "{}")
    return ("\n" + indent).join(lines)


def _design(text, doc):
    units = [u for b in doc["blocks"] for u in b.get("units") or []]
    ids, left, out = {}, list(units), []
    for line in text.split("\n"):
        out.append(line)
        m = UNIT.match(line)
        if not m:
            continue
        u = left.pop(0)
        if u["type"] != m.group(2):
            raise ValueError("文件里单元的次序和内容对不上：{}".format(line))
        ids[u["type"]] = ids.get(u["type"], 0) + 1
        ind = m.group(1) + "  "
        uid = u["type"] if ids[u["type"]] == 1 else "{}_{}".format(u["type"], ids[u["type"]])
        out.append("{}id: {}".format(ind, uid))
        out.append("{}ports: {}".format(ind, _flow({k: k for k in docs.ports(u, units)}, ind + "  ")))
    if left:
        raise ValueError("有 {} 个单元没有写成“- type: 种类”单独一行，请先改成这样".format(len(left)))
    return "\n".join(out)


def migrate(text, category=None, source=None):
    """旧文字 → 新文字；对不上就报错"""
    doc = yaml.safe_load(text)
    fmt = doc.get("format") if isinstance(doc, dict) else None
    if fmt not in design.OLD:
        raise ValueError("不是旧格式：{}".format(fmt))
    kind = fmt.split(".")[1].split("/")[0]
    new = re.sub(r"(wqeda\.(?:design|variant|part|capability)/1)(?![.\d])", r"\1.0", text)
    head = re.compile(r"^(format:.*)$", re.M)
    if kind == "design":
        new = _design(new, doc)
    elif kind == "part":
        if not category:
            raise ValueError("器件要用 --category 说明品类")
        new = re.sub(r"^(maker:.*)$", lambda m: m.group(1) + "\ncategory: " + category, new, count=1, flags=re.M)
    elif kind == "capability" and "source" not in doc:
        source = source or ("示例值" if doc.get("example_values") else None)
        if not source:
            raise ValueError("能力表要用 --source 说明出处")
        new = head.sub(lambda m: m.group(1) + "\nsource: " + source, new, count=1)
    after = yaml.safe_load(new)
    bad = {"design": design.validate_design, "part": parts.validate, "capability": capability.validate,
           "variant": lambda d: design.structure.check("variant", d)}[kind](after)
    if bad:
        raise design.DesignError(bad)
    if kind == "design" and design.expand(doc) != design.expand(after):
        raise ValueError("转换前后展开结果不一样，没有写回")
    return new


def main(argv=None):
    ap = argparse.ArgumentParser(description="旧格式 → 1.0")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--category")
    ap.add_argument("--source")
    a = ap.parse_args(argv)
    bad = 0
    for path in a.files:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        try:
            new = migrate(text, a.category, a.source)
        except ValueError as e:
            print("{}：没有转换。{}".format(path, e))
            bad = 1
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print("{}：已转成 1.0".format(path))
    return bad


if __name__ == "__main__":
    sys.exit(main())
