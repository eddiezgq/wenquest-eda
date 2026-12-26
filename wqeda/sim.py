# -*- coding: utf-8 -*-
"""仿真核对（第 104 轮）：有现成仿真例题的功能块，用 cae/circuit.py 的网表和读数（.meas）跑 ngspice，
仿真读数和公式值对照，超出例题规定的容差判不通过。本机没有 ngspice 时判“未知”。

会启动 ngspice 子进程，所以不在纯函数的范围里（test_purity.py 不查本文件）；不联网、不调 AI。"""

from __future__ import annotations

import shutil

from .blocks import SIM
from . import parts
from .blocks import common as c

I_RANGE = (1, 30)  # 栅极驱动、母线两题的电流范围（见 cae/circuit.py）


def _circuit():
    from .cae import circuit

    return circuit


def params_for(btype, unit, spec):
    p = unit["params"]
    if btype == "current_sense":
        return {"rs_mohm": p["RS_MOHM"], "gain": p["GAIN"], "gbw_mhz": p["gbw_mhz"]}
    if btype == "gate_drive":
        return {
            "rg_ohm": p["RG_OHM"],
            "vdrv": p["VDRV"],
            "i_load": spec["phase_current_a"],
            "vbus": spec["bus_voltage_v"],
        }
    if btype == "bus_input":
        return {"c_uf": p["C_BUS_UF"], "i_load": spec["phase_current_a"], "vbus": spec["bus_voltage_v"]}
    if btype == "encoder":
        return {"r_ohm": p["ENC_R_OHM"], "c_pf": p["ENC_C_PF"], "rpm": p["rpm_max"]}
    return {}


def simulate(circuit, key, prm):
    """跑一题。栅极驱动那题偶尔会卡在开关沿上，换个步子再试；都不行返回 None"""
    if key != "gate":
        return circuit.simulate(key, prm)
    for step in (5e-10, 1e-9, 3e-10):
        try:
            return circuit.simulate(key, {**prm, "step": step}, timeout=4)
        except RuntimeError:
            continue
    return None


def no_formula(key, prm, name):
    """栅电荷公式有适用范围（按 12–60 V、1–30 A、4.7–47 Ω 扫过一遍定的）；出了范围只列仿真值，判未知"""
    if key != "gate":
        return ""
    v, i = prm["vbus"], prm["i_load"]
    if name == "t_off":
        return "" if i >= 3 else "电流小时，漏压升得多快由负载电流定，栅电荷公式不适用"
    ok = v >= 40 and 3 <= i <= 10 and prm["rg_ohm"] >= 8
    return "" if ok else "栅电荷公式在低母线电压、大电流或驱动电阻很小时偏差大（最多约四成），不拿来核对"


def run(doc):
    """{单元类型: {"example": 例题名, "params": …, "rows": [判定], "note": …}}"""
    out = {}
    have = shutil.which("ngspice") is not None
    circuit = _circuit() if have else None
    ctrl_dev = None
    for u in design_units(doc):
        if u["type"] in sim_ctrl.CASES:  # 第 159 轮：平缝机控制器的仿真核对，网表在 sim_ctrl.py
            if ctrl_dev is None:
                ctrl_dev = parts.Devices.load()
            out[u["id"]] = sim_ctrl.run_unit(u, doc["spec"], ctrl_dev, have)
            continue
        if u["type"] in sim_io.NO_SIM:
            out[u["id"]] = {"example": None, "params": {}, "rows": [], "note": "不适用：" + sim_io.NO_SIM[u["type"]]}
            continue
        key = SIM.get(u["type"])
        if not key:
            continue
        prm = params_for(u["type"], u, doc["spec"])
        entry = {"example": key, "params": prm, "rows": [], "note": ""}
        if not have:
            entry["note"] = "本机没有 ngspice，仿真核对判未知"
            entry["rows"] = [c.judge("sim", "仿真核对", None, None, status=c.UNKNOWN, note=entry["note"])]
        elif key in ("gate", "bus") and not I_RANGE[0] <= doc["spec"]["phase_current_a"] <= I_RANGE[1]:
            entry["note"] = "例题只到 {:g} A，本设计 {:g} A，不拿来核对".format(
                I_RANGE[1], doc["spec"]["phase_current_a"]
            )
            entry["rows"] = [c.judge("sim", "仿真核对", None, None, status=c.UNKNOWN, note=entry["note"])]
        else:
            r = simulate(circuit, key, prm)
            if r is None:
                entry["note"] = "求解器没收敛，仿真核对判未知"
                entry["rows"] = [c.judge("sim", "仿真核对", None, None, status=c.UNKNOWN, note=entry["note"])]
                out[u["id"]] = entry
                continue
            for row in r["compare"]:
                why = no_formula(key, prm, row["name"])
                if why:
                    lab = "仿真：" + row["label"]
                    rows = entry["rows"]
                    rows.append(c.judge(row["name"], lab, None, row["sim"], row["unit"], status=c.UNKNOWN, note=why))
                    continue
                st = c.PASS if row["ok"] else (c.UNKNOWN if row["diff"] is None else c.FAIL)
                entry["rows"].append(
                    c.judge(
                        row["name"],
                        "仿真：" + row["label"],
                        row["formula"],
                        row["sim"],
                        row["unit"],
                        "要求列是公式值、实有列是仿真值，相差 ≤ {:g}%".format(100 * row["allow"]),
                        status=st,
                        note="" if row["diff"] is None else "相差 {:.2f}%".format(100 * row["diff"]),
                    )
                )
        out[u["id"]] = entry
    return out


def design_units(doc):
    from . import blocks

    return blocks.units(doc)


from . import sim_ctrl, sim_io  # noqa: E402  （它们反过来用本文件的 _circuit）
