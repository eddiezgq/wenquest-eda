# -*- coding: utf-8 -*-
# ruff: noqa: E501
"""在 Windows 上录教程（真界面，不用截图）：python record.py <安装文件夹> <输出文件夹> --lang zh|en [--script film.yaml]

面板里的位置由调试口读出来，鼠标是真移过去、真点的。每个镜头一段 mp4；等布线的三分钟不录。"""

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import time
from ctypes import wintypes

import pyautogui
import yaml
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 9333
ENTRY = "WenQuest Electronics"  # 启动页上的入口，中英文界面都是这个名字
user32 = ctypes.windll.user32
pyautogui.FAILSAFE = False


def windows(parent=None):
    """[(句柄, 类名, 标题, 矩形, 进程号)]"""
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        a, b, r, pid = (
            ctypes.create_unicode_buffer(256),
            ctypes.create_unicode_buffer(512),
            wintypes.RECT(),
            wintypes.DWORD(),
        )
        user32.GetClassNameW(h, a, 256)
        user32.GetWindowTextW(h, b, 512)
        user32.GetWindowRect(h, ctypes.byref(r))
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if user32.IsWindowVisible(h):
            out.append((h, a.value, b.value, (r.left, r.top, r.right, r.bottom), pid.value))
        return True

    user32.EnumChildWindows(parent, each, 0) if parent else user32.EnumWindows(each, 0)
    return out


