# -*- coding: utf-8 -*-
"""功能块库（第 104 轮 P2）：每种功能块 = 端口与参数 + 计算器 + 生成器 + 仿真标准题。

设计描述里，一个功能块（= 原理图一页）下面有若干“单元”（units），每个单元一种类型、一组参数；电路由
circuit.generate 列出的生成器按顺序展开。计算器、生成器都是纯函数：不联网、不调 AI。"""

from __future__ import annotations

import re

from . import common, control, ctrl, drive, io24, mains, power, servo

CALCULATORS = {
    "bus_input": power.calc_bus_input,
    "aux_supply": power.calc_aux_supply,
    "half_bridge": drive.calc_half_bridge,
    "gate_drive": drive.calc_gate_drive,
    "current_sense": drive.calc_current_sense,
    "mcu_core": control.calc_mcu_core,
    "encoder": control.calc_encoder,
    "ssi_rs485": control.calc_ssi_rs485,
    "can": control.calc_can,
    # 第 159 轮：平缝机控制器 CTRL-LS（交流输入、校正、逆变、执行器）
    "ac_input": mains.calc_ac_input,
    "bridge": mains.calc_bridge,
    "pfc_boost": mains.calc_pfc_boost,
    "flyback_aux": mains.calc_flyback_aux,
    "ipm_inverter": servo.calc_ipm_inverter,
    "low_side_sense": servo.calc_low_side_sense,
    "solenoid_drive": servo.calc_solenoid_drive,
    "stepper": servo.calc_stepper,
    "panel_iso": servo.calc_panel_iso,
    "sensor_inputs": ctrl.calc_sensor_inputs,
    "heatsink": mains.calc_heatsink,
    # E3：主控通信板
    "dc_input": io24.calc_dc_input,
    "buck": io24.calc_buck,
    "ldo": io24.calc_ldo,
    "rs485": io24.calc_rs485,
    "dio_in24": io24.calc_dio_in24,
    "dio_out_low": io24.calc_dio_out_low,
    "dc_output": io24.calc_dc_output,  # E10：电源板
}
NAMES = {
    "bus_input": ("母线输入与电压检测", "DC bus input and voltage sensing"),
    "aux_supply": ("辅助电源", "Auxiliary supplies"),
    "half_bridge": ("三相半桥", "Three-phase half bridge"),
    "gate_drive": ("栅极驱动与自举", "Gate drive and bootstrap"),
    "current_sense": ("相电流采样", "Phase current sensing"),
    "mcu_core": ("MCU 最小系统与烧录口", "MCU core and programming port"),
    "encoder": ("编码器接口", "Encoder interface"),
    "ssi_rs485": ("绝对值编码器 SSI（RS-485）", "SSI encoder (RS-485)"),
    "can": ("CAN 总线", "CAN bus"),
    "ac_input": ("交流输入、电磁兼容与浪涌", "AC input, EMI and inrush"),
    "bridge": ("整流桥", "Bridge rectifier"),
    "pfc_boost": ("功率因数校正（连续导通升压）", "PFC boost (CCM)"),
    "flyback_aux": ("反激辅助电源", "Flyback auxiliary supply"),
    "ipm_inverter": ("智能功率模块逆变", "IPM inverter"),
    "low_side_sense": ("下桥电流采样与片内运放", "Low-side current sensing"),
    "solenoid_drive": ("电磁铁驱动", "Solenoid drivers"),
    "stepper": ("针距步进驱动", "Stitch-length stepper driver"),
    "panel_iso": ("面板口隔离", "Isolated panel port"),
    "heatsink": ("散热器", "Heatsink"),
    "sensor_inputs": ("编码器、霍尔与脚踏输入", "Encoder, Hall and pedal inputs"),
    "dc_input": ("24 V 直流输入", "24 V DC input"),
    "buck": ("单级降压", "Buck converter"),
    "ldo": ("线性稳压", "Linear regulator"),
    "rs485": ("双向 RS-485", "Half-duplex RS-485"),
    "dio_in24": ("24 V 数字输入", "24 V digital inputs"),
    "dio_out_low": ("低边数字输出", "Low-side digital outputs"),
    "dc_output": ("电源输出", "Power output"),
}
# 单个单元的生成器；phase_legs 一次用三个单元（半桥、驱动、采样）
GENERATORS = {
    "bus_input": power.gen_bus_input,
    "aux_supply": power.gen_aux_supply,
    "mcu_core": control.gen_mcu_core,
    "encoder": control.gen_encoder,
    "ssi_rs485": control.gen_ssi_rs485,
    "can": control.gen_can,
    # 第 159 轮 159d1：平缝机控制器 CTRL-LS
    "ac_input": ctrl.gen_ac_input,
    "bridge": ctrl.gen_bridge,
    "pfc_boost": ctrl.gen_pfc_boost,
    "flyback_aux": ctrl.gen_flyback_aux,
    "ipm_inverter": ctrl.gen_ipm_inverter,
    "low_side_sense": ctrl.gen_low_side_sense,
    "solenoid_drive": ctrl.gen_solenoid_drive,
    "stepper": ctrl.gen_stepper,
    "panel_iso": ctrl.gen_panel_iso,
    "sensor_inputs": ctrl.gen_sensor_inputs,
    # E3：主控通信板
    "dc_input": io24.gen_dc_input,
    "buck": io24.gen_buck,
    "ldo": io24.gen_ldo,
    "rs485": io24.gen_rs485,
    "dio_in24": io24.gen_dio_in24,
    "dio_out_low": io24.gen_dio_out_low,
    "dc_output": io24.gen_dc_output,
}
MULTI = {"phase_legs": (drive.gen_phase_legs, ("half_bridge", "gate_drive", "current_sense"))}
SIM = {"current_sense": "sense", "gate_drive": "gate", "bus_input": "bus", "encoder": "encoder"}


