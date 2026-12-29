# -*- coding: utf-8 -*-
"""工具的本体（不依赖 MCP 库，测试直接调）。外部 AI 只能交需求和单子；核对、拼块、检查、摆放都由程序做。

没有“确认”这个工具：确认是人的事，AI 客户端不能替人点头。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import yaml

from wqeda import blocks, parts
from wqeda.ai import loop
from wqeda.library import select

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORM = {
    "spec": [{"key": "规格名", "value": 24, "quote": "需求里的原话，要含这个数"}],
    "blocks": [
        {
            "type": "块的种类",
            "count": 1,
            "quote": "需求里的原话；配套的块改写 why",
            "params": [{"key": "参数名", "value": "新值", "why": "为什么改；how 是 asked 的要给 quote"}],
        }
    ],
    "skipped": [{"type": "提到但说了不要的", "quote": "原话", "why": "为什么"}],
    "unsupported": [{"what": "没有块能做的", "quote": "原话"}],
    "conflicts": [{"what": "哪里自相矛盾", "quotes": ["一句原话", "和它对不上的另一句原话"], "ask": "要人定什么"}],
    "questions": ["要问人的"],
}


class ToolInputError(ValueError):
    pass


class Desk:
    """一个工作台：几次设计各有编号，产物放在 work 文件夹里"""

    def __init__(self, work):
        self.work, self.jobs = os.path.abspath(work), {}
        self._houses = self._devices = None

    def _load(self):
        if self._houses is None:
            self._houses, self._devices = loop.load_houses(ROOT), parts.Devices.load()
        return self._houses, self._devices

    def _job(self, design_id):
        if design_id not in self.jobs:
            raise ToolInputError("没有这次设计：{}；先用 start_design".format(design_id))
        return self.jobs[design_id]

    def _ready(self, design_id):
        rec = self._job(design_id).rec
        if rec["status"] != "ready":
            raise ToolInputError(
                "这次设计还不能用：{}".format(
                    loop.WORDS[rec["status"]] if self._job(design_id).over else "还没改到合格"
                )
            )
        return rec

    def start_design(self, requirement, name, client):
        if not requirement.strip() or len(requirement) > 5000:
            raise ToolInputError("需求应是 1–5000 字的一段话")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,30}", name):
            raise ToolInputError("名字用字母开头的字母、数字、短横，31 个以内")
        if name.lower() in self.jobs:
            raise ToolInputError("{} 已经有了，换个名字".format(name))
        houses, devices = self._load()
        s = loop.Session(requirement, houses, devices, name.upper(), by="MCP 客户端 {}".format(client[:60]))
        self.jobs[name.lower()] = s
        return {"design_id": name.lower(), "rounds_left": s.left, "answer_form": FORM, "catalog": s.catalog}

    def submit_answer(self, design_id, answer):
        s = self._job(design_id)
        if s.over:
            raise ToolInputError("这次设计已经结束：{}；要重来就另起一个".format(loop.WORDS[s.rec["status"]]))
        row = s.submit(answer)
        return {
            "status": s.rec["status"] if s.over else "again",
            "meaning": loop.WORDS[s.rec["status"]] if s.over else "按下面的问题改了再交",
            "rounds_left": 0 if s.over else s.left,
            **{k: row[k] for k in ("rejected", "problems", "fails", "count")},
            **{k: s.rec[k] for k in ("missing", "cannot", "filled")},
        }

    def list_candidates(self, design_id, unit, param):
        doc = self._job(design_id).rec["design"]
        if doc is None:
            raise ToolInputError("还没有拼成的设计，没法试型号")
        try:
            res = select.candidates(doc, unit, param, self._load()[1])
        except ValueError as e:
            raise ToolInputError(str(e)) from e
        return {k: res[k] for k in ("unit", "param", "current")} | {
            "rows": [{k: r.get(k) for k in ("part", "maker", "group", "package", "why")} for r in res["rows"]]
        }

    def get_summary(self, design_id):
        return loop.summary(self._job(design_id).rec)

    def get_design(self, design_id):
        rec = self._ready(design_id)
        path = os.path.join(self.work, design_id, "design.yaml")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return f.read()
        return "# AI 起草，未经硬件验证，不能直接投产。板子层还没做（make_board）。\n" + yaml.safe_dump(
            rec["design"], allow_unicode=True, sort_keys=False, width=200
        )

    def make_board(self, design_id, lang="zh"):
        """摆放、布线、出图、检查。几分钟；要装 KiCad 9 和 Freerouting"""
        rec = self._ready(design_id)
        out = os.path.join(self.work, design_id)
        os.makedirs(out, exist_ok=True)
        drc = os.path.join(out, "out", "drc.json")
        if os.path.exists(drc):  # 上一回的结果不能当成这一回的
            os.remove(drc)
        path = os.path.join(out, "record.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")
        py = os.environ.get("WQEDA_KICAD_PYTHON") or sys.executable
        tool = os.path.join(ROOT, "designs", "tools", "ai_design.py")
        r = subprocess.run(
            [py, tool, "--record", path, "--out", out, "--route"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            # 英文 Windows 默认编码写不了中文
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "WQ_LANG": lang},
            timeout=1800,
        )
        if not os.path.exists(drc):
            say = [ln for ln in r.stdout.splitlines() if "摆不下" in ln or "只到原理图" in ln]
            return {"ok": False, "why": say[0] if say else (r.stdout + r.stderr)[-1500:], "folder": out}
        with open(drc, encoding="utf-8") as f:
            d = json.load(f)
        clean = d["errors"] == 0 and d["unconnected"] == 0
        if r.returncode and clean:  # 规则检查过了，别的没过（比如网表核对）
            return {"ok": False, "why": (r.stdout + r.stderr)[-1500:], "folder": out}
        why = "没布通：错误 {}、未连接 {}。再出一遍也一样，把板子改大或减少路数再来"
        return {
            "ok": clean,
            **({} if clean else {"why": why.format(d["errors"], d["unconnected"])}),
            "folder": out,
            "kicad": {k: d[k] for k in ("errors", "unconnected", "warnings")},
            "notice": "AI 起草，未经硬件验证，不能直接投产；要人确认",
        }

    def explain_block(self, kind):
        from wqeda.blocks import docs

        if kind not in docs.load():
            raise ToolInputError("没有这种功能块：{}；有的是 {}".format(kind, "、".join(sorted(docs.load()))))
        d = docs.load()[kind]
        return {"name": blocks.NAMES[kind][0], **{k: d[k] for k in ("summary", "ports", "params", "spec")}}
