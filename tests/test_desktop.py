# -*- coding: utf-8 -*-
"""E5 第 2 步：桌面版的本机引擎——接口只有本机带口令能调；检查、例子、确认、导出走得通。"""

import hashlib
import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "desktop"))

from mcp_server.tools import ToolInputError  # noqa: E402
from wq_desktop import core, service  # noqa: E402

MC = os.path.join(ROOT, "designs", "mc-comm")


@pytest.fixture
def app(tmp_path):
    c = core.Core(tmp_path / "work")
    srv, token, url = service.make_server(c)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = url.split("/#")[0]

    def call(path, body=None, token=token, headers=None, raw=None):
        data = raw if raw is not None else json.dumps(body or {}).encode()
        r = urllib.request.Request(base + path, data=data, headers={"X-WQ-Token": token, **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                return f.status, json.load(f)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    call.core, call.base, call.url = c, base, url
    yield call
    srv.shutdown()


def test_only_this_machine_with_the_token(app):
    assert app.base.startswith("http://127.0.0.1:")
    assert app("/api/state")[0] == 200
    assert app("/api/state", token="猜的".encode().hex())[0] == 403 and app("/api/state", token="")[0] == 403
    assert app("/api/state", headers={"Host": "evil.example:80"})[0] == 403
    assert app("/api/nothing")[0] == 404
    assert app("/api/state", raw=b"[1]")[0] == 400 and app("/api/state", raw=b"{")[0] == 400
    assert app("/api/design/get")[1]["error"] == "缺这一项：id"
    with pytest.raises(urllib.error.HTTPError) as e:  # 页面以外的文件拿不到
        urllib.request.urlopen(app.base + "/../core.py")
    assert e.value.code == 404


def test_an_example_without_any_key(app):
    keys = [c["key"] for c in app("/api/examples")[1]]
    assert "remote-io" in keys
    got = app("/api/design/example", {"key": "remote-io"})[1]
    assert got["status"] == "ready" and got["count"]["fail"] == 0 and got["filled"] and got["board"] is None
    assert "不是接口调用" in got["by"]
    assert got["filled"][0]["name"] == "最高输入电压" and got["filled"][0]["unit"] == "V"
    assert app("/api/design/example", {"key": "remote-io"})[1]["id"] == "remote-io-2"  # 再放一遍不撞名
    assert app("/api/design/example", {"key": "ethernet"})[1]["status"] == "cannot"
    assert app("/api/design/example", {"key": "no-numbers"})[1]["missing"][0]["name"] == "母线电压"


def test_only_a_person_can_put_it_into_the_project(app, tmp_path):
    app("/api/design/example", {"key": "remote-io"})
    proj = tmp_path / "proj"
    proj.mkdir()
    q = {"id": "remote-io", "folder": str(proj), "person": "张工"}
    assert "先出板子" in app("/api/design/confirm", q)[1]["error"]
    made = os.path.join(app.core.desk.work, "remote-io", "kicad")  # 假装板子已经出好
    os.makedirs(made)
    with open(os.path.join(made, "remote-io.kicad_pcb"), "w") as f:
        f.write("(kicad_pcb)")
    os.makedirs(os.path.join(made, "..", "out"))
    with open(os.path.join(made, "..", "out", "drc.json"), "w") as f:
        f.write('{"errors": 0, "unconnected": 0}')  # 布通了
    assert "写名字" in app("/api/design/confirm", {**q, "person": " "})[1]["error"]
    assert "不存在" in app("/api/design/confirm", {**q, "folder": str(proj / "x")})[1]["error"]
    assert os.listdir(proj) == []
    got = app("/api/design/confirm", q)[1]
    assert os.path.isfile(got["board"])
    with open(os.path.join(got["folder"], "确认记录.json"), encoding="utf-8") as f:
        assert json.load(f)["confirmed_by"] == "张工"
    assert "不覆盖" in app("/api/design/confirm", q)[1]["error"]


def test_slow_work_runs_one_at_a_time(app):
    jobs, gate = app.core.jobs, threading.Event()
    j = jobs.start("x", lambda: gate.wait(5) and "好了")
    with pytest.raises(ToolInputError, match="还没做完"):
        jobs.start("y", lambda: 1)
    gate.set()
    for _ in range(100):
        if app("/api/job", {"id": j["id"]})[1]["state"] != "running":
            break
        time.sleep(0.05)
    assert app("/api/job", {"id": j["id"]})[1]["result"] == "好了"
    k = jobs.start("z", lambda: 1 / 0)
    time.sleep(0.2)
    assert k["state"] == "failed" and k["error"]


def test_check_a_board_file(app):
    pytest.importorskip("pcbnew")
    got = app("/api/check", {"path": os.path.join(MC, "kicad", "mc-comm.kicad_pcb")})[1]
    assert got["count"]["fail"] == 0 and got["count"]["pass"] > 40 and got["design"].endswith("design.yaml")
    ranks = [r["status"] for r in got["rows"]]
    assert ranks == sorted(ranks, key=["fail", "unknown", "pending", "pass"].index)
    fuse = next(r for r in got["rows"] if r["key"] == "dc_input.fuse")
    assert "F90" in fuse["refs"] and "J5" not in fuse["refs"]  # 电气检查也能定位：选中整个功能块
    assert "没连着 KiCad" in app("/api/jump", {"i": 0})[1]["error"]
    assert "没有打开的板子" in app("/api/check")[1]["error"]
    assert ".kicad_pcb" in app("/api/check", {"path": os.path.join(MC, "design.yaml")})[1]["error"]


def test_export_one_package(app, tmp_path):
    pytest.importorskip("pcbnew")
    mine = tmp_path / "mc-comm"
    shutil.copytree(MC, mine, ignore=shutil.ignore_patterns(".route", "calc"))
    got = app("/api/export", {"board": str(mine / "kicad" / "mc-comm.kicad_pcb")})[1]
    with zipfile.ZipFile(got["file"]) as z:
        names = set(z.namelist())
        assert "未经硬件验证" in z.read("mc-comm/先读我.txt").decode("utf-8")
        steps = z.read("mc-comm/生产资料/功能测试.csv").decode("utf-8").count("\n")
        assert z.read("mc-comm/English/functional-test.csv").decode("utf-8").count("\n") == steps
        calc = z.read("mc-comm/English/calculations.html").decode("utf-8")
        assert "lang='en'" in calc and "<h2>Buck converter</h2>" in calc
        rep, guide = (z.read("mc-comm/English/" + n).decode("utf-8") for n in ("report.html", "README.txt"))
    # 英文版：和中文报告同一套数，一个中文字不剩；包里每个文件都有英文说明
    from wqeda.i18n import CJK

    k = got["count"]
    assert [rep.count("<b>{}</b>".format(w)) for w in ("Pass", "Fail", "To verify", "Unknown")] == [
        k["pass"], k["fail"], k["pending"], k["unknown"]
    ]  # fmt: skip
    assert [ln for ln in rep.split("\n") if CJK.search(ln)] == []
    lines = guide.split("\n")
    for n in names - {"mc-comm/先读我.txt", "mc-comm/English/README.txt"}:
        assert lines[lines.index(n.split("/", 1)[1]) + 1].startswith("    "), n
    assert {
        "mc-comm/制造/gerber.zip",
        "mc-comm/制造/bom.csv",
        "mc-comm/报告/report.html",
        "mc-comm/design.yaml",
        "mc-comm/生产资料/产品包.json",
        "mc-comm/生产资料/贴片程序.csv",
    } <= names
    assert got["count"]["fail"] == 0
    assert got["making"]["fiducials"] == 3 and got["making"]["covered"] == 0.937 and len(got["making"]["gaps"]) == 5
    with open(got["pack"], encoding="utf-8") as a, open(os.path.join(MC, "mfg", "产品包.json"), encoding="utf-8") as b:
        assert json.load(a) == json.load(b)  # 面板导出的和仓库里存的是同一份


def test_the_english_package_has_english_names(app, tmp_path):
    """英文界面导出：包名、文件夹、文件名都是英文，内容和中文那份一样；换回中文再导出，不留两份"""
    pytest.importorskip("pcbnew")
    mine = tmp_path / "mc-comm"
    shutil.copytree(MC, mine, ignore=shutil.ignore_patterns(".route", "calc"))
    board = {"board": str(mine / "kicad" / "mc-comm.kicad_pcb")}
    zh, en = app("/api/export", board)[1], app("/api/export", {**board, "lang": "en"})[1]
    assert os.path.basename(en["file"]) == "mc-comm-package.zip" and os.path.basename(en["pack"]).isascii()
    assert all(n.isascii() for n in os.listdir(mine / "mfg"))
    with zipfile.ZipFile(zh["file"]) as a, zipfile.ZipFile(en["file"]) as b:
        assert len(a.namelist()) == len(b.namelist()) and all(n.isascii() for n in b.namelist())
        same = {"制造/bom.csv": "fabrication/bom.csv", "生产资料/功能测试.csv": "production/functional-test-zh.csv"}
        for x, y in same.items():
            assert a.read("mc-comm/" + x) == b.read("mc-comm/" + y)
        assert "Not ready for production" in b.read("mc-comm/README.txt").decode("utf-8")
        lines = b.read("mc-comm/English/README.txt").decode("utf-8").split("\n")
        for n in set(b.namelist()) - {"mc-comm/README.txt", "mc-comm/English/README.txt"}:
            assert lines[lines.index(n.split("/", 1)[1]) + 1].startswith("    "), n
        pack = json.loads(b.read("mc-comm/production/product-package.json"))
        for f in pack["files"]:  # 产品包里记的校验码，按新名字对得上
            where = "fabrication/" if f["name"] in ("gerber.zip", "bom.csv", "pos.csv") else "production/"
            assert hashlib.sha256(b.read("mc-comm/" + where + f["name"])).hexdigest() == f["sha256"]
    app("/api/export", board)
    assert not (mine / "mfg" / "product-package.json").exists() and (mine / "mfg" / "产品包.json").exists()


@pytest.mark.parametrize("lang,word", [("en", "Fiducial"), ("zh", "定位点")])
def test_fiducials_follow_the_language(lang, word, monkeypatch):
    pcbnew = pytest.importorskip("pcbnew")
    from wqeda.gen import board as gb

    monkeypatch.setenv("WQ_LANG", lang)
    # 用仓库自带的封装，和真出板子时一样；机器上不一定装了官方封装库（12-29：kicad.yml 里没有，红过）
    monkeypatch.setattr(gb, "FPDIR", os.path.join(ROOT, "designs", "libs", "kicad9", "footprints"))
    b = pcbnew.BOARD()
    gb.add_fiducials(b, [(5, 5)])
    assert [f.GetValue() for f in b.GetFootprints()] == [word]


def test_english_panel_has_no_chinese_left(app):
    """面板切到英文：四块真板子的检查、录好的例子，程序写的话都译得出；原来的中文不动"""
    pytest.importorskip("pcbnew")
    from wq_desktop.service import english
    from wqeda.i18n import CJK

    left = set()
    for n in ("mc-comm", "drv-joint", "drv-joint-b", "ctrl-ls"):
        got = app("/api/check", {"path": os.path.join(ROOT, "designs", n, "kicad", n + ".kicad_pcb")})[1]
        assert "_en" not in got  # 没要英文就不附
        en = english(got)
        for r in got["rows"]:
            left |= {s for s in (r["name"], r["detail"], r["why"], r["unit"]) if s and CJK.search(en.get(s, s))}
    for c in app("/api/examples")[1]:
        got = app("/api/design/example", {"key": c["key"]}, headers={"X-WQ-Lang": "en"})[1]
        words = [r["why"] for r in got["filled"]] + got["questions"] + [r["what"] for r in got["cannot"]] + [got["by"]]
        words += [r["name"] for r in got["missing"]]
        left |= {s for s in words if CJK.search(got["_en"].get(s, s))}
    assert [s for s in left if not s.startswith("SK47")] == []  # 散热器热阻的出处是一条中文商品页，照抄


def test_without_the_heat_solver_it_is_unknown_not_a_crash(app, tmp_path, monkeypatch):
    """新装的 Windows 上没有 CalculiX：照样导出，热这一项写“未知”"""
    pytest.importorskip("pcbnew")
    from wqeda.thermal import ccx

    monkeypatch.setattr(ccx, "CCX", "没有这个程序")
    mine = tmp_path / "mc-comm"
    shutil.copytree(MC, mine, ignore=shutil.ignore_patterns(".route", "calc"))
    got = app("/api/export", {"board": str(mine / "kicad" / "mc-comm.kicad_pcb")})[1]
    with zipfile.ZipFile(got["file"]) as z:
        assert "没有热分析求解器" in z.read("mc-comm/报告/report.md").decode("utf-8")
    assert got["count"]["fail"] == 0 and got["count"]["unknown"] >= 14


def test_own_parts_win(app):
    folder = app("/api/library")[1]["folder"]
    shutil.copy(os.path.join(ROOT, "parts", "MAX3485.yaml"), folder)
    rows = {r["part"]: r for r in app("/api/library")[1]["rows"]}
    assert rows["MAX3485"]["own"] and not rows["SMBJ24A"]["own"]


def test_the_panel_speaks_both_languages_and_holds_no_data(app):
    import re

    with urllib.request.urlopen(app.base + "/") as f:
        page, head = f.read().decode("utf-8"), f.headers
    assert "frame-ancestors 'none'" in head["Content-Security-Policy"]
    assert "http://" not in page and "https://" not in page
    zh, en = re.search(r"zh:\{(.*?)\},\nen:\{(.*?)\}\};", page, re.S).groups()
    keys = [set(re.findall(r"(?:^|,|\n)(\w+):'", x)) for x in (zh, en)]
    used = set(re.findall(r'data-[tp]="(\w+)"', page)) | set(re.findall(r"\bt\('(\w+)'\)", page))
    assert keys[0] == keys[1] and used <= keys[0] and not re.search("[\u4e00-\u9fff]", en.replace("中文", ""))


def test_engine_leaves_with_its_parent(tmp_path):
    import subprocess
    import sys

    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    folder = os.path.join(ROOT, "desktop", "wq_desktop")
    cmd = [sys.executable, folder, "--no-browser", "--work", str(tmp_path), "--parent", str(parent.pid)]
    engine = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    try:
        assert '"url": "http://127.0.0.1:' in engine.stdout.readline()
        assert engine.poll() is None
        parent.kill()
        parent.wait()
        assert engine.wait(timeout=15) == 0
    finally:
        parent.kill()
        engine.kill()


def test_patches_listed():
    folder = os.path.join(ROOT, "desktop", "patches")
    with open(os.path.join(folder, "series.txt"), encoding="utf-8") as f:
        listed = f.read().split()
    assert listed == sorted(n for n in os.listdir(folder) if n.endswith(".patch"))


def test_an_installed_copy_asks_for_a_licence(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "用户"))
    lic = core.wq_license
    assert app("/api/state")[1]["licence"] == {"need": False, "ok": True}  # 源码直接跑不要
    app.core.release = "0.1.0"
    s, got = app("/api/state")
    assert s == 200 and got["licence"]["need"] and not got["licence"]["ok"]
    assert app("/api/examples")[0] == 403 and app("/api/check", {"path": "x"})[0] == 403
    assert app("/api/licence", {"code": "WQ1.e30.e30"})[0] == 400 and not lic.path().exists()

    real = lic.check
    monkeypatch.setattr(
        lic, "check", lambda c: {"ok": True, "reason": "ok", "days_left": 300} if c == "好码" else real(c)
    )
    monkeypatch.setattr(lic, "status", lambda: lic.check("好码"))
    assert app("/api/licence", {"code": "WQ1.e30.e30"})[0] == 200  # 本机已有好码，填错的不影响
    assert app("/api/examples")[0] == 200


def test_the_licence_signature_is_checked():
    """RFC 8032 第 7.1 节的第二组标准数据"""
    lic = core.wq_license
    pub = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
    sig = bytes.fromhex(
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
        "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
    )
    assert lic.verify(pub, b"\x72", sig)
    assert not lic.verify(pub, b"\x73", sig) and not lic.verify(pub, b"\x72", sig[:-1] + b"\x01")


def test_the_editor_is_found_later(tmp_path):
    """面板先起来、编辑器后就绪：第一次连不上，后面再问就连上"""
    tries = []

    class B:
        def path(self):
            return "C:/a.kicad_pcb"

    c = core.Core(tmp_path / "w", lambda: tries.append(1) or (B() if len(tries) > 1 else None))
    assert c.state()["kicad"] is False
    assert c.state()["board"] == "C:/a.kicad_pcb"


def test_a_factory_issue_comes_back_to_the_design(app, tmp_path):
    """埋错 → 工厂开的单子在面板里打开：认得出设计改没改过，现在的设计这一项算出来多少"""
    import shutil

    from wqeda.mfg import __main__ as mfg
    from wqeda.mfg import product

    shutil.copy(os.path.join(MC, "design.yaml"), tmp_path / "design.yaml")
    text = (tmp_path / "design.yaml").read_text(encoding="utf-8")
    pcb = str(tmp_path / "mc-comm.kicad_pcb")

    def rs485_2(doc):
        return next(u for b in doc["blocks"] for u in b["units"] if u["id"] == "rs485_2")

    import yaml

    doc = yaml.safe_load(text)
    good = rs485_2(doc)["params"].get("r_bias")
    rs485_2(doc)["params"]["r_bias"] = 680
    (tmp_path / "design.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    wrong = product.digest(mfg.load(str(tmp_path / "design.yaml"))[0])
    issue = {
        "format": "wqeda.issue/1.0",
        "id": "MC-COMM-1",
        "ts": "2026-12-26 09:00",
        "state": "open",
        "board": "MC-COMM",
        "rev": "A",
        "design_sha256": wrong,
        "unit_id": "rs485_2",
        "refs": ["U192", "R193", "R194", "R195", "R196"],
        "consecutive": 12,
        "test": {
            "code": "fct_rs485_2_idle_v",
            "name": "总线空闲电压（rs485_2）",
            "unit": "V",
            "lo": 0.2314,
            "hi": 0.2401,
            "source": "偏置分压公式",
            "how": "没人发",
            "tests": [],
        },
        "measured": [{"serial": "S1", "value": 0.139, "work_order": "WO-1"}],
        "simulated": True,
        "why": "连着不合格",
        "confirmed_by": "张三",
    }
    got = app("/api/issue", {"issue": issue, "path": pcb})[1]
    assert got["same_design"] and not got["now"]["ok"] and got["now"]["value"] == pytest.approx(3.3 * 60 / 1420)
    rs485_2(doc)["params"]["r_bias"] = good
    (tmp_path / "design.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    got = app("/api/issue", {"issue": issue, "path": pcb})[1]
    assert got["same_design"] is False and got["now"]["ok"]
    assert app("/api/issue", {"issue": issue})[1]["now"] is None  # 没打开板子：只看单子
    assert "没连着 KiCad" in app("/api/issue/jump")[1]["error"]
    assert "不是问题单" in app("/api/issue", {"issue": {"format": "x"}})[1]["error"]
    assert "是 OTHER 的" in app("/api/issue", {"issue": dict(issue, board="OTHER"), "path": pcb})[1]["error"]


def test_issue_jump_selects_the_parts(app):
    class Bridge:
        def select(self, refs):
            return {"selected": refs}

    app.core._bridge, app.core.now_issue = Bridge(), {"refs": ["U192"]}
    assert app("/api/issue/jump")[1] == {"selected": ["U192"]}


def test_export_uses_the_board_that_is_open(app, monkeypatch):
    """重开编辑器以后“导出”页是空的，用户得自己找路径（12-28 当一回用户时发现）"""

    class Open:
        def path(self):
            return os.path.join(MC, "没有这块.kicad_pcb")

    asked = []
    monkeypatch.setattr(app.core, "_bridge", Open())
    monkeypatch.setattr(core.os.path, "isfile", lambda p, real=os.path.isfile: asked.append(str(p)) or real(p))
    assert app("/api/export", {"board": ""})[0] == 400
    assert os.path.join(MC, "没有这块.kicad_pcb") in asked


def test_a_written_sample_is_not_credited_to_a_model(tmp_path):
    """电源板例子的回答是写程序时编的：面板以前写成“Claude / DeepSeek 事先作答”，不是实话"""
    from wq_desktop import ai, core

    c = core.Core(tmp_path)
    assert "写程序时编的" in c.play_example("psu-3")["by"]
    assert c.play_example("remote-io")["by"] == ai.RECORDED
