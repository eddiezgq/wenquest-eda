# -*- coding: utf-8 -*-
"""自主设计的回答格式、目录和核对（E4 第 2 步）。纯函数：不联网、不调 AI。

AI 的回答：
    {"spec":   [{"key", "value", "quote"}],                       # 每个数引用需求原文
     "blocks": [{"type", "count", "quote" | "why", "params": [{"key", "value", "quote" | "why"}]}],
     "skipped": [{"type", "quote", "why"}],                        # 需求里提到、但说了不要的
     "conflicts": [{"what", "quotes": [原话, 原话], "ask"}],         # 需求自相矛盾、要人先定的（ADR-0013）
     "unsupported": [{"what", "quote"}], "questions": [文字]}
quote 必须是需求里的一段，并且含有那个数；没有 quote 的只许动 plan_rules.yaml 里 free 的参数，并写 why。
其余规格、参数、限值都由程序从规则和现有板子补，AI 碰不到。"""

from __future__ import annotations

import copy
import functools
import os
import re

import yaml

from .. import blocks, compose, supply
from ..blocks import docs
from ..compose import pins
from . import outputs
from .check import _norm

HERE = os.path.dirname(os.path.abspath(__file__))
CN = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
COUNT_QUOTE = "放两块以上要写 quote，引用需求里写了这个个数的原话；需求没写个数就放 1 块"
SUPPLY_ROWS = "需求没写要几块；电源不够、要自己多放的，一块写一行，每行 count 写 1，各写 why"
MAX_COUNT = 8


