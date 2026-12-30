# -*- coding: utf-8 -*-
"""产品包（ADR-0010，格式 wqeda.product/1.0）：工厂读这一份就能排产、贴片、测试；测坏了能指回设计里的器件。

只写设计知道的；工时、单价、供应商、过程散布归工厂。限值推不出来写 null，并在 gaps 里写一句。纯计算。"""

from __future__ import annotations

import hashlib
import json
import os

from ..schema import structure
from .common import placed

FORMAT = "wqeda.product/1.0"
KIND = {"电阻": "r", "电容": "c", "二极管": "d"}
# 功能测试每一条的代号：名字改了代号不改，新加的在后面加
CODE = {
    "限流上电": "power_on",
    "板子自己的用电": "idle",
    "防反接后的电压": "vin",
    "反接不通电": "reverse",
    "母线电压读数": "vbus",
    "降压输出": "vbuck",
    "稳压输出": "vldo",
    "带载输出": "load",
    "指示灯": "led",
    "烧测试固件": "program",
    "晶振频率": "xtal",
    "CAN 收发": "link",
    "总线空闲电压": "idle_v",
    "RS-485 收发": "link",
    "SSI 读数": "link",
    "编码器计数": "count",
    "零位脉冲": "index",
    "该认“有”": "on",
    "该认“无”": "off",
    "串路": "cross",
    "导通压降": "vdrop",
    "上电不误动": "safe",
    "全开": "full",
    "零点": "zero",
    "电流读数": "gain",
    "栅极波形": "gate",
    "死区": "deadtime",
    "三相出力": "run",
}


def _version():
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _owner(doc):
    """位号 → 功能块单元"""
    from .. import blocks

    out = {}
    for uid, ps in blocks.generate_by_unit(doc):
        for p in ps:
            out[p["ref"]] = uid.split("+")[0]
    return out


def items(x, later, extra=()):
    rows = {}
    for p in x["parts"]:
        if not placed(p) or not p["item"]:
            continue
        key = (p["item"], "back" if p["ref"] in later else "smt")
        rows.setdefault(key, {}).setdefault((p["value"], p["fp"].split(":")[1]), []).append(p["ref"])
    out = [
        {
            "code": code,
            "qty": sum(map(len, lines.values())),
            "stage": stage,
            "lines": [{"value": v, "package": f, "refs": sorted(r)} for (v, f), r in sorted(lines.items())],
        }
        for (code, stage), lines in sorted(rows.items())
    ]
    for p in extra:  # 器件表里写了 mount_of 的：散热器、保险丝夹，原理图里没有
        line = {"value": p.get("mpn") or "", "package": "", "refs": str(p["mount_of"]).split()}
        out.append({"code": p["item"], "qty": int(p["qty_per_board"]), "stage": "hand", "lines": [line]})
    return out


def ict_tests(m, owner):
    out, r = [], m["ict"]
    for t in r["tests"]:
        refs = t["refs"]
        out.append(
            {
                "code": "ict_{}_{}".format(KIND[t["kind"]], refs[0].lower()),
                "name": "{} {}".format(t["kind"], "、".join(refs)),
                "how": "{} — {}{}".format(t["a"], t["b"], "；" + t["note"] if t["note"] else ""),
                "nominal": t["nominal"],
                "lo": t["lo"],
                "hi": t["hi"],
                "unit": t["unit"],
                "source": "标注值加公差（wqeda/mfg/rules.yaml）",
                "refs": refs,
                "unit_id": owner.get(refs[0]),
            }
        )
    out.append(
        {
            "code": "ict_short",
            "name": "短路",
            "how": "扎得到的 {} 个网络两两之间".format(r["short"]["nets"]),
            "nominal": None,
            "lo": float(r["short"]["ohm"]),
            "hi": None,
            "unit": "Ω",
            "source": "rules.yaml 的 isolation_ohm（示例值）",
            "refs": [],
            "unit_id": None,
        }
    )
    return out


