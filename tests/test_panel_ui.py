"""面板用真浏览器点一遍：按钮按下去，人要看得见反应（12-27 Eddie：“点完出板子没反应啊”）"""

import os
import threading
from types import SimpleNamespace

import pytest
from test_desktop import app  # noqa: F401 —— 夹具

sync = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def page(app):  # noqa: F811
    with sync.sync_playwright() as pw:
        for how in ({}, {"channel": "chrome"}):
            try:
                b = pw.chromium.launch(**how)
                break
            except sync.Error:
                continue
        else:
            if os.environ.get("CI"):
                pytest.fail("CI 上要有 Chrome，不能悄悄跳过")
            pytest.skip("没有浏览器")
        p = b.new_page(viewport={"width": 420, "height": 700})  # 和编辑器右边那一栏差不多大
        p.goto(app.url)
        yield p
        b.close()


def seen(page, sel):
    """在眼前：不用滚就看得到，也没被别的东西盖住"""
    return page.evaluate(
        """s=>{const e=document.querySelector(s),r=e.getBoundingClientRect();
        if(!r.height||r.top<0||r.bottom>innerHeight)return false;
        const at=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return e===at||e.contains(at)}""",
        sel,
    )


def test_make_the_board_shows_it_is_working(app, page, monkeypatch):  # noqa: F811
    hold = threading.Event()

    def slow(name, lang="zh"):
        hold.wait(30)
        raise RuntimeError("布线器没起来 " + r"C:\Users\someone\AppData\Local" * 12 + "\n一行" * 60)

    monkeypatch.setattr(app.core.desk, "make_board", slow)
    page.click("#play")
    button = page.locator("#out button.go")
    button.scroll_into_view_if_needed()
    page.evaluate("scrollTo(0,document.body.scrollHeight)")
    before = button.text_content()
    button.click()
    try:
        sync.expect(page.locator("#job")).not_to_be_empty()
        assert seen(page, "#job")
        assert button.is_disabled() and button.text_content() != before and "0:0" in button.text_content()
        page.click("#lang")  # 换语言会重画，按钮不能又变回可以点
        assert button.is_disabled() and "0:" in button.text_content()
    finally:
        hold.set()
    sync.expect(page.locator("#job")).to_contain_text("布线器没起来")
    page.evaluate("scrollTo(0,document.body.scrollHeight)")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")  # 长路径不能把面板撑宽
    assert page.evaluate("document.querySelector('header').offsetHeight<innerHeight*0.6")  # 长报错不能占满面板
    assert seen(page, "#job") and button.is_enabled()  # 没出成：看得见原因，能再点


def test_a_refusal_is_seen_too(app, page):  # noqa: F811
    page.click("#play")
    button = page.locator("#out button.go")
    button.scroll_into_view_if_needed()
    hold = threading.Event()
    app.core.jobs.start("export", lambda: hold.wait(30))  # 上一件事还没做完
    try:
        page.evaluate("scrollTo(0,document.body.scrollHeight)")
        button.click()
        sync.expect(page.locator("#msg")).not_to_be_empty()
        assert seen(page, "#msg") and button.is_enabled()
    finally:
        hold.set()


def test_open_the_board_after_confirming(app, page, tmp_path, monkeypatch):  # noqa: F811
    """从启动页进来的编辑器没有“打开”菜单，只给路径用户打不开（12-28 当一回用户时发现）"""
    from wq_desktop import core

    ran = []
    monkeypatch.setattr(core, "editor", lambda: "pcbnew")
    monkeypatch.setattr(core, "subprocess", SimpleNamespace(Popen=lambda cmd, **kw: ran.append(cmd)))
    page.click("#play")

    def make(name, lang="zh"):
        made = os.path.join(app.core.desk.work, name, "kicad")
        os.makedirs(made)
        with open(os.path.join(made, name + ".kicad_pcb"), "w") as f:
            f.write("(kicad_pcb)")
        os.makedirs(os.path.join(app.core.desk.work, name, "out"))
        with open(os.path.join(app.core.desk.work, name, "out", "drc.json"), "w") as f:
            f.write('{"errors": 0, "unconnected": 0}')
        return {"ok": True, "kicad": {"errors": 0, "unconnected": 0}}

    monkeypatch.setattr(app.core.desk, "make_board", make)
    page.locator("#make").click()
    page.fill("#cf", str(tmp_path))
    page.fill("#cp", "Eddie")
    page.locator("#out button.go").click()
    page.locator("#openit").click()
    sync.expect(page.locator("#openit")).to_be_enabled()
    assert seen(page, "#openit")
    assert ran == [["pcbnew", str(tmp_path / "drive-36v" / "kicad" / "drive-36v.kicad_pcb")]]


def test_language_is_kept_for_the_next_window(app, page):  # noqa: F811
    """端口每次不同，浏览器存储记不住：选了中文，新窗口又变回英文（12-28 当一回用户时发现）"""
    from wq_desktop import core, service

    before = page.inner_text("#lang")
    with page.expect_response("**/api/lang"):
        page.click("#lang")
    now = page.inner_text("#lang")
    assert now != before
    srv, _, url = service.make_server(core.Core(app.core.work))  # 同一台电脑，另一个窗口
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        page.goto(url)
        sync.expect(page.locator("#lang")).to_have_text(now)
    finally:
        srv.shutdown()


def test_examples_cannot_be_played_before_they_are_listed(app, page):  # noqa: F811
    """面板刚开、例子还没列好就点“放一遍”，没有反应（12-28 测试时好时坏查出来的）"""
    page.route("**/api/examples", lambda r: None)  # 一直不回
    page.reload()
    sync.expect(page.locator("#lang")).to_be_enabled()
    page.wait_for_timeout(500)
    assert page.locator("#play").is_disabled()


def test_the_next_board_goes_beside_the_open_one(app, page):  # noqa: F811
    """在问渠出的板子的窗口里再做一块，缺省塞进了上一块的文件夹里（12-28 当一回用户时发现）"""
    for board, folder in (
        (r"C:\我的 工程\drive-36v\kicad\drive-36v.kicad_pcb", r"C:\我的 工程"),
        ("/home/e/11/11.kicad_pcb", "/home/e/11"),
        (r"C:\work\kicad\other.kicad_pcb", r"C:\work\kicad"),
    ):
        assert page.evaluate("b=>home(b)", board) == folder
