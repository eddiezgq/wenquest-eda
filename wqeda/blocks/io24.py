# -*- coding: utf-8 -*-
"""功能块（E3，主控通信板）：24 V 直流输入（dc_input）、单级降压（buck）、线性稳压（ldo）、双向 RS-485（rs485）、
24 V 数字输入（dio_in24）、低边数字输出（dio_out_low）。示例设计，数值为示例值。

器件数据一律从 parts/ 读；没录的判未知。生成器里的网络名、位号是说明文件里的名字，展开时按单元换（ADR-0009）。"""

from __future__ import annotations

import math

from . import common as c
from .mains import le, stat, src
from .power import buck as buck_values

FP_R = "Resistor_SMD:R_0603_1608Metric"
FP_C = "Capacitor_SMD:C_0603_1608Metric"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_SOT223 = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"
FP_LED = "LED_SMD:LED_0603_1608Metric"
FP_SOIC8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
FP_TERM = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-{0}-3.5-H_1x{0:02d}_P3.50mm_Horizontal"


def _r(ref, val, a, b, k, note=""):
    return c.two(ref, "Device:R", val, a, b, k, FP_R, "RES-0603", note)


def _c(ref, val, a, b, k, note=""):
    return c.two(ref, "Device:C", val, a, b, k, FP_C, "CAP-0603", note)


def _term(ref, n, value, k, pins, note):
    lib = "Connector:Screw_Terminal_01x{:02d}".format(n)
    return c.part(ref, lib, value, FP_TERM.format(n), k, pins, "CONN-PT35-{}".format(n), note)


def _nfet(ref, model, g, s, d_, k, item, note=""):
    return c.part(ref, "Transistor_FET:2N7002", model, FP_SOT23, k, {"1": g, "2": s, "3": d_}, item, note)


# ------------------------------------------------------------------------------------------------- 24 V 直流输入


def gen_dc_input(block, spec, d):
    p, k = block["params"], block["key"]
    return [
        _term("J90", 2, "{:g}V IN".format(spec["vin_v"]), k, {"1": "VIN_RAW", "2": "GND"}, "电源输入"),
        c.two(
            "F90",
            "Device:Fuse",
            p["fuse"],
            "VIN_RAW",
            "VIN_F",
            k,
            "Fuse:Fuse_1206_3216Metric",
            "FUSE-1206",
            "输入保险丝",
        ),
        c.part(
            "D90",
            "Device:D_Schottky",
            p["d_reverse"],
            "Diode_SMD:D_SMB",
            k,
            {"1": "VIN", "2": "VIN_F"},
            "DIO-SMB",
            "防反接：接反时不导通",
        ),
        c.part(
            "D91", "Device:D_Zener", p["tvs"], "Diode_SMD:D_SMB", k, {"1": "VIN", "2": "GND"}, "TVS-SMB", "浪涌钳位"
        ),
        c.part(
            "C90",
            "Device:C_Polarized",
            p["c_bulk"],
            "Capacitor_SMD:CP_Elec_8x10",
            k,
            {"1": "VIN", "2": "GND"},
            "CAP-ELEC-8X10",
            "输入电解电容",
        ),
        c.two("C91", "Device:C", p["c_hf"], "VIN", "GND", k, FP_C1206, "CAP-1206", "高频旁路"),
    ]


def hold_time(spec, p):
    """断电后还能撑多久（恒流负载）：t = C·(V − V_min)/I"""
    return c.parse(p["c_bulk"]) * (spec["vin_v"] - p["v_hold_min"]) / spec["i_in_a"]


