# -*- coding: utf-8 -*-
"""主控通信板 MC-COMM 的设计数据（E3）：读 `designs/mc-comm/design.yaml`、由功能块展开，放成原理图生成程序（sch.py）要的名字。
和 ctrl_ls.py 同一个做法；改设计请改 YAML。示例设计，未经硬件验证，不能直接投产。"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_DESIGNS = os.path.dirname(_HERE)
sys.path.insert(0, os.path.dirname(_DESIGNS))

from wqeda.i18n import CJK, shown  # noqa: E402
from wqeda.schema import design as _wq  # noqa: E402

# WQ_MC_DESIGN：换一份设计描述试（改规格看整块板怎么变），产物放在那份文件旁边，不碰仓库里的板子
DESIGN_PATH = os.environ.get("WQ_MC_DESIGN") or os.path.join(_DESIGNS, "mc-comm", "design.yaml")
DOC = _wq.load_design(DESIGN_PATH)
X = _wq.expand(DOC)
REV = X["rev"]


def _title(title):
    """英文界面放例子：标题里照抄的是中文需求，例子自带英文的那句就换上。人自己写的需求不动"""
    if os.environ.get("WQ_LANG") != "en" or not CJK.search(shown(title)):
        return title
    import glob

    import yaml
    head, _, asked = title.partition("：")
    root = os.path.join(os.path.dirname(_DESIGNS), "examples")
    for path in [*(os.path.join(root, "ai-design", n + ".yaml") for n in ("cases", "power")),
                 *sorted(glob.glob(os.path.join(root, "demo", "*.yaml")))]:
        with open(path, encoding="utf-8") as f:
            book = yaml.safe_load(f)
        for c in book.get("cases") or [book]:
            if asked and c.get("requirement_en") and " ".join(str(c.get("requirement")).split()).startswith(asked):
                words = " ".join(c["requirement_en"].split())
                return head + "：" + (words if len(words) <= 90 else words[:90].rsplit(" ", 1)[0] + " …")
    return title


X["title"] = _title(X["title"]) if X["title"] else X["title"]
TITLE = X["title"] or "主控通信板 MC-COMM Main control and communication board（示例设计，未经硬件验证）"
SCH_TITLE_BLOCK = {"prefix": X["name"], "date": "2026-12-25", "rev": "示例 A",
                   "company": "问渠电子（示例设计，未经硬件验证，不能直接投产）"}
ROOT_TEXT = X["title"] or ("主控通信板 MC-COMM：24 V 直流输入 → 5 V → 3.3 V；STM32G431 主控；CAN 1 路、RS-485 2 路、"
             "24 V 数字输入 8 路、低边数字输出 8 路。示例设计，未经硬件验证。")
SCH_AUTO_PAPER = True
SHEETS = X["sheets"]
PARTS = [{"ref": q["ref"], "lib": q["lib"], "value": q["value"], "fp": q["fp"], "sheet": q["block"], "pins": q["pins"],
          "item": q["item"], "note": q["note"]} for q in X["parts"]]
NC_NETS = X["nc_nets"]
POWER_NETS = X["power_nets"]
SHEET_NOTES = {b["key"]: "；".join(b.get("notes") or []) for b in DOC["blocks"]}


def nets():
    out = {}
    for p in PARTS:
        for pin, n in p["pins"].items():
            out.setdefault(n, []).append((p["ref"], pin))
    return out


def bom_by_item():
    out = {}
    for p in PARTS:
        if p["item"]:
            out[p["item"]] = out.get(p["item"], 0) + 1
    return out
