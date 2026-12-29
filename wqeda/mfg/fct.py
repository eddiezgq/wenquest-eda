# -*- coding: utf-8 -*-
"""功能测试（FCT）：按功能块列出上电先后、每个接口怎么试、该量到多少。

上下限只从三处来，每条都写明：设计里的规格和参数、计算书的公式加公差、器件库里的规格书数据。
推不出来的写“未知，要人定”。没有写办法的功能块列在 no_method 里，不装作测过。
测哪个网络用设计里的网络名，扎哪里见在线测试的扎针表。纯计算。"""

from __future__ import annotations

from .. import blocks
from ..blocks import common as c
from ..blocks import io24
from ..blocks.drive import sense
from ..blocks.power import buck, bus_divider
from .common import corners, csv_text, rules, show, sig, tol

HEAD = ["步", "功能块", "试什么", "怎么做", "量哪里", "标称", "下限", "上限", "单位", "限值从哪来"]
UNKNOWN = "未知，要人定"
ORDER = [
    "dc_input",
    "bus_input",
    "buck",
    "aux_supply",
    "ldo",
    "dc_output",
    "mcu_core",
    "can",
    "rs485",
    "ssi_rs485",
    "encoder",
    "dio_in24",
    "dio_out_low",
    "current_sense",
    "gate_drive",
    "half_bridge",
]


def step(what, how, at, nom=None, lo=None, hi=None, unit="", src=UNKNOWN):
    return {"what": what, "how": how, "at": at, "nominal": nom, "lo": lo, "hi": hi, "unit": unit, "source": src}


def _v_out(p, b):
    """反馈分压定的输出电压：基准、两只电阻各取两头"""
    t = rules()["tolerance"]
    r = tol("", "R")[0]
    top, bot = b["rt"], c.parse(p["r_fb_bottom"])
    nom = p["v_ref"] * (1 + top / bot)
    lo, hi = corners(lambda v, a, d: v * (1 + a / d), v=(p["v_ref"], t["v_ref"]), a=(top, r), d=(bot, r))
    return nom, lo, hi, "V_ref·(1 + R_上/R_下)，基准和电阻取示例公差"


def dc_input(u, spec, dev):
    p, i = u["params"], spec["i_in_a"]
    fuse = c.rating(p["fuse"], "A")
    drop = p["vf_reverse"]
    return [
        step(
            "限流上电",
            "电源调到 {:g} V、限流 {:g} A，慢慢升；一上电就到限流，立刻关掉查短路".format(spec["vin_v"], fuse),
            "输入端子",
            None,
            None,
            fuse,
            "A",
            "保险丝额定电流",
        ),
        step("板子自己的用电", "不接负载，输出全关", "输入端子", i, None, i, "A", "规格 i_in_a"),
        step(
            "防反接后的电压",
            "同上",
            u["ports"]["VIN"],
            spec["vin_v"] - drop,
            spec["vin_v"] - 2 * drop,
            spec["vin_v"],
            "V",
            "V_in − V_F，压降按设计取值的 0–2 倍放行",
        ),
        step("反接不通电", "电源正负对调，限流 0.1 A", "输入端子", 0.0, None, None, "A"),
    ]


def bus_input(u, spec, dev):
    p, vb = u["params"], spec["bus_voltage_v"]
    dv = bus_divider(p, spec)
    r = tol("", "R")[0]
    f = lambda a, d: vb * d / (2 * a + d)  # noqa: E731
    lo, hi = corners(f, a=(dv["r_each"], r), d=(c.parse(p["r_div_bottom"]), r))
    return [
        step("限流上电", "母线从 0 慢慢升到 {:g} V，限流 0.5 A；电容充完电流要落下来".format(vb), "母线端子"),
        step(
            "母线电压读数",
            "母线 {:g} V".format(vb),
            u["ports"]["VBUS_SNS"],
            dv["v_adc"],
            lo,
            hi,
            "V",
            "分压公式，电阻取示例公差",
        ),
    ]


def buck_out(u, spec, dev):
    p = u["params"]
    v = spec.get("vin_v") or spec["bus_voltage_v"]
    nom, lo, hi, src = _v_out(p, buck(p, {**spec, "bus_voltage_v": v}))
    return [step("降压输出", "空载", u["ports"].get("VOUT") or u["ports"]["+12V"], nom, lo, hi, "V", src)]


