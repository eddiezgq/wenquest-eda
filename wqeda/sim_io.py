# -*- coding: utf-8 -*-
"""仿真标准题（E3）：主控通信板的六种功能块，加上原来没有题的八种。每题一张小网表，读数和计算书的公式对照。

和 sim_ctrl.py 同一套做法：这里只写网表和公式，跑 ngspice、比较、判定都在 sim_ctrl.run_unit。
开关、二极管用理想模型（压降另加电压源），所以题目核对的是公式和参数，不是器件本身。"""

from __future__ import annotations

import math

from .blocks import common as c
from .blocks import io24
from .blocks.mains import fly
from .blocks.power import buck

DIODE = ".model dm d(is=1e-12 n=0.05 rs=1m)\n"
SOFT = ".model dm d(is=1e-9 n=1 rs=10m cjo=1n)\n"  # 工频整流：太理想的二极管不收敛，压降约 0.6 V
SWITCH = ".model swm sw(vt=0.5 vh=0 ron=1m roff=100meg)\n"
# 没有仿真题的种类和原因：测试核对“有题的 + 这里的 = 全部”
NO_SIM = {
    "heatsink": "只有热阻，没有电路；归热分析",
    "ipm_inverter": "整个就是一只功率模块，没有厂家模型；损耗和结温在计算书里算",
}
CHIP = "只仿芯片外面的电路；{}没有厂家模型，内部未仿真"


def _case(name, nets, formulas, reading, allow=0.03, params=None, note=""):
    return {
        "example": name,
        "params": params or {},
        "netlists": nets if isinstance(nets, dict) else {"main": nets},
        "formulas": formulas,
        "reading": reading,
        "checks": [(k, allow) for k in formulas],
        "note": note,
    }


def _ripple(vin, vo, f, ind):
    """降压开关级：输出钳在 V_o，量电感电流纹波"""
    per = 1 / f
    net = (
        "* buck switching cell\nVin in 0 {vi:g}\nVg g 0 PULSE(0 1 0 1n 1n {ton:g} {per:g})\nS1 in sw g 0 swm\n{sw}"
        "D1 0 sw dm\n{dm}L1 sw out {L:g} ic=0\nVo out 0 {vo:g}\n.tran {st:g} {ts:g} 0 {st:g} uic\n"
        ".meas tran imax MAX i(L1) FROM={t1:g} TO={ts:g}\n.meas tran imin MIN i(L1) FROM={t1:g} TO={ts:g}\n"
        ".meas tran ripple PARAM='imax-imin'\n.end\n"
    ).format(
        vi=vin,
        vo=vo,
        L=ind,
        ton=vo / vin * per - 1e-9,
        per=per,
        st=per / 1000,
        ts=3 * per,
        t1=2 * per - per / 100,
        sw=SWITCH,
        dm=DIODE,
    )
    return net, (vin - vo) * vo / (vin * f * ind)


def buck_case(spec, p, dev):
    vin = spec.get("vin_v") or spec["bus_voltage_v"]
    b = buck(p, {**spec, "bus_voltage_v": vin})
    net, want = _ripple(vin, p["v_out"], p["f_sw_mhz"] * 1e6, b["l"])
    return _case("降压开关级", net, {"ripple": want}, {"ripple": ("电感电流纹波（峰峰）", "A")}, 0.05)


def dc_input_case(spec, p, dev):
    t = io24.hold_time(spec, p)
    net = (
        "* hold-up, constant current load\nC1 a 0 {c:g} ic={v:g}\nI1 a 0 DC {i:g}\n.tran {st:g} {ts:g} 0 {st:g} uic\n"
        ".meas tran t_hold WHEN v(a)={vm:g} FALL=1\n.end\n"
    ).format(c=c.parse(p["c_bulk"]), v=spec["vin_v"], i=spec["i_in_a"], vm=p["v_hold_min"], st=t / 500, ts=1.5 * t)
    return _case("断电保持", net, {"t_hold": t}, {"t_hold": ("断电保持时间", "s")})


def ldo_case(spec, p, dev):
    t = p["t_react_s"]
    net = (
        "* load step before the regulator reacts\nC1 a 0 {c:g} ic={v:g}\nI1 a 0 PWL(0 0 1n {i:g})\n"
        ".tran {st:g} {ts:g} 0 {st:g} uic\n.meas tran v1 FIND v(a) AT={t:g}\n.meas tran sag PARAM='{v:g}-v1'\n.end\n"
    ).format(c=c.parse(p["c_out"]), v=p["v_out"], i=p["i_step_a"], t=t, st=t / 500, ts=1.2 * t)
    return _case("负载突加", net, {"sag": io24.ldo_sag(p)}, {"sag": ("输出跌落", "V")})


