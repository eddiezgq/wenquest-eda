# -*- coding: utf-8 -*-
"""物料表 → 企业器件库的底账（E2 第 5 步）：认列、归类、查重、对企业库和公共库，出对应表、待补清单、完整度。

规则全由代码定，不调 AI、不联网。拿不准的写“可能是”，要人在 确认.yaml 里点头才算。
物料表里的价格、供应商等别的列不读、不存。"""

from __future__ import annotations

import csv
import io
import re

from . import key_names, missing

# 列 → 表头里常见的叫法（小写、去空格后比较）；前面的优先
HEADS = {
    "mpn": "型号 厂家型号 规格型号 制造商型号 mpn manufacturerpartnumber mfrpart# mfrpartno mfrpartnumber mfr.part# "
    "partnumber manufacturerpart manufacturer_part".split(),
    "maker": ["厂家", "制造商", "生产厂家", "品牌", "厂商", "manufacturer", "maker", "mfr", "mfg", "brand"],
    "value": ["数值", "值", "参数", "value", "comment", "designation"],
    "package": ["封装", "footprint", "package", "case", "pcbfootprint"],
    "refs": ["位号", "designator", "references", "reference", "refdes", "refs", "ref"],
    "item": ["物料编号", "物料编码", "料号", "物料号", "item", "itemno", "itemnumber", "internalpn", "ipn", "erpcode"],
    "note": ["说明", "描述", "名称", "品名", "备注", "description", "desc", "note"],
}
# 归类：先看说明和型号里的词，再看位号字头。词要够明确；分不出就留给人
WORDS = [
    ("connector", r"接插件|端子|插座|排针|header|connector|terminal"),
    ("fuse_clip", r"保险丝夹|保险丝座|fuse ?clip|fuse ?holder"),
    ("heatsink", r"散热器|heat ?sink"),
    ("common_mode_choke", r"共模|common ?mode"),
    ("tvs", r"瞬态抑制|\btvs\b|钳位稳压|SMBJ|SMAJ|SMCJ"),
    ("varistor", r"压敏|varistor|\bmov\b"),
    ("ntc", r"热敏|\bntc\b|thermistor"),
    ("bridge", r"整流桥|bridge rect"),
    ("ipm", r"智能功率模块|\bipm\b"),
    ("isolator", r"数字隔离|digital isolator"),
    ("power_module", r"隔离电源|dc-?dc 模块|power module"),
    ("gate_driver", r"栅极驱动|gate driver"),
    ("transceiver", r"收发器|rs-?485|\bcan\b|transceiver"),
    ("motor_driver", r"步进驱动|motor driver|stepper driver"),
    ("mcu", r"主控|单片机|\bmcu\b|STM32"),
    ("amplifier", r"放大器|运放|amplifier"),
    ("crystal", r"晶振|crystal"),
    ("relay", r"继电器|relay"),
]
SURE = {"R": "resistor", "C": "capacitor", "Q": "mosfet", "J": "connector", "CN": "connector"}  # 位号字头说了算
PREFIX = {"D": "diode", "F": "fuse", "K": "relay", "Y": "crystal", "RV": "varistor"}
PREFIX.update({"TH": "ntc", "BR": "bridge", "HS": "heatsink"})
# 数值栏里写的其实是型号：1N4007、2N7002、AMS1117-3.3
MODEL = re.compile(r"^(\d[A-Z]\d{3,}|[A-Z]{2,}\d)[A-Z0-9\-.]*$", re.I)
CUSTOM = re.compile(r"自制|定制|绕制|custom", re.I)


def norm(s):
    """型号的统一写法：全角变半角、大写、去掉空格和分隔符"""
    s = "".join(chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else c for c in str(s or ""))
    return re.sub(r"[\s\-_/.,()（）]", "", s).upper()


