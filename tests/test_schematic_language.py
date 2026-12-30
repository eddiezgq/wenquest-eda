"""英文界面出的原理图没有中文（12-28 重录英文教程时看见的）；中文界面一个字不变"""

import os
import re
import subprocess
import sys

import pytest
import yaml
from conftest import DESIGNS, EDA

from wqeda import parts
from wqeda.ai import loop
from wqeda.i18n import CJK

TOOLS = os.path.join(DESIGNS, "tools")
with open(os.path.join(EDA, "examples", "ai-design", "cases.yaml"), encoding="utf-8") as f:
    BOOK = yaml.safe_load(f)
with open(os.path.join(EDA, "examples", "ai-design", "power.yaml"), encoding="utf-8") as f:
    BOOK["cases"] += yaml.safe_load(f)["cases"]
WRITE = "import sys; sys.path.insert(0, sys.argv[1]); import mc_comm as D, sch; sch.write(D, sys.argv[2], 'b')"


def sheets(design, out, lang):
    """用真程序写一套原理图 → {文件名: 内容}"""
    env = {**os.environ, "WQ_MC_DESIGN": str(design), "PYTHONUTF8": "1", "WQ_LANG": lang}
    subprocess.run([sys.executable, "-c", WRITE, TOOLS, str(out)], check=True, env=env)
    return {n: (out / n).read_text(encoding="utf-8") for n in os.listdir(out)}


@pytest.mark.parametrize("key", ["drive-36v", "mc-comm", "remote-io", "drive-60v", "psu-3"])
def test_the_english_schematic_has_no_chinese(key, tmp_path):
    case = next(c for c in BOOK["cases"] if c["key"] == key)
    left = iter(case["answers"])
    houses, devices = loop.load_houses(EDA), parts.Devices.load()
    rec = loop.run(case["requirement"], lambda *_: next(left), houses, devices, key.upper(), by=BOOK["by"])
    doc = rec["design"]
    path = tmp_path / "design.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    got = sheets(path, tmp_path / "en", "en")
    left_over = [(n, line.strip()) for n, t in got.items() for line in t.split("\n") if CJK.search(line)]
    assert not left_over
    assert "Drafted by AI (to be confirmed): " + case["requirement_en"][:40] in got["b.kicad_sch"]
    zh = sheets(path, tmp_path / "zh", "zh")
    for text in (got, zh):  # 首页写全文；图框只有一行，长了要截（12-29：伸出了图框）
        frame = re.search(r'\(title "([^"]*)"', text["b.kicad_sch"])[1]
        assert sum(1 + (ord(c) > 0x2E7F) for c in frame) <= 60 and frame.startswith(("AI 起草", "Drafted by AI"))
    assert doc["title"] in zh["b.kicad_sch"]
    assert zh.keys() == got.keys() and all("物料编号" in t for n, t in zh.items() if n != "b.kicad_sch")
    for n in zh:  # 只有字不同：器件、网络、连线、编号都一样
        a, b = (t[n].count for t in (zh, got))
        assert all(a(w) == b(w) for w in ("(symbol", "(global_label", "(wire", "(uuid", "(no_connect"))


def test_every_note_a_block_can_write_is_translated():
    """换个需求会用到别的块、别的说明：程序里写得出的器件说明都要译得出（平缝机那些块 AI 不会选，不算）"""
    from wqeda.i18n import en
    from wqeda.schema import design as D

    for name in ("drv-joint", "mc-comm"):
        x = D.expand(D.load_design(os.path.join(DESIGNS, name, "design.yaml")))
        said = {q["note"] for q in x["parts"]} | {q["value"] for q in x["parts"]}
        assert not [s for s in said if s and CJK.search(en(s))]
    with open(os.path.join(DESIGNS, "libs", "wq.kicad_sym"), encoding="utf-8") as f:
        assert not CJK.search("".join(en(s) for s in f.read().split('"')))


def test_only_drafted_titles_are_cut(monkeypatch):
    from wqeda.i18n import frame_title

    monkeypatch.delenv("WQ_LANG", raising=False)
    long = "主控通信板 MC-COMM Main control and communication board（示例设计，未经硬件验证）"
    assert frame_title(long) == long  # 仓库里的样板不动
    assert frame_title("AI 起草（待确认）：短标题") == "AI 起草（待确认）：短标题"
    assert frame_title("AI 起草（待确认）：" + "a" * 90).endswith("aaaa …")