def calc_dc_input(block, spec, d, parts):
    p, dev, m = block["params"], d["devices"], d["derating"]
    vmax, i = spec["vin_max_v"], spec["i_in_a"]
    t = hold_time(spec, p)
    items = [
        c.item("i_in", "输入电流（示例值）", i, "A", note="规格 i_in_a"),
        c.item(
            "p_d",
            "防反接二极管损耗",
            i * p["vf_reverse"],
            "W",
            "I · V_F",
            note="V_F {:g} V 是设计取值".format(p["vf_reverse"]),
        ),
        c.item("t_hold", "断电后保持时间", t, "s", "C·(V − V_min)/I", note="放到 {:g} V".format(p["v_hold_min"])),
    ]
    tv = p["tvs"]
    checks = [
        c.judge(
            "fuse",
            "保险丝额定电流",
            m["fuse"] * i,
            c.rating(p["fuse"], "A"),
            "A",
            "I_额定 ≥ {:g} × I_输入".format(m["fuse"]),
        ),
        c.judge(
            "d_v",
            "防反接二极管反向耐压",
            m["diode"] * vmax,
            c.rating(p["d_reverse"]),
            "V",
            "耐压 ≥ {:g} × V_最高".format(m["diode"]),
        ),
        c.judge(
            "d_i",
            "防反接二极管电流",
            m["diode"] * i,
            c.rating(p["d_reverse"], "A"),
            "A",
            "I_额定 ≥ {:g} × I_输入".format(m["diode"]),
        ),
        c.judge(
            "c_v",
            "输入电容耐压",
            m["capacitor"] * vmax,
            c.rating(p["c_bulk"]),
            "V",
            "耐压 ≥ {:g} × V_最高".format(m["capacitor"]),
        ),
        dev.judge(tv, "vr", "浪涌管截止电压（平时不能导通）", vmax, "V", "V_R ≥ V_最高"),
        le(
            dev,
            "vc",
            "浪涌管钳位电压低于后级耐压",
            dev.value(tv, "vc"),
            p["v_after_max"],
            "V",
            "V_C ≤ 后级最高输入",
            [(tv, "vc")],
        ),
        c.judge("t_hold", "断电保持时间", p["t_hold_min_s"], t, "s", "≥ 要求（示例值）"),
    ]
    return items, checks


# ------------------------------------------------------------------------------------------------- 单级降压、线性稳压


def _as_bus(spec):
    return {**spec, "bus_voltage_v": spec["vin_v"]}


def gen_buck(block, spec, d):
    p, k = block["params"], block["key"]
    b = buck_values(p, _as_bus(spec))
    chip = {"1": "SW_CB", "2": "GND", "3": "FB", "4": "EN", "5": "VIN", "6": "SW"}
    return [
        c.part(
            "U90",
            "Regulator_Switching:" + p["chip"],
            p["chip"],
            "Package_TO_SOT_SMD:SOT-23-6",
            k,
            chip,
            "IC-BUCK",
            "{:g} V → {:g} V 降压（示例选型）".format(spec["vin_v"], p["v_out"]),
        ),
        c.two("C92", "Device:C", p["c_in"], "VIN", "GND", k, FP_C1206, "CAP-1206"),
        _r("R90", "100k", "VIN", "EN", k, "使能上拉"),
        _c("C93", "100n", "SW_CB", "SW", k, "自举电容"),
        c.part(
            "D92",
            "Device:D_Schottky",
            p["d_freewheel"],
            "Diode_SMD:D_SMA",
            k,
            {"1": "SW", "2": "GND"},
            "DIO-SMA",
            "续流二极管",
        ),
        c.part(
            "L90", "Device:L", c.fmt(b["l"]), "Inductor_SMD:L_Bourns_SRN6045TA", k, {"1": "SW", "2": "VOUT"}, "IND-PWR"
        ),
        _r("R91", c.fmt(b["rt"]), "VOUT", "FB", k, "反馈上电阻"),
        _r("R92", p["r_fb_bottom"], "FB", "GND", k, "反馈下电阻"),
        c.two("C94", "Device:C", p["c_out"], "VOUT", "GND", k, FP_C1206, "CAP-1206"),
    ]