def dc_output_case(spec, p, dev):
    r = io24.led_values(p["v_out"], p["vf_led"], p["i_led_a"])
    net = (
        "* output indicator\nV1 a 0 {v:g}\nR1 a b {r:g}\nVf b 0 {f:g}\n.tran 1u 10u\n"
        ".meas tran i_led FIND i(Vf) AT=5u\n.end\n"
    ).format(v=p["v_out"], r=r["r"], f=p["vf_led"])
    return _case("指示灯电流", net, {"i_led": r["i"]}, {"i_led": ("指示灯电流", "A")})


def rs485_case(spec, p, dev):
    net = (
        "* idle bias, both ends terminated\nVcc vcc 0 PWL(0 0 1u 3.3)\nR1 vcc a {rb:g}\nR2 b 0 {rb:g}\n"
        "R3 a b {rt:g}\nR4 a b {rt:g}\n"
        "C1 a b 1p\n.tran 0.1u 100u\n"
        ".meas tran va FIND v(a) AT=90u\n.meas tran vb FIND v(b) AT=90u\n.meas tran v_idle PARAM='va-vb'\n.end\n"
    ).format(rb=p["r_bias"], rt=p["r_term"])
    return _case("总线空闲偏置", net, {"v_idle": io24.idle_diff(p)}, {"v_idle": ("空闲时 A−B 电压", "V")})


def dio_in_case(spec, p, dev):
    x = io24.di_values(spec, p)
    if x["t_on"] is None:
        return None
    net = (
        "* 24 V input: divider and filter\nV1 in 0 PWL(0 0 1n {v:g})\nR1 in g {rt:g}\nR2 g 0 {rb:g}\n"
        "C1 g 0 {cf:g} ic=0\n"
        ".tran {st:g} {ts:g} 0 {st:g} uic\n.meas tran t_on WHEN v(g)={vth:g} RISE=1\n.end\n"
    ).format(
        v=spec["vin_v"],
        rt=c.parse(p["r_top"]),
        rb=c.parse(p["r_bottom"]),
        cf=c.parse(p["c_filter"]),
        vth=p["v_th_nom"],
        st=x["tau"] / 500,
        ts=6 * x["tau"],
    )
    return _case("输入滤波", net, {"t_on": x["t_on"]}, {"t_on": ("从有电到过门限", "s")})


def dio_out_case(spec, p, dev):
    r, ind, i0, vf = spec["vin_v"] / p["i_out_a"], p["load_l_h"], p["i_out_a"], p["vf_flyback"]
    t = io24.release_time(spec, p)
    net = (
        "* inductive load released through a flyback diode\nL1 a b {L:g} ic={i:g}\nR1 b 0 {r:g}\n"
        "D1 0 k dm\nVf k a {vf:g}\n{dm}.tran {st:g} {ts:g} 0 {st:g} uic\n"
        ".meas tran t_rel WHEN i(L1)={i1:g} FALL=1\n.end\n"
    ).format(L=ind, i=i0, r=r, vf=vf, dm=DIODE, st=t / 1000, ts=2 * t, i1=0.1 * i0)
    return _case("感性负载释放", net, {"t_rel": t}, {"t_rel": ("电流降到 10 % 的时间", "s")})


# ------------------------------------------------------------------------------------------------- 原来没有题的


def bridge_case(spec, p, dev):
    from .blocks.mains import power_budget

    vrms, f = spec["vin_min_vac"], spec["f_line_min_hz"]
    i = power_budget(spec)["i_in"]
    net = (
        "* full bridge, resistive load\nV1 a b SIN(0 {vp:g} {f:g})\nD1 a p dm\nD2 b p dm\nD3 n a dm\nD4 n b dm\n"
        "{dm}V2 p q DC 0\nR1 q n {r:g}\n"
        "Rg b 0 1\n.tran 20u {ts:g} 0 20u\n.meas tran i_avg AVG i(V2) FROM={t1:g} TO={ts:g}\n.end\n"
    ).format(vp=math.sqrt(2) * vrms, f=f, dm=SOFT, r=vrms / i, ts=4 / f, t1=2 / f)
    want = 2 * math.sqrt(2) / math.pi * i
    return _case("全波整流平均电流", net, {"i_avg": want}, {"i_avg": ("整流后平均电流", "A")})


