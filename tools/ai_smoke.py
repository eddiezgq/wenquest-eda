# -*- coding: utf-8 -*-
"""每晚一次真 AI 冒烟（自我维护第 1 期）：走产品自己的 AI 代码，最多两次调用。

    ANTHROPIC_API_KEY=… python tools/ai_smoke.py

抓得住：接口改了、模型下架、密钥失效、回答格式不再被接受、简单需求出不了设计。抓不住：难题答得好不好（那是考试的事）。

由 freecad-ai-parts 的 “AI smoke (products)” 每晚检出本仓库来跑，本仓库的 CI 不跑它。
最后一行打印 AI_USAGE，成功退出 0。"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "desktop"), ROOT]
REQUIREMENT = "24 V 供电的输入输出板，4 路数字输入，2 路数字输出，每路 0.5 A，RS-485 通信。"
CALLS, BUDGET_USD = 2, 0.5


def usage(calls, usd):
    print("AI_USAGE " + json.dumps({"product": "wenquest-eda", "calls": calls, "usd": round(usd, 5)}), flush=True)


def smoke(model):
    """→ 出错的话；没问题是空串"""
    from wq_desktop import ai

    from wqeda import parts
    from wqeda.ai import loop

    try:
        rec = loop.run(REQUIREMENT, model, loop.load_houses(ROOT), parts.Devices.load(), "AI-SMOKE", rounds=CALLS)
    except ai.AiError as e:
        return "AI 没调通：{}".format(e)
    if rec["status"] != "ready":
        why = [x["reason"] for r in rec["rounds"] for x in r["rejected"]] + [
            p for r in rec["rounds"] for p in r["problems"]
        ]
        return "简单需求没出设计：{}；{}".format(loop.WORDS[rec["status"]], "；".join(why[:5]) or "没有退回记录")
    print("出了设计：{} 轮，检查 {}".format(len(rec["rounds"]), rec["count"]))
    return ""


def main():
    need = {"yaml": "pyyaml", "numpy": "numpy", "shapely": "shapely"}
    lost = [p for m, p in need.items() if importlib.util.find_spec(m) is None]
    if lost:  # 跑它的工作流只有光板 Python
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", *lost], check=True)
    import tempfile

    from wq_desktop import ai

    with tempfile.TemporaryDirectory() as d:
        keys = ai.Keys(d)
        who = next((w for w in ("claude", "deepseek") if keys.get(w)), None)
        if who is None:
            print("没有 AI 密钥（ANTHROPIC_API_KEY 或 DEEPSEEK_API_KEY）")
            usage(0, 0)
            return 1
        model = ai.Model(keys, only=who, budget_usd=BUDGET_USD)
        bad = smoke(model)
    print(bad or "通过：" + model.by())
    usage(len(model.calls), model.spent)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