def calc_buck(block, spec, d, parts):
    p, dev, m = block["params"], d["devices"], d["derating"]
    vin, vmax, vo = spec["vin_v"], spec["vin_max_v"], p["v_out"]
    b = buck_values(p, _as_bus(spec))
    rb = c.parse(p["r_fb_bottom"])
    real = p["v_ref"] * (1 + b["rt"] / rb)
    f = p["f_sw_mhz"] * 1e6
    ripple = (vin - vo) * vo / (vin * f * b["l"])
    t_on = vo / (vmax * f)
    items = [
        c.item("l_need", "电感（计算）", b["l_need"], "H", "L = (V_in − V_o)·V_o / (V_in·f·ΔI)"),
        c.item("l", "电感（E6 最接近）", b["l"], "H", "取 E6"),
        c.item("ripple", "实际电感电流纹波", ripple, "A", "ΔI = (V_in − V_o)·V_o / (V_in·f·L)"),
        c.item("vo_real", "实际输出电压", real, "V", "V_ref·(1 + R_上/R_下)"),
        c.item("t_on", "最短导通时间（最高输入时）", t_on, "s", "V_o / (V_最高·f)"),
    ]
    checks = [
        c.judge(
            "vo",
            "输出电压偏差",
            0.03,
            abs(real - vo) / vo,
            "",
            "偏差 ≤ 3 %",
            status=c.PASS if abs(real - vo) <= 0.03 * vo else c.FAIL,
        ),
        c.judge(
            "c_in_v",
            "输入电容耐压",
            m["capacitor"] * vmax,
            c.rating(p["c_in"]),
            "V",
            "耐压 ≥ {:g} × V_最高".format(m["capacitor"]),
        ),
        c.judge(
            "d_v",
            "续流二极管反向耐压",
            m["diode"] * vmax,
            c.rating(p["d_freewheel"]),
            "V",
            "耐压 ≥ {:g} × V_最高".format(m["diode"]),
        ),
        dev.judge(p["chip"], "vin_max", "降压芯片最高输入电压", vmax, "V", "V_in,max ≥ V_最高"),
        dev.judge(p["chip"], "i_out_max", "降压芯片带得动要的电流", p["i_out_a"], "A", "I_o,max ≥ 要的输出电流"),
        le(
            dev,
            "t_on_min",
            "芯片来得及导通",
            dev.value(p["chip"], "t_on_min"),
            t_on,
            "s",
            "芯片最短导通时间 ≤ 需要的导通时间",
            [(p["chip"], "t_on_min")],
        ),
    ]
    return items, checks


def gen_ldo(block, spec, d):
    p, k = block["params"], block["key"]
    return [
        c.part(
            "U91",
            "Regulator_Linear:" + p["chip"],
            p["chip"],
            FP_SOT223,
            k,
            {"1": "GND", "2": "VOUT", "3": "VIN"},
            "IC-LDO",
            "{:g} V → {:g} V 线性稳压".format(p["v_in"], p["v_out"]),
        ),
        c.two("C95", "Device:C", p["c_in"], "VIN", "GND", k, FP_C1206, "CAP-1206"),
        c.two("C96", "Device:C", p["c_out"], "VOUT", "GND", k, FP_C1206, "CAP-1206"),
    ]


def ldo_sag(p):
    """负载突加、稳压器还没反应过来时，输出电容掉多少：ΔV = I·t/C"""
    return p["i_step_a"] * p["t_react_s"] / c.parse(p["c_out"])


def calc_ldo(block, spec, d, parts):
    p, dev = block["params"], d["devices"]
    chip, loss = p["chip"], (p["v_in"] - p["v_out"]) * p["i_out_a"]
    rth, tj = dev.value(chip, "rth_ja"), dev.value(chip, "tj_max")
    hot = None if rth is None else spec["ambient_c"] + loss * rth
    sag = ldo_sag(p)
    items = [
        c.item("p_loss", "稳压器损耗", loss, "W", "(V_in − V_o)·I"),
        c.item(
            "sag",
            "负载突加时的跌落",
            sag,
            "V",
            "I·t/C",
            note="反应时间 {:g} µs 是设计取值".format(p["t_react_s"] * 1e6),
        ),
    ]
    refs = [(chip, "rth_ja"), (chip, "tj_max")]
    checks = [
        dev.judge(chip, "vin_abs_max", "最高输入电压", p["v_in"], "V", "≥ 输入电压"),
        dev.judge(chip, "i_out_max", "稳压器带得动要的电流", p["i_out_a"], "A", "I_o,max ≥ 要的输出电流"),
        le(
            dev,
            "dropout_max",
            "压差够不够",
            dev.value(chip, "dropout_max"),
            p["v_in"] - p["v_out"],
            "V",
            "最大压差 ≤ V_in − V_o",
            [(chip, "dropout_max")],
        ),
        c.judge(
            "tj",
            "结温",
            hot,
            tj,
            "℃",
            "环境 + 损耗 × 热阻 ≤ 最高结温",
            status=stat(dev, refs, None if None in (hot, tj) else hot <= tj),
            source=src(dev, refs),
        ),
        c.judge("sag", "负载突加跌落（≤ 3 %）", sag, 0.03 * p["v_out"], "V", "ΔV ≤ 3 % × V_o"),
    ]
    return items, checks


# ------------------------------------------------------------------------------------------------- 双向 RS-485


