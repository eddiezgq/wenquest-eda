# -*- coding: utf-8 -*-
"""自主设计的流程（E4 第 3 步）：需求 → AI 出单子 → 核对 → 拼块 → 计算和接线检查 → 不合格的交回去改，最多三轮。

模型从外面传进来：model(需求, 目录, 反馈) → 回答。只有四种结局：
    ready 没有不通过，等人确认；ask 缺关键数，等人答；cannot 有做不了的；stuck 三轮改不到合格。
每轮都记下来，replay() 照记录重放，结果必须一样。"""

from __future__ import annotations

import copy
import os

from .. import blocks, compose
from ..checks import netlist
from ..schema import design
from . import plan

ROUNDS = 3
FORMAT = "wqeda.plan-run/1.0"
HOUSES = ("mc-comm", "drv-joint", "ctrl-ls")
WORDS = {
    "ready": "没有不通过，等你确认",
    "ask": "停下来，等你回答",
    "cannot": "停下来，有做不了的",
    "stuck": "三轮没改到合格",
}


def load_houses(root):
    return {n: design.load_design(os.path.join(root, "designs", n, "design.yaml")) for n in HOUSES}


def evaluate(doc, devices):
    """→ (各结论条数, 不通过的清单)。清单里写明这个单元 AI 能动哪些参数"""
    free, count, fails = plan.rules()["free"], {"pass": 0, "fail": 0, "unknown": 0, "pending": 0}, []
    for u in blocks.calculate(doc, devices, design.all_parts(doc)):
        for ch in u["checks"]:
            count[ch["status"]] += 1
            if ch["status"] == "fail":
                fails.append(
                    {
                        "id": "{}.{}".format(u["id"], ch["key"]),
                        "type": u["type"],
                        "can_change": free.get(u["type"], []),
                        **{k: ch[k] for k in ("name", "need", "have", "unit", "rule", "note")},
                    }
                )
    for ch in netlist.run(doc, design.expand(doc)):
        count[ch["status"]] += 1
        if ch["status"] == "fail":
            fails.append({"id": ch["key"], "type": "", "can_change": [], "name": ch["name"], "note": ch["detail"]})
    return count, fails


def _build(name, requirement, rep):
    notice = "AI 起草，未经硬件验证，不能直接投产。规格和选块由 AI 提出、程序核对，等人确认。"
    doc = compose.compose(name, rep["spec"], rep["picks"], rep["board"], notice)
    doc["title"] = "AI 起草（待确认）：" + requirement.strip().replace("\n", " ")[:60]
    return doc


class Session:
    """一次设计：先有需求，再一轮一轮交回答。需求定了不能换；到了结局就不再收"""

    def __init__(self, requirement, houses, devices, name="AI-DRAFT", rounds=ROUNDS, by="没写"):
        self.houses, self.devices, self.left = houses, devices, rounds
        self.catalog, self.feedback, self.before = plan.catalog(houses, devices), None, None
        self.rec = {
            "format": FORMAT,
            "requirement": requirement,
            "by": by,
            "name": name,
            "status": "stuck",
            "rounds": [],
            "design": None,
            "count": None,
        }

    @property
    def over(self):
        return self.left <= 0 or self.rec["status"] != "stuck"

    def submit(self, answer):
        """交一轮回答；→ 这一轮的结果"""
        if self.over:
            raise ValueError("这次设计已经结束：{}".format(WORDS[self.rec["status"]]))
        self.left -= 1
        rec, ans = self.rec, copy.deepcopy(answer)
        rep = plan.check(ans, rec["requirement"], self.houses, self.devices, self.before)
        row = {
            "answer": ans,
            "status": rep["status"],
            "rejected": rep["rejected"],
            "problems": [],
            "fails": [],
            "count": None,
        }
        rec["rounds"].append(row)
        rec.update({k: rep[k] for k in ("sources", "filled", "missing", "cannot", "questions", "family")})
        if rep["conflicts"]:  # 没有就不写：旧记录重放一字不差
            rec["conflicts"] = rep["conflicts"]
        if rep["status"] in ("ask", "cannot"):
            rec["status"] = rep["status"]
            return row
        if rep["status"] == "ok":
            self.before = rep["asked_spec"]
            try:
                doc = _build(rec["name"], rec["requirement"], rep)
                row["problems"] = design.validate_design(doc)
            except compose.ComposeError as e:
                row["problems"] = [plan.who_gives(p, self.catalog, rep["family"]) for p in e.problems]
            if not row["problems"]:
                row["count"], row["fails"] = evaluate(doc, self.devices)
                rec["design"], rec["count"] = doc, row["count"]
                if not row["fails"]:
                    rec["status"] = "ready"
        self.feedback = {"previous": ans, **{k: row[k] for k in ("rejected", "problems", "fails")}}
        return row