def fct_tests(m, doc):
    from .. import blocks

    refs = {}
    for uid, ps in blocks.generate_by_unit(doc):
        for one in uid.split("+"):
            refs[one] = [p["ref"] for p in ps if placed(p)]
    out, used = [], {}
    for s in m["fct"]["steps"]:
        code = "fct_{}_{}".format(s["id"].lower(), CODE[s["what"]])
        used[code] = used.get(code, 0) + 1
        if used[code] > 1:  # 同一单元出两路电源：第二路起按量哪里区分
            code += "_" + "".join(ch for ch in s["at"].lower() if ch.isalnum())
        out.append(
            {
                "code": code,
                "name": "{}：{}".format(s["name"], s["what"]),
                "how": "{}；量 {}".format(s["how"], s["at"]),
                **{k: None if s[k] is None else float(s[k]) for k in ("nominal", "lo", "hi")},
                "unit": s["unit"],
                "source": s["source"],
                "refs": refs.get(s["id"], []),
                "unit_id": s["id"],
            }
        )
    return out


def gaps(m, x):
    p, i, f = m["place"], m["ict"], m["fct"]
    out = []
    if len(p["fiducials"]) < 2:
        out.append("板子上没有光学定位点，贴片机对不准")
    if p["unknown_body"]:
        out.append("外形尺寸未知：" + "、".join(p["unknown_body"]))
    if p["missing"]:
        out.append("没有坐标：" + "、".join(p["missing"]))
    noitem = sorted(q["ref"] for q in x["parts"] if placed(q) and not q["item"])
    if noitem:
        out.append("没有物料编号：" + "、".join(noitem))
    if i["need_window"]:
        out.append("在线测试要在底面开窗的过孔所在网络：" + "、".join(i["need_window"]))
    if i["untested"]:
        out.append("在线测试扎不到、没测的器件：" + "、".join(q for b in i["untested"] for q in b["refs"]))
    out += [
        "功能测试第 {} 步限值要人定：{} {}".format(s["n"], s["name"], s["what"])
        for s in f["steps"]
        if s["n"] in f["open"]
    ]
    out += ["没有功能测试办法：" + u["name"] for u in f["no_method"]]
    if f["mains"]:
        out.append("接市电的板子：耐压、绝缘、接地测试要按安规另做")
    return out


def build(m, doc, x, files=(), extra=()):
    """m：mfg.build() 的结果；files：[(名字, 内容字节)]；extra：器件表里的附件 → 产品包（格式不对直接报错）"""
    later, st = set(m["place"]["later"]), x["stackup"]
    rows = m["place"]["rows"]
    fast = sum(r["machine"] == "高速" for r in rows)
    steps = ["print", "spi", "place_fast", "place_multi", "reflow", "aoi", *(["solder"] if later else []), "ict"]
    if any(s["what"] == "烧测试固件" for s in m["fct"]["steps"]):
        steps.append("program")
    out = {
        "format": FORMAT,
        "name": x["name"],
        "rev": x["rev"],
        "title": x["title"],
        "notice": m["notice"],
        "engine": _version(),
        "design_sha256": digest(doc),
        "board": {
            "size_mm": [float(v) for v in x["board_mm"]],
            "layers": x["layers"],
            **{k: st.get(k) for k in ("thickness_mm", "outer_oz", "inner_oz")},
            "fiducials": len(m["place"]["fiducials"]),
        },
        "items": items(x, later, extra),
        "build": {
            "steps": [*steps, "fct", "pack"],
            "place_fast": fast,
            "place_multi": len(rows) - fast,
            "sides": sorted({r["side"] for r in rows}, reverse=True),
            "back_parts": len(later),
        },
        "ict": ict_tests(m, _owner(doc)),
        "fct": fct_tests(m, doc),
        "gaps": gaps(m, x),
        "files": [{"name": n, "sha256": hashlib.sha256(b).hexdigest()} for n, b in files],
    }
    bad = structure.check("product", out)
    codes = [t["code"] for t in out["ict"] + out["fct"]]
    bad += ["测试代号重复：" + c for c in sorted({c for c in codes if codes.count(c) > 1})]
    if bad:
        raise ValueError("产品包格式不对：\n" + "\n".join(bad))
    return out