def gen_rs485(block, spec, d):
    p, k = block["params"], block["key"]
    chip = {"1": "RX", "2": "DE", "3": "DE", "4": "TX", "5": "GND", "6": "A", "7": "B", "8": "+3V3"}
    esd = {"1": "A", "2": "B", "3": "GND"}
    return [
        c.part("U92", "Interface_UART:MAX3485", p["xcvr"], FP_SOIC8, k, chip, "IC-RS485", "RS-485 收发（示例选型）"),
        _c("C97", "100n", "+3V3", "GND", k),
        _r("R93", "10k", "DE", "GND", k, "上电时不发送"),
        _r("R94", c.fmt(p["r_term"]), "A", "B", k, "终端电阻"),
        _r("R95", c.fmt(p["r_bias"]), "+3V3", "A", k, "空闲偏置"),
        _r("R96", c.fmt(p["r_bias"]), "B", "GND", k, "空闲偏置"),
        c.part("D94", "Diode:SM712_SOT23", p["esd"], FP_SOT23, k, esd, "ESD-485", "防静电"),
        _term("J91", 4, "RS-485", k, {"1": "A", "2": "B", "3": "GND", "4": "GND"}, "RS-485"),
    ]


def idle_diff(p, vcc=3.3):
    """总线没人发时 A−B 的电压：偏置电阻和两头的终端电阻分压"""
    rt = p["r_term"] / 2
    return vcc * rt / (2 * p["r_bias"] + rt)


def calc_rs485(block, spec, d, parts):
    p, dev = block["params"], d["devices"]
    v = idle_diff(p)
    ok = abs(p["r_term"] - p["z_cable"]) < 1e-9
    items = [
        c.item("v_idle", "空闲时 A−B 电压", v, "V", "V_CC·(R_终端/2)/(2·R_偏置 + R_终端/2)", note="两头各一只终端电阻")
    ]
    checks = [
        c.judge(
            "r_term",
            "终端电阻与电缆阻抗一致",
            p["z_cable"],
            p["r_term"],
            "Ω",
            "R_终端 = Z_电缆",
            status=c.PASS if ok else c.FAIL,
        ),
        c.judge("v_idle", "空闲时能认成 1", p["v_idle_min"], v, "V", "A−B ≥ 接收门限（取值见参数）"),
        dev.in_range(p["xcvr"], "vcc_range", "收发器供电 3.3 V 在工作范围内", 3.3, "V"),
    ]
    return items, checks


# ------------------------------------------------------------------------------------------------- 24 V 数字输入


def gen_dio_in24(block, spec, d):
    """每路：端子 → 分压 → N 沟道管栅极（带滤波电容）→ 漏极上拉到 3.3 V。有 24 V 时输出为低，固件取反"""
    p, k, ch = block["params"], block["key"], block["params"]["channels"]
    pins = {str(i + 1): "IN_{}".format(n) for i, n in enumerate(ch)}
    pins.update({str(len(ch) + 1): "GND", str(len(ch) + 2): "GND"})
    out = [_term("J92", len(ch) + 2, "DI", k, pins, "24 V 数字输入")]
    for i, n in enumerate(ch):
        g, f, o = "DG_{}".format(n), "IN_{}".format(n), "DI_{}".format(n)
        out += [
            _r("R{}".format(100 + 3 * i), p["r_top"], f, g, k, "分压上臂" if i == 0 else ""),
            _r("R{}".format(101 + 3 * i), p["r_bottom"], g, "GND", k, "分压下臂" if i == 0 else ""),
            _r("R{}".format(102 + 3 * i), p["r_pullup"], "+3V3", o, k, "上拉" if i == 0 else ""),
            _c("C{}".format(100 + i), p["c_filter"], g, "GND", k, "滤波" if i == 0 else ""),
            _nfet("Q{}".format(100 + i), p["fet"], g, "GND", o, k, "MOS-SMALL", "反相、电平转换" if i == 0 else ""),
        ]
    return out


def di_values(spec, p):
    rt, rb, cf = c.parse(p["r_top"]), c.parse(p["r_bottom"]), c.parse(p["c_filter"])
    ratio = rb / (rt + rb)
    tau = rt * rb / (rt + rb) * cf
    vth = p["v_th_nom"]
    v = spec["vin_v"] * ratio
    return {
        "ratio": ratio,
        "tau": tau,
        "v_on": p["v_on_min"] * ratio,
        "v_off": p["v_off_max"] * ratio,
        "v_max": spec["vin_max_v"] * ratio,
        "t_on": None if v <= vth else -tau * math.log(1 - vth / v),
    }