def ac_input_case(spec, p, dev):
    r = dev.value(p["ntc"], "r25")
    if r is None:
        return None
    vp = math.sqrt(2) * spec["vin_max_vac"] * (1 + spec["line_tolerance"])
    net = (
        "* inrush at the line peak\nV1 a 0 DC {v:g}\nR1 a b {r:g}\nC1 b 0 {c:g} ic=0\n"
        ".tran {st:g} {ts:g} 0 {st:g} uic\n"
        ".meas tran i_in MIN i(V1)\n.meas tran i_rush PARAM='-i_in'\n.end\n"
    ).format(v=vp, r=r, c=spec["c_bus_f"], st=r * spec["c_bus_f"] / 1000, ts=r * spec["c_bus_f"])
    return _case("上电浪涌", net, {"i_rush": vp / r}, {"i_rush": ("浪涌电流峰值", "A")})


def flyback_case(spec, p, dev):
    x = fly(spec, p)
    ton = x["dmax"] / p["f_sw"]
    net = (
        "* primary current ramp at minimum bus\nV1 a 0 DC {v:g}\nL1 a 0 {L:g} ic=0\n.tran {st:g} {t:g} 0 {st:g} uic\n"
        ".meas tran i_pk MAX i(L1)\n.end\n"
    ).format(v=x["vmin"], L=x["lp"], t=ton, st=ton / 500)
    # ngspice 不许电压源和电感直接成环：串 1 毫欧
    net = net.replace("L1 a 0 ", "Rs a b 1m\nL1 b 0 ")
    return _case("初级电流斜坡", net, {"i_pk": x["i_pk"]}, {"i_pk": ("初级峰值电流", "A")})


def half_bridge_case(spec, p, dev):
    r = dev.value(p["fet"], "rds_on_max")
    if r is None:
        return None
    i = spec["phase_current_a"]
    net = (
        "* conduction loss with a sine phase current\nI1 0 a SIN(0 {ip:g} 100)\nR1 a 0 {r:g}\n.tran 10u 20m\n"
        "Bp p 0 V=v(a)*v(a)/{r:g}\nRp p 0 1k\n.meas tran p_cond AVG v(p) FROM=0 TO=20m\n.end\n"
    ).format(ip=math.sqrt(2) * i, r=r)
    return _case("导通损耗", net, {"p_cond": i * i * r}, {"p_cond": ("正弦电流下的导通损耗", "W")})


def low_side_case(spec, p, dev):
    rs = dev.value(p["shunt"], "r")
    if rs is None:
        return None
    k = p["r_bias"] / (p["r_in"] + p["r_bias"])
    i = p["i_trip"] / 2
    want = p["gain"] * (p["v_ref"] * (1 - k) + i * rs * k)
    net = (
        "* bias network and gain\nVr r 0 PWL(0 0 1u {vr:g})\nI1 0 s DC {i:g}\nRs s 0 {rs:g}\nR1 s x {ri:g}\n"
        "R2 r x {rb:g}\nC1 x 0 1p\n"
        "E1 o 0 x 0 {g:g}\nRo o 0 10k\n.tran 0.1u 100u\n.meas tran v_out FIND v(o) AT=90u\n.end\n"
    ).format(vr=p["v_ref"], i=i, rs=rs, ri=p["r_in"], rb=p["r_bias"], g=p["gain"])
    return _case(
        "偏置和放大",
        net,
        {"v_out": want},
        {"v_out": ("半个保护电流时的输出", "V")},
        0.03,
        note="公式没算采样电阻对偏置网络的影响（毫欧对千欧）",
    )


def can_case(spec, p, dev):
    z, rt, v, rs = p["z_cable"], p["r_term"], 2.0, 10.0
    want = v * z / (z + rs) * 2 * rt / (rt + z)
    net = (
        "* far end of a terminated line\nV1 s 0 PWL(0 0 1n {v:g})\nRs s a {rs:g}\nT1 a 0 b 0 Z0={z:g} TD=50n\n"
        "Rt b 0 {rt:g}\n"
        ".tran 0.1n 400n\n.meas tran v_far MAX v(b)\n.end\n"
    ).format(v=v, rs=rs, z=z, rt=rt)
    return _case(
        "终端匹配",
        net,
        {"v_far": want},
        {"v_far": ("电缆远端电压最高（没有反射抬高）", "V")},
        note="激励 2 V、源阻 10 Ω、电缆延时 50 ns 是题目取值",
    )


