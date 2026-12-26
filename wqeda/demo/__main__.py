# -*- coding: utf-8 -*-
"""从一句需求到工厂（E7），一条命令走完：

    python3 -m wqeda.demo greenhouse --out 文件夹 [--factory WenQuest仓库]

需求 → AI 选块（放录下来的真模型回答，不联网、不花钱）→ 拼电路、摆放、布线 → 检查 → 资料包
→ 虚拟电路板厂：先投一批埋了错的，看问题单指到哪，再投改好的。
结果和 examples/demo/<名字>.yaml 里写的应有结果逐项比，差一项就算没过。要 KiCad 9 和 Freerouting（FREEROUTING_JAR）。
没有 --factory 就只走到资料包。产物都未经硬件验证。"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

import yaml

from .. import parts
from ..ai import loop
from ..mfg import __main__ as mfg
from ..readers import kicad
from ..schema import design as D
from . import factory

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOOK = os.path.join(ROOT, "examples", "demo")


def cases():
    return sorted(f[:-5] for f in os.listdir(BOOK) if f.endswith(".yaml"))


def load(name):
    with open(os.path.join(BOOK, name + ".yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def think(case):
    """放录好的回答，程序照常核对、拼电路"""
    left = iter(case["answers"])
    return loop.run(
        case["requirement"],
        lambda *_: next(left),
        loop.load_houses(ROOT),
        parts.Devices.load(),
        case["name"],
        by=case["by"],
    )


def spoil(doc, wrong):
    """埋一个错：改一个单元的一个参数"""
    u = next(u for b in doc["blocks"] for u in b["units"] if u["id"] == wrong["unit"])
    if wrong["param"] not in u["params"] or u["params"][wrong["param"]] == wrong["value"]:
        raise ValueError("埋不了这个错：{unit}.{param}".format(**wrong))
    u["params"][wrong["param"]] = wrong["value"]
    return doc


def wrong_pack(path, board, wrong, out):
    """按埋了错的设计，由引擎重出一份产品包"""
    os.makedirs(out, exist_ok=True)
    bad = os.path.join(out, "design.yaml")
    with open(bad, "w", encoding="utf-8") as f:
        yaml.safe_dump(spoil(D.load_design(path), wrong), f, allow_unicode=True, sort_keys=False, width=200)
    mfg.write(os.path.join(out, "mfg"), mfg.build(bad, kicad.read(board)), bad)
    return os.path.join(out, "mfg", "产品包.json")


def differ(want, got, at=""):
    """应有结果里写了的才比 → 对不上的地方"""
    if isinstance(want, dict) and isinstance(got, dict):
        return [x for k in want for x in differ(want[k], got.get(k), "{}{}.".format(at, k))]
    return [] if want == got else ["{}：应当是 {}，这次是 {}".format(at.rstrip("."), want, got)]


def run(name, out, repo=None):
    case = load(name)
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    rec = think(case)
    got = {"status": rec["status"]}
    if rec["status"] != "ready":
        return case, got
    record = os.path.join(out, "record.json")
    with open(record, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)
    home = os.path.join(out, name)
    tool = os.path.join(ROOT, "designs", "tools", "ai_design.py")
    subprocess.call([sys.executable, tool, "--record", record, "--out", home, "--route"])
    pcb = os.path.join(home, "kicad", name + ".kicad_pcb")
    if not os.path.isfile(pcb):
        return case, {**got, "board": "没有出来"}
    with open(os.path.join(home, "out", "drc.json"), encoding="utf-8") as f:
        drc = json.load(f)
    sys.path.insert(0, os.path.join(ROOT, "desktop"))
    from wq_desktop.core import Core  # 和面板“导出”走同一段程序

    pack = Core(out).export(pcb)
    got.update(
        kicad={k: drc[k] for k in ("errors", "unconnected")},
        checks=pack["count"],
        making={k: v for k, v in pack["making"].items() if k != "gaps"},
        gaps=pack["making"]["gaps"],
        file=os.path.basename(pack["file"]),
    )
    if repo:
        bad = wrong_pack(os.path.join(home, "design.yaml"), pcb, case["wrong"], os.path.join(out, "埋错"))
        got["factory"] = factory.run(repo, pack["pack"], bad, out)
    return case, got


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m wqeda.demo")
    ap.add_argument("case", choices=cases())
    ap.add_argument("--out", required=True)
    ap.add_argument("--factory", help="WenQuest 仓库的文件夹")
    a = ap.parse_args(argv)
    case, got = run(a.case, a.out, a.factory)
    with open(os.path.join(a.out, "结果.json"), "w", encoding="utf-8") as f:
        json.dump(got, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps(got, ensure_ascii=False, indent=1))
    want = {k: v for k, v in (case.get("expect") or {}).items() if a.factory or k != "factory"}
    bad = differ(want, got)
    print("\n".join(["和应有结果对不上："] + bad) if bad else "和应有结果一致" if want else "还没写应有结果")
    return 1 if bad or not want else 0


if __name__ == "__main__":
    sys.exit(main())
