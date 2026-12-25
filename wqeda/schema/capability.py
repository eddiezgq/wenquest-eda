# -*- coding: utf-8 -*-
"""工厂工艺能力表（第 102 轮 P1）：每家工厂一份，由工厂自己填，存成 YAML。检查的门槛全部从这里取，代码里不写数值。
没填的项是“未知”：用到它的检查判 unknown，不判通过。"""

from __future__ import annotations

from . import structure
from .design import DesignError, format_problem, read_yaml

FORMAT = "wqeda.capability/1.0"
# 认识的项：键 → (中文名, 单位)。新项先加在格式文件和这里，检查才能用
ITEMS = {
    "track_min_mm": ("最小线宽", "mm"),
    "space_min_mm": ("最小线距", "mm"),
    "drill_min_mm": ("最小孔径", "mm"),
    "annular_min_mm": ("最小孔环", "mm"),
    "mask_bridge_min_mm": ("最小阻焊桥", "mm"),
    "copper_edge_min_mm": ("铜到板边最小距离", "mm"),
    "component_edge_min_mm": ("元件到板边最小距离", "mm"),
    "board_max_mm": ("能贴的最大板子 [长, 宽]", "mm"),
    "board_min_mm": ("能贴的最小板子 [长, 宽]", "mm"),
    "pitch_min_mm": ("能贴的最小引脚间距", "mm"),  # 第 112 轮
    "fine_pitch_mm": ("细间距门槛（小于它要特别注意钢网和检测）", "mm"),
    "pad_min_mm": ("最小焊盘（短边）", "mm"),
    "layers_max": ("最多层数", "层"),  # E1
    "copper_oz_max": ("最大铜厚", "oz"),
    "thickness_mm": ("能做的板厚 [最薄, 最厚]", "mm"),
}


def validate(doc):
    if not isinstance(doc, dict):
        return ["工艺能力表应是一个映射（mapping）"]
    if doc.get("format") != FORMAT:
        return [format_problem(doc, FORMAT)]
    return structure.check("capability", doc)


def load(path):
    doc = read_yaml(path)
    probs = validate(doc)
    if probs:
        raise DesignError(probs)
    return doc


def value(cap, key):
    """取一项能力值；没填返回 None（= 未知）。单项可以另写出处：{value, source, date}"""
    if key not in ITEMS:
        raise KeyError(key)
    v = (cap.get("pcb") or {}).get(key)
    return v["value"] if isinstance(v, dict) else v


def source(cap, key):
    """这一项的出处：单项写了用单项的，没写用整张表的"""
    v = (cap.get("pcb") or {}).get(key)
    return v["source"] if isinstance(v, dict) else cap.get("source", "")