def sensor_case(spec, p, dev):
    tau = p["r_filter"] * p["c_filter"]
    net = (
        "* RC filter step\nV1 a 0 PWL(0 0 {rise:g} 1)\nR1 a b {r:g}\nC1 b 0 {c:g} ic=0\n"
        ".tran {st:g} {ts:g} 0 {st:g} uic\n"
        ".meas tran t_half WHEN v(b)=0.5 RISE=1\n.end\n"
    ).format(rise=tau / 1e4, r=p["r_filter"], c=p["c_filter"], st=tau / 500, ts=5 * tau)
    return _case("输入滤波", net, {"t_half": tau * math.log(2)}, {"t_half": ("升到一半的时间", "s")})


# ------------------------------------------------------------------------------------------------- 只到芯片外围（E6）


def mcu_case(spec, p, dev):
    """晶振两脚之间看进去的电容：两只负载电容串联，再并上杂散电容。加 1 V 交流，由电流反推"""
    if not p.get("xtal_part") or p.get("c_stray_pf") is None:
        return None
    f, cx, cs = c.parse(p["xtal"]), c.parse(p["c_load"]), float(p["c_stray_pf"]) * 1e-12
    net = (
        "* load capacitance seen by the crystal\nV1 a b DC 0 AC 1\nC1 a 0 {cx:g}\nC2 b 0 {cx:g}\n"
        "Cs a b {cs:g}\nR1 b 0 1g\nH1 m 0 V1 1\n"
        ".ac lin 3 {lo:g} {hi:g}\n.meas ac ia FIND vm(m) AT={f:g}\n"
        ".meas ac c_eff PARAM='ia/(2*3.14159265358979*{f:g})'\n.end\n"
    ).format(cx=cx, cs=cs, f=f, lo=0.5 * f, hi=1.5 * f)
    return _case(
        "晶振负载电容", net, {"c_eff": cx / 2 + cs}, {"c_eff": ("晶振看到的负载电容", "F")}, note=CHIP.format("主控")
    )


def ssi_case(spec, p, dev):
    out = can_case(spec, p, dev)
    return {**out, "example": "数据线终端匹配", "note": CHIP.format("收发器") + "。" + out["note"]}


def panel_case(spec, p, dev):
    """偏置、终端电阻写在生成器里，从展开的器件上取"""
    from .blocks.ctrl import gen_panel_iso

    def between(a, b):
        for q in gen_panel_iso({"params": p, "key": "x"}, spec, {}):
            if q["lib"] == "Device:R" and set(q["pins"].values()) == {a, b}:
                return c.parse(q["value"])

    up, down = between("+3V3_ISO", "PNL_A"), between("PNL_B", "GND_ISO")
    rt = between("PNL_A", "PNL_B")
    if up != down:
        return None
    out = rs485_case(spec, {"r_bias": up, "r_term": rt}, dev)
    return {**out, "note": CHIP.format("隔离器、隔离电源")}


def stepper_case(spec, p, dev):
    if "r_sense" not in p:
        return None
    i, rs, top, bot = p["i_coil_rms"], p["r_sense"], p["r_vref_top"], p["r_vref_bot"]
    net = (
        "* reference divider and sense resistor loss\nV1 a 0 PWL(0 0 1u {v:g})\nR1 a r {top:g}\nR2 r 0 {bot:g}\n"
        "C1 r 0 1p\nI1 0 s SIN(0 {ip:g} 100)\nR3 s 0 {rs:g}\nBp p 0 V=v(s)*v(s)/{rs:g}\nRp p 0 1k\n.tran 10u 20m\n"
        ".meas tran v_vref FIND v(r) AT=10m\n.meas tran p_sense AVG v(p) FROM=0 TO=20m\n.end\n"
    ).format(v=p["v_5vout"], top=top, bot=bot, ip=math.sqrt(2) * i, rs=rs)
    return _case(
        "电流基准和采样电阻",
        net,
        {"v_vref": p["v_5vout"] * bot / (top + bot), "p_sense": i * i * rs},
        {"v_vref": ("电流基准电压", "V"), "p_sense": ("每相采样电阻损耗", "W")},
        note=CHIP.format("驱动芯片"),
    )


CASES = {
    "mcu_core": mcu_case,
    "ssi_rs485": ssi_case,
    "panel_iso": panel_case,
    "stepper": stepper_case,
    "dc_input": dc_input_case,
    "buck": buck_case,
    "ldo": ldo_case,
    "dc_output": dc_output_case,
    "rs485": rs485_case,
    "dio_in24": dio_in_case,
    "dio_out_low": dio_out_case,
    "aux_supply": buck_case,
    "bridge": bridge_case,
    "ac_input": ac_input_case,
    "flyback_aux": flyback_case,
    "half_bridge": half_bridge_case,
    "low_side_sense": low_side_case,
    "can": can_case,
    "sensor_inputs": sensor_case,
}