def run(requirement, model, houses, devices, name="AI-DRAFT", rounds=ROUNDS, by="没写"):
    """→ 记录 {format, requirement, by, name, status, rounds: [...], design, count}"""
    s = Session(requirement, houses, devices, name, rounds, by)
    while not s.over:
        s.submit(model(requirement, copy.deepcopy(s.catalog), copy.deepcopy(s.feedback)))
    return s.rec


def replay(rec, houses, devices):
    """照记录里的回答重放；→ 新记录（和原来的应当一字不差）"""
    answers = iter([r["answer"] for r in rec["rounds"]])
    return run(
        rec["requirement"],
        lambda *_: next(answers),
        houses,
        devices,
        rec["name"],
        max(ROUNDS, len(rec["rounds"])),
        rec["by"],
    )


def summary(rec):
    """给人看的一页"""
    L = [
        "# {}：{}".format(rec["name"], WORDS[rec["status"]]),
        "",
        "> " + rec["requirement"].strip().replace("\n", "\n> "),
        "",
    ]
    L += ["AI 起草，未经硬件验证。回答来自：{}。用了 {} 轮。".format(rec["by"], len(rec["rounds"])), ""]
    if rec["cannot"]:
        L += (
            ["## 做不了的", ""] + ["- {}（需求里写了“{}”）".format(c["what"], c["quote"]) for c in rec["cannot"]] + [""]
        )
    if rec.get("conflicts"):
        L += ["## 需求对不上，先定下来", ""]
        L += [
            "- {}（{}）：{}".format(c["what"], "；".join("“" + q + "”" for q in c["quotes"]), c["ask"])
            for c in rec["conflicts"]
        ]
        L += [""]
    if rec["missing"]:
        L += ["## 要你回答", ""] + ["- {}是多少（{}）？".format(m["name"], m["unit"]) for m in rec["missing"]] + [""]
    if rec["questions"]:
        L += ["## AI 想问的", ""] + ["- " + q for q in rec["questions"]] + [""]
    if rec["design"]:
        L += ["## 用了哪些功能块", ""]
        L += [
            "- {}：{}".format(u["id"], blocks.NAMES[u["type"]][0]) for b in rec["design"]["blocks"] for u in b["units"]
        ]
        n = rec["count"]
        L += ["", "检查：通过 {pass}、不通过 {fail}、待核对 {pending}、未知 {unknown}。".format(**n), ""]
    if rec["filled"]:
        L += (
            ["## 需求没说、程序补的数", ""]
            + [
                "- {} = {}：{}".format(f["key"], f["value"], f["why"])
                for f in rec["filled"]
                if not isinstance(f["value"], dict)
            ]
            + [""]
        )
    for i, r in enumerate(rec["rounds"], 1):
        if r["rejected"] or r["problems"] or r["fails"]:
            L += ["## 第 {} 轮哪里不行".format(i), ""]
            L += ["- 退回 {} {} = {}：{}".format(x["where"], x["key"], x["value"], x["reason"]) for x in r["rejected"]]
            L += ["- 拼不成：" + p for p in r["problems"]]
            L += [
                "- 不通过 {}：要 {}，有 {} {}".format(f["name"], f.get("need"), f.get("have"), f.get("unit", ""))
                for f in r["fails"]
            ] + [""]
    return "\n".join(L).rstrip() + "\n"