@functools.lru_cache(maxsize=1)
def rules():
    with open(os.path.join(HERE, "plan_rules.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def family(types):
    r = rules()
    if set(types) & set(r["mains"]):
        return "mains"
    return "motor" if "half_bridge" in types else "low_voltage"


def defaults(houses, fam):
    """{种类: 参数}：照现有板子。houses = {板名: 设计描述}"""
    out = copy.deepcopy(rules()["defaults"])
    for name in rules()["boards"][fam]:
        for u in blocks.units(houses[name]):
            if u["type"] not in out:
                out[u["type"]] = {
                    k: v for k, v in u["params"].items() if k not in ("pin_map", "required_nets", "mcu_note")
                }
    return out


def _parts(devices, kind, key, now):
    """能换上去的型号：库里同一品类、同一封装的，加上现用的"""
    if not docs.load()[kind]["params"][key].get("is_part"):
        return None
    e = devices.entries.get(now)
    if e is None:
        return [now]
    fp = (e.get("envelope") or {}).get("footprint")
    same = [
        n
        for n, p in devices.entries.items()
        if p.get("category") == e.get("category") and fp and (p.get("envelope") or {}).get("footprint") == fp
    ]
    return sorted({now, *same})


def _external(kind):
    return list(pins.roles()["types"].get(kind, {}).get("external") or [])


def _rails(kind, ports, way, params):
    """这个块供（out）或要（in）哪几路电源：按缺省参数算出网络名；跟着规格走的写“输入电压”。
    从板外端子接进来的算它供的，不算它要的（ADR-0014）"""
    outside = _external(kind)
    where = pins.roles()["types"].get(kind, {}).get("rails") or {}
    out = []
    for k, m in ports.items():
        if m["kind"] == "power" and way == ("out" if k in outside else m["dir"]):
            box, _, key = where.get(k, "").partition(".")
            out.append(k if not box else "输入电压" if box == "spec" else compose.rail(params[key]))
    return out


def _adjustable(kind, params, devices):
    """输出电压能改的电源块：由哪个参数定、芯片最多给多少安。不写明，AI 会以为只有 gives 里那一种（E10 第五份考卷）"""
    where = (pins.roles()["types"].get(kind, {}).get("rails") or {}).get("VOUT", "")
    box, _, key = where.partition(".")
    if box != "params" or key not in rules()["free"].get(kind, []):
        return {}
    return {"gives_set_by": key, "max_out_a": devices.value(params["chip"], "i_out_max")}


def who_gives(problem, cat, fam):
    """“+3V3 没有谁供：……” → 后面接上能供的块和它自己要的电源"""
    m = re.match(r"(\S+) 没有谁供", problem)
    if not m:
        return problem
    r = rules()
    can = [b for b in cat["blocks"] if m[1] in b["gives"] and (fam == "mains" or b["type"] not in r["mains"])]
    if not can:
        return problem
    return "{}。能供它的块：{}".format(
        problem,
        "；".join("{}（{}，要 {}）".format(b["type"], b["name"], "、".join(b["needs"]) or "外部电源") for b in can),
    )


def catalog(houses, devices):
    """交给 AI 的目录：有哪些块、哪些参数能动、现在取多少"""
    r, base = rules(), {}
    for fam in ("low_voltage", "motor", "mains"):
        for t, p in defaults(houses, fam).items():
            base.setdefault(t, p)
    kinds = []
    for t, d in docs.load().items():
        prm = []
        for how in ("asked", "free"):
            for k in r[how].get(t, []):
                m = d["params"][k]
                row = {
                    "key": k,
                    "note": m.get("note", ""),
                    "unit": m.get("unit", ""),
                    "how": how,
                    "now": base[t].get(k),
                }
                if k in r["limits"].get(t, {}):
                    row["min"], row["max"] = r["limits"][t][k]
                if k in r["required"].get(t, {}):  # 缺省值不给 AI 看：看了就当成“没说也行”
                    row["must_be_said"] = True
                    del row["now"]
                opts = _parts(devices, t, k, base[t].get(k))
                prm.append({**row, "choices": opts} if opts else row)
        kinds.append(
            {
                "type": t,
                "name": d["name"],
                "summary": d["summary"],
                "params": prm,
                "gives": _rails(t, d["ports"], "out", base[t]),
                "needs": _rails(t, d["ports"], "in", base[t]),
                **_adjustable(t, base[t], devices),
                **({"external": _external(t)} if _external(t) else {}),
                **({"mains_only": True} if t in r["mains"] else {}),
            }
        )
    spec = [
        {"key": k, "how": how, **{x: m[x] for x in ("name", "unit", "min", "max", "note") if x in m}}
        for how in ("must", "derive", "optional", "board")
        for k, m in r[how].items()
    ]
    return {"spec": spec, "blocks": kinds}


def _has_number(v, quote):
    """引用的话里有没有这个数；认“十二路”这样的中文数"""
    t = _norm(quote)
    if any(float(x) == float(v) for x in re.findall(r"\d+(?:\.\d+)?", t)):
        return True
    for w in re.findall("[一二两三四五六七八九十]+", t):
        if "十" in w:
            a, b = w.split("十", 1)
            n = CN.get(a, 1) * 10 + CN.get(b, 0) if len(a) < 2 and len(b) < 2 else None
        else:
            n = CN[w] if len(w) == 1 else None
        if n == v:
            return True
    return False


def _shape(s):
    """'100u/50V' → '#/#V'：写法和现用的一样才认"""
    return re.sub(r"\d+(?:\.\d+)?[pnumkM]?(?![A-Za-z]{2})", "#", s)


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _same_kind(v, now, options):
    """参数值像不像样 → 问题或 None。够不够用由计算器判，这里只挡明显不对的"""
    if options is not None:
        return None if v in options else "库里没有这个型号可换，能选的是 {}".format("、".join(map(str, options)))
    if _number(now):
        if not _number(v) or not v > 0:
            return "应是大于 0 的数"
        return None if now / 100 <= v <= now * 100 else "和现有板子的 {:g} 差了两个数量级以上".format(now)
    if isinstance(now, list):
        if not (
            isinstance(v, list)
            and 1 <= len(v) <= 32
            and len(set(map(str, v))) == len(v)
            and all(re.fullmatch(r"[A-Z0-9]{1,6}", str(x)) for x in v)
        ):
            return "应是 1–32 个不重复的路名（大写字母或数字）"
        return None
    if not isinstance(v, str) or _shape(v) != _shape(str(now)):
        return "写法应和现用的“{}”一样".format(now)
    return None


class _Check:
    def __init__(self, requirement, houses, devices):
        self.req, self.houses, self.dev = requirement, houses, devices
        self.bad = []

    def no(self, where, key, value, why):
        self.bad.append({"where": where, "key": key, "value": value, "reason": why})

    def quoted(self, e, where, key, value=None):
        """引用在不在原文里、含不含这个数"""
        q = e.get("quote")
        if not isinstance(q, str) or not _norm(q) or _norm(q) not in _norm(self.req):
            self.no(where, key, value, "引用的话不在需求里")
        elif value is not None and not _has_number(value, q):
            self.no(where, key, value, "引用的话里没有这个数")
        else:
            return True
        return False


def _rows(x, name, chk):
    v = x.get(name)
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(e, dict) for e in v):
        chk.no("回答", name, None, "应是一列条目")
        return []
    return v


def _spec(ans, chk):
    """→ ({规格: 值}, {板宽/板高: 值}, 来源)"""
    r = rules()
    meta = {**r["optional"], **r["derive"], **r["must"]}
    spec, board, src = {}, {}, {}
    for e in _rows(ans, "spec", chk):
        k, v = e.get("key"), e.get("value")
        m = meta.get(k) or r["board"].get(k)
        if m is None:
            chk.no("规格", k, v, "不认识的规格，或者这一项不由 AI 定")
        elif v is None:
            continue
        elif not _number(v) or not m["min"] <= v <= m["max"]:
            chk.no("规格", k, v, "超出现在支持的范围 {:g}–{:g} {}".format(m["min"], m["max"], m["unit"]))
        elif chk.quoted(e, "规格", k, v):
            (board if k in r["board"] else spec)[k] = float(v)
            src[k] = {"source": "requirement", "quote": e["quote"]}
    return spec, board, src


def _blocks(ans, chk):
    """→ ([{type, count, params}], 来源)"""
    r, known, out, src = rules(), docs.load(), [], {}
    for e in _rows(ans, "blocks", chk):
        t, n = e.get("type"), e.get("count", 1)
        if t not in known:
            chk.no("功能块", t, None, "没有这种功能块")
            continue
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MAX_COUNT:
            chk.no("功能块", t, n, "个数应是 1–{}".format(MAX_COUNT))
            continue
        if n > 1 and not e.get("quote"):
            more = "v_out" in r["free"].get(t, [])  # 降压块可以多放；半桥这类一块就管三相，不能劝它多放
            chk.no("功能块", t, n, SUPPLY_ROWS if more else COUNT_QUOTE)
            continue
        if t not in r["support"] or n > 1:
            if not chk.quoted(e, "功能块", t, n if n > 1 else None):
                continue
        elif not str(e.get("why") or e.get("quote") or "").strip():
            chk.no("功能块", t, None, "没写为什么要它")
            continue
        why = {"quote": e["quote"]} if e.get("quote") else {"why": e.get("why")}
        out.append({"type": t, "count": n, "params": {}, "entry": e, "src": {None: why}})
    fam = family([q["type"] for q in out])
    base = defaults(chk.houses, fam)
    for q in out:
        t, now = q["type"], base[q["type"]]
        for e in _rows(q.pop("entry"), "params", chk):
            k, v = e.get("key"), e.get("value")
            asked, free = k in r["asked"].get(t, []), k in r["free"].get(t, [])
            if not (asked or free):
                chk.no(t, k, v, "这个参数不由 AI 改")
                continue
            lo, hi = r["limits"].get(t, {}).get(k, (None, None))
            why = _same_kind(v, now.get(k), _parts(chk.dev, t, k, now.get(k)))
            if not why and lo is not None and not lo <= v <= hi:
                why = "超出现在支持的范围 {:g}–{:g}".format(lo, hi)
            if why:
                chk.no(t, k, v, why)
            elif asked or e.get("quote"):
                if not chk.quoted(e, t, k, len(v) if isinstance(v, list) else v if _number(v) else None):
                    continue
                q["src"][k] = {"source": "requirement", "quote": e["quote"]}
            elif not str(e.get("why") or "").strip():
                chk.no(t, k, v, "改了参数要写为什么")
                continue
            else:
                q["src"][k] = {"source": "ai", "why": e["why"]}
            if not why:
                q["params"][k] = [str(x) for x in v] if isinstance(v, list) else v
    lines = {}
    for q in out:  # 同一种写了几条（三路降压各写各的）：出处按板上的单元名记
        lines.setdefault(q["type"], []).append(q)
    for t, qs in lines.items():
        n = 0
        if sum(q["count"] for q in qs) > MAX_COUNT:
            chk.no("功能块", t, sum(q["count"] for q in qs), "同一种最多放 {} 块".format(MAX_COUNT))
        for q in qs:
            who = t if len(qs) == 1 else "{}_{}".format(t, n + 1)
            n += q["count"]
            src.update({who if k is None else "{}.{}".format(who, k): v for k, v in q.pop("src").items()})
    return out, base, fam, src


def _feed(picks, spec, asked_i_in, filled):
    """有电源输出的板子：降压、稳压、进线各要供多少，照下游加出来（ADR-0018）。需求写明了的取大的那个"""
    units = [u for u, _ in compose._units(picks)]
    if not any(u["type"] == "dc_output" for u in units):
        return
    for u in units:
        rails = pins.roles()["types"][u["type"]].get("rails") or {}
        u["ports"] = {port: compose.rail(compose._look(path, spec, u["params"])) for port, path in rails.items()}
    for _ in units:  # 一级一级往上，级数不会比块多
        now = {r["id"]: r for r in supply.chains(units, spec)}
        for q, u in zip(picks, units, strict=True):
            if u["type"] in ("buck", "ldo") and not now[u["id"]]["blind"]:
                u["params"]["i_out_a"] = max(q["asked"].get("i_out_a", 0), supply.up(now[u["id"]]["need"]))
    for q, u in zip(picks, units, strict=True):
        if u["type"] in ("buck", "ldo") and q["asked"].get("i_out_a") != u["params"]["i_out_a"]:
            q["params"]["i_out_a"] = u["params"]["i_out_a"]
            row = {"key": u["id"] + ".i_out_a", "value": u["params"]["i_out_a"], "why": "这一路下游加起来"}
            filled.append(row)
    rows = [r for r in supply.chains(units, spec) if any(u["id"] == r["id"] and u["type"] == "dc_input" for u in units)]
    if rows and not asked_i_in and not rows[0]["blind"]:
        spec["i_in_a"] = supply.up(rows[0]["need"])
        for f in filled:
            if f["key"] == "i_in_a":
                say = "各路输出折算到输入加起来，降压效率取 {:g}"
                f.update(value=spec["i_in_a"], why=say.format(supply.EFFICIENCY))


def _conflicts(ans, chk):
    """需求里对不上的两句话：两句都要是原话、不是同一句，并写明要人定什么"""
    out = []
    for e in _rows(ans, "conflicts", chk):
        what, qs = str(e.get("what") or "").strip(), e.get("quotes")
        if not isinstance(qs, list) or len({_norm(q) for q in qs if isinstance(q, str)}) < 2:
            chk.no("矛盾", what, None, "要引用需求里对不上的两句话")
        elif all([chk.quoted({"quote": q}, "矛盾", what) for q in qs]):
            if what and str(e.get("ask") or "").strip():
                out.append({"what": what[:60], "quotes": qs[:4], "ask": str(e["ask"]).strip()[:300]})
            else:
                chk.no("矛盾", what, None, "没写哪里对不上，或没写要人定什么")
    return out


def _refused(kind, quote):
    """原话有没有说不要这种块：否定和它的名字要在同一个分句里。“不要以太网，通信用 RS-485”不算不要 RS-485"""
    r = rules()
    return any(
        _said(r["words"][kind], _norm(s)) and _said(r["refuse"], s.lower())
        for s in re.split(r"[，。；！？,;!?\n]|\.\s", quote)
    )


def _said(patterns, text):
    return next((m.group(0) for p in patterns for m in [re.search(p, text)] if m), None)


def check(ans, requirement, houses, devices, before=None):
    """核对一次回答。before = 上一轮已经认下的需求规格，不许改。
    → 字典：status 是 ok / rejected / ask / cannot 之一；其余见下面 rep"""
    r, chk = rules(), _Check(requirement, houses, devices)
    rep = {
        "status": "rejected",
        "spec": {},
        "picks": [],
        "board": {},
        "sources": {},
        "filled": [],
        "rejected": chk.bad,
        "missing": [],
        "cannot": [],
        "conflicts": [],
        "questions": [],
        "family": None,
    }
    if not isinstance(ans, dict):
        chk.no("回答", "", None, "不是 JSON 对象")
        return rep
    text = _norm(requirement)
    skipped, dropped = set(), []
    for e in _rows(ans, "skipped", chk):
        if chk.quoted(e, "不做的", e.get("type")) and str(e.get("why") or "").strip():
            named = _said(r["words"].get(e.get("type"), []), text)
            if not named or _refused(e["type"], e["quote"]):
                skipped.add(e.get("type"))
                dropped.append(_norm(e["quote"]))
            else:  # 需求点了名，又没说不要（ADR-0015）
                chk.no("不做的", e["type"], None, "引用的话没说不要它：放上这种块；拿不准就写进 conflicts 让人定")
    for what, ps in r["cannot"].items():
        hit = _said(ps, functools.reduce(lambda t, p: re.sub(p, "；", t), r["outside"].get(what, []), text))
        if hit and what not in skipped:
            rep["cannot"].append({"what": what, "quote": hit})
    for e in _rows(ans, "unsupported", chk):
        if chk.quoted(e, "做不了的", e.get("what")) and e["what"] not in [c["what"] for c in rep["cannot"]]:
            if any(_said(ps, _norm(e["quote"])) for ps in r["words"].values()):
                chk.no("做不了的", e["what"], None, "这一项有功能块能做")
            else:
                rep["cannot"].append({"what": str(e["what"])[:60], "quote": e["quote"]})
    rep["questions"] = [str(q)[:300] for q in ans.get("questions") or [] if isinstance(q, str)][:20]
    rep["conflicts"] = _conflicts(ans, chk)
    spec, board, src = _spec(ans, chk)
    picks, base, fam, src2 = _blocks(ans, chk)
    rep["sources"], rep["family"] = {**src, **src2}, fam
    if rep["cannot"]:
        rep["status"] = "cannot"
        return rep
    if rep["conflicts"]:  # 自己挑一个往下做不算数，先停下来问（ADR-0013）
        rep["status"] = "ask"
        return rep
    types = {q["type"] for q in picks}
    for t, ps in r["words"].items():
        both = r["either"].get(t)
        if both and both["other"] in types:  # “三路输出”说的是电源输出，不算点名数字输出
            ps = [p for p in ps if p not in both["words"]]
        hit = _said(ps, text)
        if hit and t not in types | skipped and not any(b["where"] == "不做的" and b["key"] == t for b in chk.bad):
            chk.no("功能块", t, None, "需求里提到“{}”，没放这种块，也没说为什么不做".format(hit))
    if "dc_output" in types and "mcu_core" not in types:  # 有主控的板子，“四路输出”可能说的是数字输出（ADR-0021）
        left = functools.reduce(lambda t, q: t.replace(q, "；"), dropped, text)  # 说了不要的那几路不算
        for why in outputs.missing(left, [q for q in picks if q["type"] == "dc_output"]):
            chk.no("功能块", "dc_output", None, why)
    for k, v in (before or {}).items():
        if spec.get(k) != v:
            chk.no("规格", k, spec.get(k), "上一轮从需求里读到的是 {:g}，不许改".format(v))
    need = {k for t in types for k in docs.load()[t]["spec"]}
    if "dc_output" in types:  # 板温要用；别的板子有稳压器，本来就要
        need.add("ambient_c")
    miss = [
        k for k, m in r["must"].items() if k in need and k not in spec and ("only" not in m or types & set(m["only"]))
    ]
    if fam == "mains":
        miss = [k for k in miss if k != "bus_voltage_v"]  # 校正后的母线电压是设计定的，不是需求给的
    lack = {(t, k): m for t, ms in r["required"].items() for k, m in ms.items()}
    lack = [m for (t, k), m in lack.items() if any(q["type"] == t and k not in q["params"] for q in picks)]
    for q in picks:  # 降压的输出要比输入低出一截
        top = r["buck_ratio"] * spec.get("vin_v", spec.get("bus_voltage_v", 0))
        if q["type"] == "buck" and top and q["params"].get("v_out", 0) > top:
            chk.no("buck", "v_out", q["params"]["v_out"], "降压只能往低里变，这块板最多到 {:.3g} V".format(top))
    if (miss or lack) and not chk.bad:
        rep["status"] = "ask"
        named = [{"key": k, **{x: r["must"][k][x] for x in ("name", "unit")}} for k in miss]
        rep["missing"] = [{"key": "dc_output", **m} for m in lack] + named
        return rep
    if chk.bad or not picks:
        if not picks and not chk.bad:
            if rep["questions"] and before is None:  # 一上来就只有问题：直接转给人，不白花一轮
                rep["status"] = "ask"
                return rep
            chk.no("功能块", "", None, "一种功能块都没选")
        return rep
    rep["spec"] = _fill(spec, need, fam, houses, rep["filled"])
    size = [board.get(k, m["default"]) for k, m in r["board"].items()]
    rep["board"] = {"outline_mm": [float(x) for x in size], "layers": 4}
    rep["picks"] = [
        {"type": q["type"], "params": {**copy.deepcopy(base[q["type"]]), **q["params"]}, "asked": q["params"]}
        for q in picks
        for _ in range(q["count"])
    ]
    _feed(rep["picks"], rep["spec"], "i_in_a" in spec, rep["filled"])
    for q in rep["picks"]:
        del q["asked"]
    rep["asked_spec"] = spec
    rep["status"] = "ok"
    return rep


def _fill(spec, need, fam, houses, filled):
    """需求没给的规格：先按规则推，再照现有板子"""
    r = rules()
    out = {"example_values": True, "target_factory": None, "acceptance_class": None, **spec}
    for k, m in r["derive"].items():
        if k in need and k not in out:
            out[k] = round(out[m["from"]] * m["times"], 3)
            filled.append(
                {
                    "key": k,
                    "value": out[k],
                    "why": "{} 的 {:g} 倍：{}".format(
                        {**r["must"], **r["optional"]}[m["from"]]["name"], m["times"], m["why"]
                    ),
                }
            )
    for name in r["boards"][fam]:
        for k in sorted(need - set(out)):
            if k in houses[name]["spec"]:
                out[k] = copy.deepcopy(houses[name]["spec"][k])
                filled.append({"key": k, "value": out[k], "why": "照 {} 的示例值".format(name)})
    out["derating"] = {}
    for name in reversed(r["boards"][fam]):
        out["derating"].update(houses[name]["spec"]["derating"])
    return out