def calc_dio_in24(block, spec, d, parts):
    p, dev, fet = block["params"], d["devices"], block["params"]["fet"]
    x = di_values(spec, p)
    lo, hi, vgs = dev.value(fet, "vgs_th_min"), dev.value(fet, "vgs_th_max"), (dev._p(fet, "vgs_abs") or {}).get("max")
    items = [
        c.item("ratio", "分压比", x["ratio"], "", "R_下 / (R_上 + R_下)"),
        c.item("tau", "滤波时间常数", x["tau"], "s", "(R_上 ∥ R_下)·C"),
        c.item(
            "t_on",
            "从有电到认出来",
            x["t_on"],
            "s",
            "−τ·ln(1 − V_门限/V)",
            note="门限 {:g} V 是设计取值".format(p["v_th_nom"]),
        ),
        c.item(
            "i_in",
            "每路输入电流",
            spec["vin_v"] / (c.parse(p["r_top"]) + c.parse(p["r_bottom"])),
            "A",
            "V / (R_上 + R_下)",
        ),
    ]
    checks = [
        c.judge(
            "vin_on",
            "规格电压够得到“认成有”的电压",
            p["v_on_min"],
            spec["vin_v"],
            "V",
            "V_输入 ≥ 认有电压",
            status=c.PASS if spec["vin_v"] >= p["v_on_min"] else c.FAIL,
            note="改了规格电压，分压电阻和认有电压要一起改",
        ),
        c.judge(
            "on",
            "输入 {:g} V 时一定认成有".format(p["v_on_min"]),
            hi,
            x["v_on"],
            "V",
            "分压后 ≥ 门限（最大）",
            status=stat(dev, [(fet, "vgs_th_max")], None if hi is None else x["v_on"] >= hi),
            source=src(dev, [(fet, "vgs_th_max")]),
        ),
        le(
            dev,
            "off",
            "输入 {:g} V 时一定认成无".format(p["v_off_max"]),
            x["v_off"],
            lo,
            "V",
            "分压后 ≤ 门限（最小）",
            [(fet, "vgs_th_min")],
        ),
        c.judge(
            "vgs",
            "栅极不过压",
            x["v_max"],
            vgs,
            "V",
            "分压后最高 ≤ 栅源极限",
            status=c.UNKNOWN if vgs is None else c.verdict(vgs >= x["v_max"], dev.checked(fet, "vgs_abs")),
            source=dev.source(fet, "vgs_abs"),
        ),
        c.judge("t_on", "响应时间", x["t_on"], p["t_on_max_s"], "s", "≤ 要求（示例值）"),
    ]
    return items, checks


# ------------------------------------------------------------------------------------------------- 低边数字输出


def gen_dio_out_low(block, spec, d):
    """每路：主控 → 栅极电阻 → N 沟道管，漏极接负载，负载另一头接 +24 V；续流二极管接回 +24 V"""
    p, k, ch = block["params"], block["key"], block["params"]["channels"]
    pins = {"1": "VLOAD", **{str(i + 2): "OUT_{}".format(n) for i, n in enumerate(ch)}, str(len(ch) + 2): "GND"}
    out = [_term("J93", len(ch) + 2, "DO", k, pins, "数字输出（低边）")]
    for i, n in enumerate(ch):
        g, o = "GO_{}".format(n), "OUT_{}".format(n)
        out += [
            _r("R{}".format(130 + 2 * i), p["r_gate"], "DO_{}".format(n), g, k, "栅极电阻" if i == 0 else ""),
            _r("R{}".format(131 + 2 * i), p["r_pulldown"], g, "GND", k, "上电时关断" if i == 0 else ""),
            _nfet("Q{}".format(120 + i), p["fet"], g, "GND", o, k, "MOS-LOGIC-60V", "负载开关" if i == 0 else ""),
            c.part(
                "D{}".format(100 + i),
                "Device:D_Schottky",
                p["d_flyback"],
                "Diode_SMD:D_SMA",
                k,
                {"1": "VLOAD", "2": o},
                "DIO-SMA",
                "续流" if i == 0 else "",
            ),
        ]
    return out