class BlockError(ValueError):
    pass


def units(doc):
    """[(块 key, 单元)]：单元带上所属块的 key，生成器和计算器都按块 key 标器件所在的原理图页"""
    out = []
    for b in doc["blocks"]:
        for u in b.get("units") or []:
            if u.get("type") not in CALCULATORS:
                raise BlockError("功能块 {} 里有不认识的单元类型 {}".format(b["key"], u.get("type")))
            out.append(
                {
                    "key": b["key"],
                    "type": u["type"],
                    "id": u.get("id", u["type"]),
                    "ports": u.get("ports") or {},
                    "ref_offset": u.get("ref_offset", 0),
                    "suffix": u.get("suffix", ""),
                    "params": u.get("params") or {},
                }
            )
    return out


def by_type(doc):
    """{种类: 单元}；同一种放了几个的设计用 groups()"""
    many = [t for t, us in groups(doc).items() if len(us) > 1]
    if many:
        raise BlockError("单元类型 {} 不止一个，不能按种类取".format("、".join(many)))
    return {t: us[0] for t, us in groups(doc).items()}


def groups(doc):
    """{种类: [单元…]}，同一种按文件里的先后"""
    out = {}
    for u in units(doc):
        out.setdefault(u["type"], []).append(u)
    return out


def wire(unit, parts):
    """生成器写的是说明文件里的名字；这里换成这块板的（ADR-0009）：端口 → 单元写的网络，内部网络加后缀，位号加偏移"""
    ports, off, tail = unit["ports"], unit["ref_offset"], unit["suffix"]

    def net(n):
        return ports.get(n, n + tail)

    def ref(r):
        m = re.fullmatch(r"([A-Za-z]+)(\d+)", r)
        return "{}{}".format(m.group(1), int(m.group(2)) + off)

    return [{**q, "ref": ref(q["ref"]), "pins": {k: net(n) for k, n in q["pins"].items()}} for q in parts]