def _ldo(net, chip, v, dev):
    a = (dev._p(chip, "vout_range") or {}) if chip else {}
    if a.get("min") is not None and a.get("max") is not None:
        return step("稳压输出", "空载", net, v, a["min"], a["max"], "V", dev.source(chip, "vout_range"))
    t = rules()["tolerance"]["supply"]
    return step(
        "稳压输出",
        "空载",
        net,
        v,
        v * (1 - t),
        v * (1 + t),
        "V",
        "示例公差 ±{:g} %（规格书的精度没录）".format(100 * t),
    )


def ldo(u, spec, dev):
    return [_ldo(u["ports"]["VOUT"], u["params"]["chip"], u["params"]["v_out"], dev)]


def dc_output(u, spec, dev):
    p, net = u["params"], u["ports"]["VIN"]
    return [
        step(
            "带载输出",
            "端子上接电子负载，拉 {:g} A，稳 1 分钟再读".format(p["i_out_a"]),
            net,
            p["v_out"],
            src=UNKNOWN + "（线路压降和芯片的负载调整率没录）",
        ),
        step("指示灯", "看灯亮不亮", "指示灯", src="亮"),
    ]


def aux_supply(u, spec, dev):
    return [
        *buck_out(u, spec, dev),
        _ldo(u["ports"]["+5V"], "AMS1117-5.0", 5.0, dev),
        _ldo(u["ports"]["+3V3"], "AMS1117-3.3", 3.3, dev),
    ]


def mcu_core(u, spec, dev):
    p = u["params"]
    f = c.parse(p["xtal"])
    return [
        step(
            "烧测试固件",
            "从烧录口连上，读芯片编号，写入、校验",
            "SWDIO、SWCLK",
            src="型号 {}，读不到就停".format(p["mcu"]),
        ),
        step("晶振频率", "固件把时钟分频后送到一个空脚", "主控空脚", f, None, None, "Hz"),
    ]


def can(u, spec, dev):
    return [step("CAN 收发", "测试台接在总线上，互发 1000 帧", "CANH、CANL", 0.0, None, 0.0, "帧错", "一帧都不许错")]


def rs485(u, spec, dev):
    p, s = u["params"], u["suffix"]
    r = tol("", "R")[0]
    f = lambda b, t: 3.3 * (t / 2) / (2 * b + t / 2)  # noqa: E731
    lo, hi = corners(f, b=(p["r_bias"], r), t=(p["r_term"], r))
    return [
        step(
            "总线空闲电压",
            "测试台那头也接 {:g} Ω，没人发".format(p["r_term"]),
            "A{0} 对 B{0}".format(s),
            io24.idle_diff(p),
            max(lo, p["v_idle_min"]),
            hi,
            "V",
            "偏置分压公式；下限不低于设计要求 {:g} V".format(p["v_idle_min"]),
        ),
        step("RS-485 收发", "测试台对发 1000 字节", "A{0}、B{0}".format(s), 0.0, None, 0.0, "字节错", "一个都不许错"),
    ]


def ssi_rs485(u, spec, dev):
    return [step("SSI 读数", "测试台装作编码器，送一个已知的位置", "SSI 接口", 0.0, None, 0.0, "位错", "一位都不许错")]


def encoder(u, spec, dev):
    p = u["params"]
    f = p["lines"] * p["rpm_max"] / 60
    return [
        step(
            "编码器计数",
            "送 A、B 两路脉冲 {:g} kHz（{:g} 线、{:g} r/min），正转、反转各 {:g} 个脉冲".format(
                f / 1e3, p["lines"], p["rpm_max"], p["lines"]
            ),
            "编码器接口",
            4 * p["lines"],
            4 * p["lines"],
            4 * p["lines"],
            "计数",
            "四倍频：线数 × 4，一个都不许丢",
        ),
        step("零位脉冲", "送一个 Z 脉冲", "编码器接口", 1, 1, 1, "次", "一转一次"),
    ]


def dio_in24(u, spec, dev):
    p = u["params"]
    n = len(p["channels"])
    pts = "IN_1{0}–IN_{1}{0}".format(u["suffix"], n)
    return [
        step(
            "该认“有”",
            "每路加 {:g} V，等 {:g} ms".format(p["v_on_min"], 1e3 * p["t_on_max_s"]),
            pts,
            n,
            n,
            n,
            "路",
            "参数 v_on_min、t_on_max_s",
        ),
        step("该认“无”", "每路加 {:g} V".format(p["v_off_max"]), pts, 0, None, 0, "路", "参数 v_off_max"),
        step("串路", "一次只给一路 {:g} V".format(spec["vin_v"]), pts, 1, 1, 1, "路", "只许那一路亮"),
    ]


