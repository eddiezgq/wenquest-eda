"""面板用真浏览器点一遍：按钮按下去，人要看得见反应（12-27 Eddie：“点完出板子没反应啊”）"""

import os
import threading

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

    def slow(name):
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