def generate(doc, d=None):
    """按 circuit.generate 的顺序展开电路，返回器件清单。同一种有几个，写一次种类名就都展开"""
    return [q for _, ps in generate_by_unit(doc, d) for q in ps]


def generate_by_unit(doc, d=None):
    """[(单元编号, 器件清单)]；一个生成器管几个单元的，编号写在一起"""
    spec = doc["spec"]
    bt = groups(doc)
    out = []
    for g in doc["circuit"].get("generate") or []:
        if g in GENERATORS:
            if g not in bt:
                raise BlockError("要展开 {}，但功能块里没有这种单元".format(g))
            out += [(u["id"], wire(u, GENERATORS[g](u, spec, d or {}))) for u in bt[g]]
        elif g in MULTI:
            fn, need = MULTI[g]
            miss = [t for t in need if t not in bt]
            if miss:
                raise BlockError("要展开 {}，缺单元 {}".format(g, "、".join(miss)))
            many = [t for t in need if len(bt[t]) > 1]
            if many:
                raise BlockError("{} 暂时只能放一组，现在 {} 有不止一个".format(g, "、".join(many)))
            us = {t: bt[t][0] for t in need}
            out.append(("+".join(u["id"] for u in us.values()), _wire_group(us, fn(us, spec, d or {}))))
        else:
            raise BlockError("不认识的生成器 {}".format(g))
    return out


def _wire_group(us, parts):
    """几个单元合用一个生成器：端口合在一起换名，说法不一致就报错"""
    ports = {}
    for u in us.values():
        for k, n in u["ports"].items():
            if ports.setdefault(k, n) != n:
                raise BlockError("端口 {} 在同一组单元里接了两个网络：{}、{}".format(k, ports[k], n))
    one = next(iter(us.values()))
    return wire({**one, "ports": ports}, parts)


def inner_clashes(doc):
    """两个单元的内部网络（没写成端口的）撞了名：会悄悄短在一起。→ [说明]"""
    ports = {u["id"]: set(u["ports"].values()) for u in units(doc)}
    owner, out = {}, []
    for uid, ps in generate_by_unit(doc):
        mine = set().union(*(ports[i] for i in uid.split("+")))
        for n in {n for q in ps for n in q["pins"].values()} - mine:
            owner.setdefault(n, []).append(uid)
    for uid, _ in generate_by_unit(doc):  # 一个单元的内部网络，也不能和别的单元的端口同名
        for other, names in ports.items():
            if other not in uid.split("+"):
                out += [(n, uid, other) for n, who in owner.items() if uid in who and n in names]
    out += [(n, *who[:2]) for n, who in owner.items() if len(who) > 1]
    return ["网络 {} 在单元 {} 和 {} 里是两回事，会短在一起：给其中一个写 suffix".format(*x) for x in sorted(set(out))]


def exported_params(doc):
    """大写名字的单元参数（RS_MOHM、GAIN……）原样交给生成程序用（第 102 轮起的名字）"""
    out = {}
    for u in units(doc):
        out.update({k: v for k, v in u["params"].items() if k.isupper()})
    return out


def calculate(doc, devices, parts):
    """每个单元跑计算器 → [{块、单元类型、名称、items、checks}]"""
    d = {"derating": doc["spec"]["derating"], "devices": devices}
    out = []
    many = {t for t, us in groups(doc).items() if len(us) > 1}
    for u in units(doc):
        tag = "（{}）".format(u["id"]) if u["type"] in many else ""
        items, checks = CALCULATORS[u["type"]](u, doc["spec"], d, parts)
        out.append(
            {
                "block": u["key"],
                "type": u["type"],
                "id": u["id"],
                "name": NAMES[u["type"]][0] + tag,
                "name_en": NAMES[u["type"]][1] + (" ({})".format(u["id"]) if tag else ""),
                "items": items,
                "checks": checks,
            }
        )
    return out


__all__ = ["common", "generate", "calculate", "units", "exported_params", "SIM", "BlockError"]