def read_table(name, data):
    """CSV 或 Excel 的内容 → 行的列表（文字）"""
    if name.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise ValueError("读 Excel 要先装 openpyxl，或者把物料表另存成 CSV") from None
        ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        return [["" if v is None else str(v).strip() for v in r] for r in ws.iter_rows(values_only=True)]
    for enc in ("utf-8-sig", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("认不出物料表的文字编码，请另存成 UTF-8 的 CSV")
    first = text.split("\n", 1)[0]
    sep = max(",;\t", key=first.count)
    return [[v.strip() for v in r] for r in csv.reader(io.StringIO(text), delimiter=sep)]


def columns(rows, given=None):
    """→ (表头在第几行, {列: 第几列})。given = 人指定的 {列: 表头文字}"""
    best = (0, {})
    for i, r in enumerate(rows[:15]):  # 表头前面常有公司名、日期几行
        heads = [re.sub(r"[\s*]", "", c).lower() for c in r]
        got = {}
        for k, names in HEADS.items():
            hit = next((heads.index(n) for n in names if n in heads), None)
            if hit is not None and hit not in got.values():
                got[k] = hit
        if len(got) > len(best[1]):
            best = (i, got)
    i, got = best
    for k, text in (given or {}).items():
        if k not in HEADS:
            raise ValueError("没有 {} 这一列；可以指定的有 {}".format(k, "、".join(HEADS)))
        if text not in rows[i]:
            raise ValueError("表头里没有“{}”；表头是：{}".format(text, "、".join(rows[i])))
        got[k] = rows[i].index(text)
    if "mpn" not in got and "value" not in got:
        heads = "、".join(rows[i] if rows else [])
        raise ValueError("认不出哪一列是型号。表头是：{}。用 --col mpn=表头文字 指定".format(heads))
    return i, got


def category_of(row, known=None):
    if known:
        return known["category"]
    m = re.match(r"[A-Z]+", row.get("refs", "").strip().upper())
    head = m.group(0) if m else ""
    if head in SURE:  # 说明里常提到旁边的器件（“继电器线圈串电阻”），不能只看词
        return SURE[head]
    text = " ".join(row.get(k, "") for k in ("note", "value", "mpn", "package", "item"))
    hit = [c for c, pat in WORDS if re.search(pat, text, re.I)]
    if head == "D":
        return "tvs" if "tvs" in hit else "diode"
    return hit[0] if hit else PREFIX.get(head)


def lookup(mpn, libs):
    """libs = [(库名, {型号: 器件})]，按先后。→ (库名, 器件, 把握)：exact 完全一致；maybe 多半是同一个、尾缀不同"""
    n = norm(mpn)
    if not n:
        return None, None, None
    for name, lib in libs:
        for p in lib.values():
            if norm(p["part"]) == n:
                return name, p, "exact"
    for name, lib in libs:
        near = [p for p in lib.values() if len(norm(p["part"])) >= 6 and n.startswith(norm(p["part"]))]
        if near:
            return name, max(near, key=lambda p: len(p["part"])), "maybe"
    return None, None, None


def build(rows, libs, given=None, confirm=None):
    """→ {rows: [每种物料一条], columns, skipped}。confirm = {物料表里的型号: 库里的型号 | 不是}"""
    head, col = columns(rows, given)
    yes = {norm(k): v for k, v in (confirm or {}).items()}
    out, index = [], {}
    for line, r in enumerate(rows[head + 1 :], head + 2):
        row = {k: (r[i] if i < len(r) else "") for k, i in col.items()}
        if not any(row.values()):
            continue
        mpn = row.get("mpn", "")
        plain = category_of(row) in ("resistor", "capacitor", "connector")
        if not mpn and not plain and MODEL.match(row.get("value", "")):
            mpn = row["value"]
        key = ("型号", norm(mpn)) if mpn else ("数值", *(norm(row.get(k)) for k in ("value", "package", "item")))
        if key in index:
            old = index[key]
            old["lines"].append(line)
            old["refs"] = " ".join(x for x in (old["refs"], row.get("refs", "")) if x)
            continue
        lib, part, sure = lookup(mpn, libs)
        if sure == "maybe":
            say = yes.get(norm(mpn))
            if say is not None:
                part = part if norm(say) == norm(part["part"]) else None
                lib, sure = (lib, "confirmed") if part else (None, None)
        e = {
            "lines": [line],
            "item": row.get("item", ""),
            "mpn": mpn,
            "maker": row.get("maker", ""),
            "value": row.get("value", ""),
            "package": row.get("package", ""),
            "refs": row.get("refs", ""),
            "category": category_of(row, part if sure in ("exact", "confirmed") else None),
            "library": lib,
            "part": part["part"] if part else None,
        }
        if sure in ("exact", "confirmed"):
            lack = [n for _, n in missing(part)]
            loose = [k for k, p in part["params"].items() if not p.get("checked")]
            e["lack"], e["unchecked"] = lack, loose
            e["state"] = "缺关键参数" if lack else "没核对" if loose else "齐"
        elif sure == "maybe":
            e["state"] = "待确认"
        elif CUSTOM.search(" ".join(row.values())):
            e["state"] = "自制件"
        elif mpn:
            e["state"] = "库里没有"
        elif e["category"] in ("resistor", "capacitor"):
            e["state"] = "通用件"
        else:
            e["state"] = "没写型号"
        index[key] = e
        out.append(e)
    return {"rows": out, "columns": {k: rows[head][i] for k, i in col.items()}}


STATES = ("齐", "没核对", "缺关键参数", "待确认", "库里没有", "没写型号", "通用件", "自制件")
NEXT = {
    "没核对": "参数都有，但没人对照过规格书；用到它的判定只到“待核对”",
    "缺关键参数": "补读规格书",
    "待确认": "在 确认.yaml 里写明是不是同一个",
    "库里没有": "从厂家网站下载规格书，用 python3 -m wqeda.library task 读",
    "没写型号": "查不到规格书，先定型号",
    "通用件": "电阻、电容按数值和封装配料，不必逐个建库；下面只列没写耐压的电容，要补写",
    "自制件": "不用规格书，按自己的图纸和计算书",
}


def summary(result):
    """完整度：[{category, name→数}]，按品类"""
    out = {}
    for e in result["rows"]:
        c = e["category"] or "没归类"
        out.setdefault(c, {s: 0 for s in STATES})[e["state"]] += 1
    return dict(sorted(out.items(), key=lambda kv: (kv[0] == "没归类", kv[0])))


def _name(e):
    return "{}{}".format(e["mpn"] or e["value"] or e["item"], "（{}）".format(e["refs"]) if e["refs"] else "")


def to_markdown(result, both=()):
    rows = result["rows"]
    n = {s: sum(e["state"] == s for e in rows) for s in STATES}
    count = "、".join("{} {}".format(s, n[s]) for s in STATES if n[s])
    L = ["# 器件库完整度", "", "物料 {} 种：{}。".format(len(rows), count), ""]
    L += ["认出的列：" + "、".join("{} = {}".format(k, v) for k, v in result["columns"].items()), ""]
    if both:
        L += ["企业库和公共库都有、用企业库的：" + "、".join(both), ""]
    L += ["| 品类 | " + " | ".join(STATES) + " |", "|---" * (len(STATES) + 1) + "|"]
    L += ["| {} | {} |".format(c, " | ".join(str(v[s] or "") for s in STATES)) for c, v in summary(result).items()]
    L += ["", "# 待补清单", ""]
    for s in STATES[1:]:
        hit = [e for e in rows if e["state"] == s]
        if not hit:
            continue
        total = len(hit)
        if s == "通用件":
            hit = [e for e in hit if e["category"] == "capacitor" and not re.search(r"\d\s*k?V", e["value"], re.I)]
        L += ["## {}（{} 种）".format(s, total), "", NEXT[s] + "。", ""]
        for e in hit:
            t = "- " + _name(e)
            if s == "待确认":
                t += "：可能是 {} 里的 {}".format(e["library"], e["part"])
            elif s == "缺关键参数":
                t += "：缺 " + "、".join(e["lack"])
            elif s == "库里没有":
                keys = key_names(e["category"] or "other")
                t += "：要 " + "、".join(keys) if keys else "：先归类" if not e["category"] else ""
            L.append(t)
        L.append("")
    return "\n".join(L)