class Show:
    def __init__(self, root, out, lang, key="remote-io"):
        self.key = key  # 录哪个例子
        self.bin, self.root, self.out, self.lang = os.path.join(root, "bin"), root, out, lang
        self.proc = self.page = self.rec = None
        self.met = set()  # 见过的面板：开了第二个窗口别认错
        self.proj = os.path.join("C:\\", "工程" if lang == "zh" else "Projects")
        shutil.rmtree(self.proj, ignore_errors=True)
        os.makedirs(self.proj)
        os.makedirs(out, exist_ok=True)
        self.setup()

    def setup(self):
        """语言、符号库封装库先设好，省得开机问"""
        cfg = os.path.join(os.environ["APPDATA"], "WenQuestEDA", "9.0")
        shutil.rmtree(os.path.dirname(cfg), ignore_errors=True)
        shutil.rmtree(os.path.join(os.environ["LOCALAPPDATA"], "WenQuestEDA"), ignore_errors=True)
        os.makedirs(cfg)
        tpl = os.path.join(self.root, "share", "kicad", "template")
        for n in ("fp-lib-table", "sym-lib-table"):
            shutil.copy(os.path.join(tpl, n), cfg)
        with open(os.path.join(cfg, "kicad_common.json"), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "system": {"language": "简体中文" if self.lang == "zh" else "English"},
                    "api": {"enable_server": True},
                    "do_not_show_again": {"update_check_prompt": True},
                },
                f,
            )

    # ---------------------------------------------------------------- 录
    def start(self, name):
        self.path = os.path.join(self.out, name + ".mp4")
        self.rec = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30", "-i", "desktop", "-c:v", "libx264",
             "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", self.path], stdin=subprocess.PIPE)  # fmt: skip
        time.sleep(1.0)

    def stop(self):
        time.sleep(1.2)
        self.rec.communicate(b"q", timeout=60)

    # ---------------------------------------------------------------- 程序和面板
    def open(self, exe, *args):
        self.close()
        env = {**os.environ, "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port={}".format(PORT)}
        env.pop("PYTHONUTF8", None)  # 像用户点图标那样打开
        self.proc = subprocess.Popen([os.path.join(self.bin, exe), *args], env=env)
        for _ in range(60):
            time.sleep(1)
            mine = [w for w in windows() if w[4] == self.proc.pid and w[2] and w[3][2] - w[3][0] > 500]
            if mine:
                self.top = mine[0][0]
                user32.ShowWindow(self.top, 3)
                user32.SetForegroundWindow(self.top)
                return
        raise SystemExit("{} 没开出窗口：{}".format(exe, [w[2] for w in windows() if w[2]]))

    def panel(self, pw):
        for _ in range(40):
            try:
                self.browser = pw.chromium.connect_over_cdp("http://127.0.0.1:{}".format(PORT))
                here = [p for c in self.browser.contexts for p in c.pages if "127.0.0.1" in p.url]
                self.page = next(p for p in here if p.url not in self.met)
                self.met.add(self.page.url)
                break
            except Exception:  # noqa: BLE001 —— 还没起来
                time.sleep(1)
        else:
            raise SystemExit("连不上面板")
        time.sleep(2)
        want = "EN" if self.lang == "zh" else "中文"
        if self.page.inner_text("#lang") != want:
            self.page.click("#lang")
        time.sleep(0.5)

    def close(self):
        if self.proc:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
            subprocess.run(["taskkill", "/F", "/T", "/IM", "pcbnew.exe"], capture_output=True)  # “打开这块板”另开的窗口
            time.sleep(3)
            self.proc = self.page = None
            self.met.clear()

    def editor(self, title, secs=90):
        """等标题里有 title 的电路板编辑器开好，放到最大、最前面"""
        for _ in range(secs):
            time.sleep(1)
            new = [w for w in windows() if w[1].startswith("wx") and title in w[2] and "PCB" in w[2] and w[0] != self.top]
            if new and user32.IsWindowEnabled(new[0][0]):
                self.top = new[0][0]
                user32.ShowWindow(self.top, 3)
                user32.SetForegroundWindow(self.top)
                return
        raise SystemExit("电路板编辑器没开出来：{}".format([w[2] for w in windows() if w[2]]))

    def enter(self):
        """点启动页最上面的入口（名字左边的大图标），等编辑器出来"""
        r = next((w[3] for w in windows(self.top) if w[2] == ENTRY), None)
        if not r:
            raise SystemExit("启动页上没有 " + ENTRY)
        pyautogui.moveTo(r[0] - 30, r[3], duration=1.5, tween=pyautogui.easeInOutQuad)
        time.sleep(1.5)
        pyautogui.click()
        self.editor("WenQuest")

    def spot(self, sel):
        """元素中心在屏幕上的位置"""
        el = self.page.locator(sel).first
        el.scroll_into_view_if_needed()
        time.sleep(0.3)
        b = el.bounding_box()
        web = [w for w in windows(self.top) if w[1] == "Chrome_RenderWidgetHostHWND"] or [
            w for w in windows(self.top) if w[1].startswith("Chrome_WidgetWin")
        ]
        x, y = web[0][3][:2]
        return x + b["x"] + b["width"] / 2, y + b["y"] + b["height"] / 2

    def click(self, sel, wait=0.8):
        x, y = self.spot(sel)
        pyautogui.moveTo(x, y, duration=0.9, tween=pyautogui.easeInOutQuad)
        time.sleep(0.3)
        pyautogui.click()
        time.sleep(wait)

    def type(self, sel, text):
        self.click(sel, 0.2)
        self.page.locator(sel).first.press_sequentially(text, delay=45)

    def glide(self, dy, secs):
        """慢慢往下滚"""
        n = int(secs * 30)
        for _ in range(n):
            self.page.mouse.wheel(0, dy / n)
            time.sleep(1 / 30)

    # ---------------------------------------------------------------- 镜头
    def manager(self, pw):
        self.open("kicad.exe")
        time.sleep(4)
        self.start("manager")
        time.sleep(2)
        self.enter()
        time.sleep(3)
        self.stop()

    def gate(self, pw):
        self.panel(pw)
        self.start("gate")
        self.click("#code", 3)
        self.stop()
        self.close()
        self.unlock()

    def unlock(self):
        """录的是测试，没有真授权码：先把授权门拿掉，录完放回去"""
        os.replace(os.path.join(self.root, "wenquest", "desktop", "RELEASE"), os.path.join(self.out, "RELEASE"))

    def example(self, pw):
        if not os.path.isfile(os.path.join(self.out, "RELEASE")):
            self.unlock()  # 电源板那一段不录填授权码
        self.open("kicad.exe")
        time.sleep(4)
        self.enter()
        self.panel(pw)
        self.start("example")
        self.click("#ex", 1.2)
        pyautogui.press("escape")
        self.page.select_option("#ex", self.key)
        time.sleep(1)
        self.click("#play", 0.5)
        self.page.wait_for_selector("#out .end", timeout=60000)
        time.sleep(1.5)
        self.stop()

    def read(self, pw):
        self.start("read")
        self.glide(900, 7)
        self.stop()

    def make(self, pw):
        sel = "#out button.go"
        self.spot(sel)
        self.start("make")
        self.click(sel, 1)
        self.page.evaluate("scrollTo(0,0)")
        time.sleep(3)
        self.stop()
        self.page.wait_for_selector("#cf", timeout=900000)

    def confirm(self, pw):
        self.start("confirm")
        self.page.fill("#cf", "")
        self.type("#cf", self.proj)
        self.type("#cp", "Eddie")
        self.click("#out button.go", 1)
        self.page.evaluate("scrollTo(0,0)")
        time.sleep(2)
        self.stop()
        self.board_file = os.path.join(self.proj, self.key, "kicad", self.key + ".kicad_pcb")
        if not os.path.isfile(self.board_file):
            raise SystemExit("没放进工程：" + self.page.inner_text("#msg"))

    def board(self, pw):
        self.spot("#openit")
        self.start("board")
        self.click("#openit", 1)
        self.editor(self.key)
        time.sleep(2)
        r = next(w[3] for w in windows() if w[0] == self.top)
        power = self.key.startswith("psu")
        x, y = r[0] + (r[2] - r[0]) * (0.585 if power else 0.33), (r[1] + r[3]) / 2  # 电源板：对着输出端子放大
        time.sleep(4 if power else 0)
        pyautogui.moveTo(x, y, duration=1)
        n = 2 if power else 3
        for d in (*[1] * n, *([0] * 4 if power else []), *[-1] * n):
            pyautogui.scroll(120 * d)
            time.sleep(0.8)
        self.stop()
        self.panel(pw)  # 新窗口有自己的面板
        time.sleep(3)

    def check(self, pw):
        self.start("check")
        self.click("#t-check")
        self.click("#run", 0.5)
        self.page.wait_for_selector("#rows .sum", timeout=300000)
        time.sleep(1)
        self.glide(500, 3)
        self.stop()

    def jump(self, pw):
        self.page.evaluate("scrollTo(0,0)")
        self.start("jump")
        self.click("#rows .head button", 3)
        self.stop()
        said = self.page.inner_text("#msg")
        print("定位：", said)
        if not said:
            raise SystemExit("定位没有反应")

    def export(self, pw):
        self.start("export")
        self.click("#t-export")
        time.sleep(1)  # 文件留空：导出的就是打开的这块板
        self.click("#pack", 0.5)
        self.page.wait_for_selector("#packed .say", timeout=300000)
        self.spot("#packed .say")
        time.sleep(2)
        self.stop()

    def end(self, pw):
        self.click("#t-design", 0.2)
        self.start("end")
        time.sleep(4)
        self.stop()


    # ---------------------------------------------------------------- 演示视频（film.yaml）
    def ask(self, pw):
        self.unlock()
        self.open("pcbnew.exe")
        self.panel(pw)
        self.page.select_option("#ex", "greenhouse")
        time.sleep(0.5)
        self.start("ask")
        time.sleep(3.5)
        self.click("#play", 0.5)
        self.page.wait_for_selector("#out .end", timeout=60000)
        time.sleep(1)
        self.glide(1100, 7)
        self.stop()

    def route(self, pw):
        self.spot("#out button.go")
        self.start("route")
        time.sleep(1.5)
        self.click("#out button.go", 1)
        self.page.evaluate("scrollTo(0,0)")
        time.sleep(4)
        self.stop()
        self.page.wait_for_selector("#cf", timeout=1500000)
        self.page.fill("#cf", self.proj)
        self.page.fill("#cp", "Eddie")
        self.click("#out button.go", 3)
        self.board_file = os.path.join(self.proj, "greenhouse", "kicad", "greenhouse.kicad_pcb")
        if not os.path.isfile(self.board_file):
            raise SystemExit("没放进工程：" + self.page.inner_text("#msg"))

    def layout(self, pw):
        self.open("pcbnew.exe", self.board_file)
        self.panel(pw)
        self.page.click("#t-check")
        time.sleep(3)
        self.start("layout")
        r = next(w[3] for w in windows() if w[0] == self.top)
        x, y = r[0] + (r[2] - r[0]) * 0.33, (r[1] + r[3]) / 2
        pyautogui.moveTo(x, y, duration=1)
        for d in (1, 1, -1, -1):
            pyautogui.scroll(120 * d)
            time.sleep(0.9)
        self.click("#run", 0.5)
        self.page.wait_for_selector("#rows .sum", timeout=300000)
        time.sleep(2)
        self.stop()

    def pack(self, pw):
        self.page.click("#t-export")
        self.page.fill("#efile", self.board_file)
        self.start("pack")
        time.sleep(1)
        self.click("#pack", 0.5)
        self.page.wait_for_selector("#packed .say", timeout=300000)
        self.spot("#packed .say")
        time.sleep(4)
        self.stop()

    def issue(self, pw):
        """设计里真的换上错的电阻，再打开虚拟工厂那张问题单"""
        text = os.path.join(self.proj, "greenhouse", "design.yaml")
        with open(text, encoding="utf-8") as f:
            good = f.read()
        assert good.count("r_bias: 390") == 1
        with open(text, "w", encoding="utf-8", newline="\n") as f:
            f.write(good.replace("r_bias: 390", "r_bias: 680"))
        # 板上这两个电阻的值也跟着改，和“从原理图更新电路板”一样；不然画面上还标着 390
        self.close()
        with open(self.board_file, encoding="utf-8") as f:
            pcb = f.read()
        assert pcb.count('"Value" "390"') == 2
        with open(self.board_file, "w", encoding="utf-8", newline="\n") as f:
            f.write(pcb.replace('"Value" "390"', '"Value" "680"'))
        self.open("pcbnew.exe", self.board_file)
        self.panel(pw)
        time.sleep(3)
        self.page.click("#t-check")
        self.page.evaluate("scrollTo(0,0)")
        self.start("issue")
        time.sleep(1)
        self.page.set_input_files("#ifile", os.path.join(
            self.root, "wenquest", "examples", "demo", "样例", "温室控制_问题单.json"))  # fmt: skip
        self.page.wait_for_selector("#issue .head button", timeout=60000)
        self.spot("#issue .head button")
        time.sleep(2.5)
        self.click("#issue .head button", 5)
        self.stop()
        print("问题单：", self.page.inner_text("#issue"), self.page.inner_text("#msg"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("out")
    ap.add_argument("--lang", choices=["zh", "en"], required=True)
    ap.add_argument("--script", default="script.yaml")
    a = ap.parse_args()
    with open(os.path.join(HERE, a.script), encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    shots = [q for q in doc["shots"] if q.get("from", "win") == "win"]
    s = Show(a.root, os.path.abspath(a.out), a.lang, doc.get("board", "remote-io"))
    try:
        with sync_playwright() as pw:
            for i, q in enumerate(shots):
                print("镜头", i + 1, q["do"], flush=True)
                getattr(s, q["do"])(pw)
    except BaseException:
        pyautogui.screenshot(os.path.join(a.out, "出错时.png"))
        raise
    finally:
        s.close()
        kept = os.path.join(a.out, "RELEASE")
        if os.path.isfile(kept):
            os.replace(kept, os.path.join(a.root, "wenquest", "desktop", "RELEASE"))


if __name__ == "__main__":
    main()
