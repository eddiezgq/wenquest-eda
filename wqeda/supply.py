# -*- coding: utf-8 -*-
"""每一路电源要供多少电流（E10，ADR-0018）：从下游往上加。纯计算，不联网、不调 AI。

单元要写好端口（接哪个网络）。没有用电数据的下游记作 None，由检查判“未知”，不当 0 混过去。"""

from __future__ import annotations

import math

from .blocks import docs

EFFICIENCY = 0.8  # 降压的效率，设计取值（往保守取）
SUPPLY = {"buck": "VOUT", "ldo": "VOUT", "aux_supply": "+12V", "dc_input": "VIN"}  # 哪种块的哪个端口在供电


def _vin(spec):
    return spec.get("vin_v") or spec.get("bus_voltage_v")


def step_down(v_out, amps, spec):
    """降压从输入取多少电流：V_o·I_o ÷（效率 × V_in）"""
    return v_out * amps / (EFFICIENCY * _vin(spec))


def draws(units, spec):
    """{网络: [(单元编号, 安培；不知道是 None)]}"""
    out = {}
    for u in units:
        p, t, net = u["params"], u["type"], u.get("ports") or {}
        for port, m in docs.ports(u, units).items():
            if m["kind"] not in ("power", "power_stage") or port not in net:
                continue
            if t == "dio_out_low" and port == "VLOAD":
                amps = len(p["channels"]) * p["i_out_a"]
            elif m["dir"] == "out":
                continue
            elif t == "ldo":
                amps = p["i_out_a"]
            elif t in ("buck", "aux_supply"):
                amps = step_down(p["v_out"], p["i_out_a"], spec)
            elif t == "dc_output":
                amps = p["i_out_a"] + p["i_led_a"]
            else:
                amps = None
            out.setdefault(net[port], []).append((u["id"], amps))
    return out


def chains(units, spec):
    """每一路供电：[{id, net, have, need, blind}]。need 是已知的加起来；blind 是没有用电数据的下游"""
    use, out = draws(units, spec), []
    for u in units:
        port = SUPPLY.get(u["type"])
        net = (u.get("ports") or {}).get(port)
        if net is None:
            continue
        rows = use.get(net, [])
        have = spec.get("i_in_a") if u["type"] == "dc_input" else u["params"]["i_out_a"]
        out.append(
            {
                "id": u["id"],
                "net": net,
                "have": have,
                "need": sum(a for _, a in rows if a is not None),
                "rows": rows,
                "blind": [i for i, a in rows if a is None],
            }
        )
    return out


def up(x):
    """往上取到 0.01 A"""
    return round(math.ceil(x * 100 - 1e-9) / 100, 2)
