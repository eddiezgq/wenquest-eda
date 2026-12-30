# -*- coding: utf-8 -*-
"""真模型考试（E5 第 4 步）：E4 的六条需求，每条跑几遍，成绩照实写。

    python desktop/exam.py --who claude --times 3 --budget 10 --out 文件夹

密钥从环境变量读。花到上限就停，没跑完的写明没跑。只看电路这一层；布线是确定性的，不用真模型再考。"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "desktop"), ROOT]

import yaml  # noqa: E402
from wq_desktop import ai  # noqa: E402

from wqeda import parts  # noqa: E402
from wqeda.ai import loop, plan  # noqa: E402


def kinds(rec):
    return sorted(u["type"] for b in rec["design"]["blocks"] for u in b["units"]) if rec["design"] else None


def outputs(rec):
    """电源板每一路输出的 [电压, 电流]，从低到高"""
    us = [u for b in (rec["design"] or {"blocks": []})["blocks"] for u in b["units"] if u["type"] == "dc_output"]
    return sorted([float(u["params"][k]) for k in ("v_out", "i_out_a")] for u in us)


def exam(model, times, houses, devices, cases):
    """→ (每一遍的成绩, {哪一遍: 记录})"""
    rows, recs = [], {}
    for c in cases:
        left = iter(c["answers"])
        std = kinds(loop.run(c["requirement"], lambda *_, left=left: next(left), houses, devices))
        for n in range(1, times + 1):
            row = {"case": c["key"], "n": n, "want": c["want"], "got": None, "ok": False,
                   "same_blocks": None, "rounds": 0,
                   "rejected": [], "usd": 0.0, "error": None}  # fmt: skip
            rows.append(row)
            before = model.spent
            try:
                rec = loop.run(c["requirement"], model, houses, devices, "{}-{}".format(c["key"].upper(), n))
            except ai.OverBudget as e:
                row["error"] = "没跑完：{}".format(e)
                row["usd"] = round(model.spent - before, 4)
                return rows, recs
            except ai.AiError as e:
                row["error"] = str(e)
                continue
            finally:
                row["usd"] = round(model.spent - before, 4)
            rec["by"] = model.by()
            recs["{}-{}".format(c["key"], n)] = rec
            row.update(got=rec["status"], ok=rec["status"] == c["want"], rounds=len(rec["rounds"]))
            if rec["design"] and std is not None:  # 点名的块少了，结局对也不算对（ADR-0015）
                row["lost"] = sorted((set(std) & set(plan.rules()["words"])) - set(kinds(rec)))
                row["ok"] = row["ok"] and not row["lost"]
            if rec["design"] and "outputs" in c:  # 电源板：少一路、数不对都不算对（E10）
                want = sorted([float(v), float(i)] for v, i in c["outputs"])
                if outputs(rec) != want:
                    row["ok"], row["outputs"] = False, outputs(rec)
            row["same_blocks"] = None if std is None or not rec["design"] else kinds(rec) == std
            row["rejected"] = [
                "{} {}：{}".format(x["where"], x["key"], x["reason"]) for r in rec["rounds"] for x in r["rejected"]
            ]
    return rows, recs


def text(rows, model, total):
    done = [r for r in rows if r["got"]]
    ok = sum(r["ok"] for r in done)
    L = ["# 真模型考试：{}".format(model.by()), "",
         "应跑 {} 遍，跑完 {} 遍，结局对的 {} 遍。花了 {:.2f} 美元。".format(total, len(done), ok, model.spent), "",
         "| 需求 | 第几遍 | 应当 | 实际 | 对不对 | 和录好的选块一样 | 几轮 | 退回几处 | 美元 |",
         "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    yes = {True: "是", False: "否", None: "—"}
    for r in rows:
        L.append("| {} | {} | {} | {} | {} | {} | {} | {} | {:.3f} |".format(
            r["case"], r["n"], loop.WORDS[r["want"]], loop.WORDS.get(r["got"], r["error"]), yes[r["ok"]],
            yes[r["same_blocks"]],
            r["rounds"], len(r["rejected"]), r["usd"]))  # fmt: skip
    why = {}
    for r in rows:
        for x in r["rejected"]:
            why[x] = why.get(x, 0) + 1
    lost = ["- {} 第 {} 遍：{}".format(r["case"], r["n"], "、".join(r["lost"])) for r in rows if r.get("lost")]
    if lost:
        L += ["", "## 需求点了名、却没放上的块", "", *lost]
    wrong = ["- {} 第 {} 遍：放的是 {}".format(r["case"], r["n"], r["outputs"]) for r in rows if "outputs" in r]
    if wrong:
        L += ["", "## 输出的路数、电压、电流和需求对不上", "", *wrong]
    if why:
        L += ["", "## 程序退回了什么", ""] + [
            "- {} 次：{}".format(n, x) for x, n in sorted(why.items(), key=lambda t: -t[1])
        ]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--who", choices=[*ai.MODELS, "deepseek-flash"], required=True)
    ap.add_argument("--times", type=int, default=3)
    ap.add_argument("--budget", type=float, default=10.0)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--paper",
        choices=("cases", "exam2", "exam3", "exam4", "exam5", "exam6"),
        default="cases",
        help="cases 出题时用过的六条；exam2 十二条、exam3、exam4 各六条；exam5、exam6 电源板各三条",
    )
    a = ap.parse_args()
    if not 0 < a.budget <= 10:
        raise SystemExit("上限最多 10 美元（Eddie 2026-12-25 定）")
    with open(os.path.join(ROOT, "examples", "ai-design", a.paper + ".yaml"), encoding="utf-8") as f:
        cases = yaml.safe_load(f)["cases"]
    if a.who == "deepseek-flash":
        a.who, ai.MODELS["deepseek"] = "deepseek", ai.DEEPSEEK_FLASH
    model = ai.Model(ai.Keys(os.path.join(a.out, "没有")), only=a.who, budget_usd=a.budget)
    rows, recs = exam(model, a.times, loop.load_houses(ROOT), parts.Devices.load(), cases)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "成绩.md"), "w", encoding="utf-8") as f:
        f.write(text(rows, model, a.times * len(cases)))
    with open(os.path.join(a.out, "记录.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "calls": model.calls, "records": recs}, f, ensure_ascii=False, indent=1)
    print(text(rows, model, a.times * len(cases)))
    return 0 if any(r["got"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
