# -*- coding: utf-8 -*-
"""帮助：每一段中英成对，网页版和 docs/帮助 同步，面板上点得开；建库命令缺省用面板的器件库。"""

import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESK = os.path.join(ROOT, "desktop")
sys.path[:0] = [DESK, os.path.join(DESK, "help")]


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_the_web_help_is_up_to_date(lang):
    """红了就跑 python3 desktop/help/build.py。哪一段没有英文，生成时直接报错"""
    pytest.importorskip("markdown")
    import build

    assert set(n for _, n in build.PAGES) == {n for n in os.listdir(build.DOCS) if n.endswith(".md")}
    text = read("desktop", "help", lang, "index.html")
    assert text == build.page(lang)
    cn = read("desktop", "help", "cn-{}.html".format(lang))
    assert cn == build.page(lang, cn=True) and "claude" not in cn.lower()
    for src in re.findall(r'src="([^"]+)"', text):
        assert os.path.isfile(os.path.join(DESK, "help", lang, src))


def test_a_paragraph_without_english_is_refused():
    pytest.importorskip("markdown")
    import build

    row = "| 步 / Step | 中文 | English |\n| --- | --- | --- |\n| 1 | 有 | |"
    for bad in ("# 只有中文", "只有中文\n\n下一段", row):
        with pytest.raises(SystemExit):
            build.one(bad, "en", "试")


def test_the_china_page_names_only_models_used_there():
    pytest.importorskip("markdown")
    import build

    text = build.page("zh", web=True, cn=True)
    assert "claude" not in text.lower() and "DeepSeek" in text and "第一" not in text
    assert "tutorial-cn-zh" in text and "demo-cn-zh" in text


def test_web_videos_sit_next_to_the_language_folders():
    """官网上视频在 help/wqeda/media/，页面在 help/wqeda/zh/、en/：少一层 ../ 就放不出来"""
    pytest.importorskip("markdown")
    import build

    for lang in ("zh", "en"):
        got = re.findall(r'(?:src|poster)="([^"]*media/[^"]+)"', build.page(lang, web=True))
        assert "/assist.js" in build.page(lang, web=True) and "assist.js" not in build.page(lang)
        assert len(got) == 4 and all(u.startswith("../media/") and "-" + lang + "." in u for u in got)


def test_the_panel_opens_the_help(tmp_path, monkeypatch):
    from wq_desktop import core, service

    seen = []
    monkeypatch.setattr(core.webbrowser, "open", seen.append)
    fn = service.routes(core.Core(tmp_path))["/api/help"]
    for lang in ("zh", "en", None, "../../x"):
        assert os.path.isfile(fn({"lang": lang})["page"])
    assert [u.split("/")[-2] for u in seen] == ["zh", "en", "en", "en"]
    assert "/api/help" in service.OPEN  # 没填授权码也看得到怎么领


def test_library_command_uses_the_panels_library(tmp_path):
    csv = tmp_path / "bom.csv"
    csv.write_text("Reference,Value,MPN,Qty\nQ1,2N7002,2N7002,1\n", encoding="utf-8")
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path / "me"), "PYTHONUTF8": "1", "WQEDA_LANG": "zh"}
    app = os.path.join(DESK, "wq_desktop")
    p = subprocess.run(
        [sys.executable, app, "--library", "bom", str(csv), "--out", str(tmp_path / "out")],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )  # fmt: skip
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "me" / "WenQuestEDA" / "我的器件库").is_dir()
    assert (tmp_path / "out" / "完整度和待补清单.md").is_file()