def release_time(spec, p):
    """关断后电流降到 10 % 的时间：续流时线圈两端 −V_F，i(t) = (I + V_F/R)·e^(−tR/L) − V_F/R"""
    r, tail = spec["vin_v"] / p["i_out_a"], p["vf_flyback"]
    i0 = p["i_out_a"]
    return p["load_l_h"] / r * math.log((i0 + tail / r) / (0.1 * i0 + tail / r))


def calc_dio_out_low(block, spec, d, parts):
    p, dev, m, fet = block["params"], d["devices"], d["derating"], block["params"]["fet"]
    i, vmax = p["i_out_a"], spec["vin_max_v"]
    rds, at = dev.value(fet, "rds_on_max_low"), dev.value(fet, "rds_on_low_vgs")
    items = [
        c.item("i_out", "每路电流（示例值）", i, "A"),
        c.item("p_cond", "每只管子导通损耗", None if rds is None else i * i * rds, "W", "I²·R_DS(on)"),
        c.item(
            "t_rel",
            "感性负载释放时间",
            release_time(spec, p),
            "s",
            "(L/R)·ln((I + V_F/R)/(0.1·I + V_F/R))",
            note="负载电感 {:g} H、续流压降 {:g} V 是示例值".format(p["load_l_h"], p["vf_flyback"]),
        ),
    ]
    drive = [(fet, "rds_on_low_vgs")]
    checks = [
        dev.judge(fet, "vds", "输出管耐压", m["mosfet"] * vmax, "V", "V_DS ≥ {:g} × V_最高".format(m["mosfet"])),
        dev.judge(fet, "id_25c", "输出管电流", i, "A", "I_D ≥ 每路电流"),
        le(dev, "drive", "3.3 V 推得开", at, 3.3, "V", "导通电阻给出时的栅压 ≤ 3.3 V", drive),
        c.judge(
            "d_v",
            "续流二极管反向耐压",
            m["diode"] * vmax,
            c.rating(p["d_flyback"]),
            "V",
            "耐压 ≥ {:g} × V_最高".format(m["diode"]),
        ),
        c.judge("d_i", "续流二极管电流", i, c.rating(p["d_flyback"], "A"), "A", "I_额定 ≥ 每路电流"),
    ]
    return items, checks


# ------------------------------------------------------------------------------------------------- 电源输出（E10）


def gen_dc_output(block, spec, d):
    p, k = block["params"], block["key"]
    r = led_values(p["v_out"], p["vf_led"], p["i_led_a"])
    return [
        _term("J95", 2, "{:g}V OUT".format(p["v_out"]), k, {"1": "VIN", "2": "GND"}, "电源输出"),
        c.two("C98", "Device:C", p["c_out"], "VIN", "GND", k, FP_C1206, "CAP-1206", "输出电容"),
        c.part("D95", "Device:LED", "LED", FP_LED, k, {"1": "GND", "2": "LED"}, "LED-0603", "电源指示灯"),
        _r("R97", c.fmt(r["r"]), "VIN", "LED", k, "指示灯限流"),
    ]


def led_values(v_out, vf, i):
    """指示灯限流电阻：R = (V_o − V_F)/I"""
    need = (v_out - vf) / i
    r = c.nearest(need, "E24")
    return {"need": need, "r": r, "i": (v_out - vf) / r}


def calc_dc_output(block, spec, d, parts):
    p, m = block["params"], d["derating"]
    r = led_values(p["v_out"], p["vf_led"], p["i_led_a"])
    loss = r["i"] ** 2 * r["r"]
    items = [
        c.item("i_out", "这一路输出电流", p["i_out_a"], "A", note="需求给的"),
        c.item("r_need", "指示灯限流电阻（计算）", r["need"], "Ω", "R = (V_o − V_F)/I", note="V_F、I 是设计取值"),
        c.item("r", "指示灯限流电阻（E24 最接近）", r["r"], "Ω", "取 E24"),
        c.item("i_led", "指示灯电流", r["i"], "A", "(V_o − V_F)/R"),
        c.item("p_r", "限流电阻损耗", loss, "W", "I²·R"),
    ]
    checks = [
        c.judge(
            "c_v",
            "输出电容耐压",
            m["capacitor"] * p["v_out"],
            c.rating(p["c_out"]),
            "V",
            "耐压 ≥ {:g} × V_o".format(m["capacitor"]),
        ),
        c.judge("p_r", "限流电阻功率", loss, p["r_power_w"], "W", "额定功率（设计取值）≥ 损耗"),
    ]
    return items, checks