def dio_out_low(u, spec, dev):
    p = u["params"]
    n, i = len(p["channels"]), p["i_out_a"]
    pts = "OUT_1{0}–OUT_{1}{0}".format(u["suffix"], n)
    rds = dev.value(p["fet"], "rds_on_max_low")
    ok = "" if rds is None or dev.checked(p["fet"], "rds_on_max_low") else "（数据待核对）"
    v = None if rds is None else i * rds
    return [
        step(
            "导通压降",
            "每路带 {:g} A 电阻负载，一路一路开".format(i),
            pts,
            None,
            None,
            v,
            "V",
            UNKNOWN if v is None else "I·R_DS(on)，{}{}".format(dev.source(p["fet"], "rds_on_max_low"), ok),
        ),
        step("上电不误动", "主控没烧程序，加负载电源", pts, 0, None, 0, "路", "栅极有下拉，一路都不许开"),
        step("全开", "全部输出同时开 1 分钟，共 {:g} A".format(n * i), pts, n, n, n, "路", "参数 channels、i_out_a"),
    ]


def current_sense(u, spec, dev):
    p = u["params"]
    s = sense(p, spec)
    i = spec["phase_current_a"]
    ts = tol(p.get("shunt_tol", ""), "R")
    t = rules()["tolerance"]
    v = s["vz"] + s["g"] * s["rs"] * i
    lo, hi = corners(lambda r, g: s["vz"] + g * r * i, r=(s["rs"], ts[0]), g=(s["g"], t["gain"]))
    z = t["analog_offset_v"]
    pts = "、".join(n for k, n in u["ports"].items() if k.startswith("ISNS_"))
    return [
        step("零点", "三相不通电流", pts, s["vz"], s["vz"] - z, s["vz"] + z, "V", "满量程的一半，零点误差取示例值"),
        step(
            "电流读数",
            "每相通 {:g} A 直流".format(i),
            pts,
            v,
            lo - z,
            hi + z,
            "V",
            "零点 + G·R_s·I；采样电阻公差按{}，放大倍数、零点取示例值".format(ts[1]),
        ),
    ]


def gate_drive(u, spec, dev):
    pts = "、".join(n for k, n in u["ports"].items() if k[:2] in ("GH", "GL"))
    return [
        step("栅极波形", "母线不上电，固件出 50 % 的 PWM", pts, u["params"]["VDRV"], None, None, "V"),
        step("死区", "同上，看同一相上下两管", pts, None, None, None, "s"),
    ]


def half_bridge(u, spec, dev):
    i = spec["phase_current_a"]
    return [
        step(
            "三相出力",
            "母线 {:g} V，接电感负载，每相 {:g} A 跑 1 分钟".format(spec["bus_voltage_v"], i),
            "电机端子",
            i,
            None,
            None,
            "A",
        )
    ]


METHODS = {
    "dc_input": dc_input,
    "bus_input": bus_input,
    "buck": buck_out,
    "ldo": ldo,
    "dc_output": dc_output,
    "aux_supply": aux_supply,
    "mcu_core": mcu_core,
    "can": can,
    "rs485": rs485,
    "ssi_rs485": ssi_rs485,
    "encoder": encoder,
    "dio_in24": dio_in24,
    "dio_out_low": dio_out_low,
    "current_sense": current_sense,
    "gate_drive": gate_drive,
    "half_bridge": half_bridge,
}


def run(doc, dev):
    us = blocks.units(doc)
    steps, none = [], []
    for u in sorted(us, key=lambda u: ORDER.index(u["type"]) if u["type"] in METHODS else 99):
        fn = METHODS.get(u["type"])
        if fn is None:
            none.append({"id": u["id"], "name": blocks.NAMES[u["type"]][0]})
            continue
        steps += [{"id": u["id"], "name": blocks.NAMES[u["type"]][0], **s} for s in fn(u, doc["spec"], dev)]
    for i, s in enumerate(steps, 1):
        s.update(n=i, **{k: sig(s[k]) for k in ("nominal", "lo", "hi")})
    mains = any(k in doc["spec"] for k in ("vin_max_vac",))
    return {
        "steps": steps,
        "no_method": none,
        "open": [s["n"] for s in steps if s["source"] == UNKNOWN],
        "mains": mains,  # 接市电的板子：耐压、接地要按安规另做
    }


def to_csv(got):
    return csv_text(
        HEAD,
        [
            [
                s["n"],
                s["name"],
                s["what"],
                s["how"],
                s["at"],
                show(s["nominal"]),
                show(s["lo"]),
                show(s["hi"]),
                s["unit"],
                s["source"],
            ]
            for s in got["steps"]
        ],
    )
