"""反复开关电路板编辑器，看右边的问渠面板会不会一片白（12-29 走查碰到一次，用户碰上只能重开程序）。

python desktop/tutorial/reopen.py <安装文件夹> <截图放哪> <次数> <怎么开>
怎么开：close 关了编辑器再开；switch 编辑器开着，回启动页换一个工程再开；cdp 同 switch，但像走查脚本那样接着调试口。
只看屏幕上面板那一块有没有字。白了就截图、记一次，接着试。"""

import json
import os
import random
import sys
import time

import pyautogui
from as_user import User
from playwright.sync_api import sync_playwright
from record import ENTRY, PORT, user32, windows

WM_CLOSE = 0x0010


class Again(User):
    pw = None

    def icon(self):
        """从桌面图标打开；只有 cdp 那种带调试口"""
        key = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"
        os.environ.pop(key, None)
        if self.pw:
            os.environ[key] = "--remote-debugging-port={}".format(PORT)
        link = os.path.join(os.environ["PUBLIC"], "Desktop", "WenQuest Electronics.lnk")
        os.startfile(link)
        self.until(ENTRY)
        user32.ShowWindow(self.top, 3)
        time.sleep(2)

    def ink(self):
        """面板那一块（最右边、标题栏以下）里有多少不是底色的点"""
        w, h = pyautogui.size()
        im = pyautogui.screenshot(region=(w - 390, 140, 360, h - 260)).convert("L").resize((180, 340))
        base = max(set(im.getdata()), key=list(im.getdata()).count)
        return sum(abs(p - base) > 40 for p in im.getdata())

    def shown(self, secs=45):
        """→ 几秒后有字；一直没有是 None。“Starting WenQuest...” 那一行字只有几十个点，不算"""
        t = time.time()
        while time.time() - t < secs:
            time.sleep(1)
            if self.ink() > 400:
                return time.time() - t
        return None

    def gone(self):
        for _ in range(200):
            if not any(w[0] == self.top for w in windows()):
                return
            time.sleep(0.05)

    def run(self, times, how):
        for name in ("p0", "p1"):
            os.makedirs(os.path.join(self.docs, name), exist_ok=True)
            with open(os.path.join(self.docs, name, name + ".kicad_pro"), "w", encoding="utf-8") as f:
                json.dump({}, f)
        self.icon()
        home = self.top
        self.editor()
        first, blank, slow = self.shown(90), 0, []
        self.shot("第一次")
        print("第一次：", first, flush=True)
        if first is None:
            self.fail("第一次打开面板就没有字")
        rnd = random.Random(1)
        for i in range(times):
            gap = rnd.choice((0, 0.2, 0.5, 1, 2, 4))
            if how == "close":
                user32.PostMessageW(self.top, WM_CLOSE, 0, 0)
                self.gone()
                time.sleep(gap)
                self.top = home
                self.launcher(ENTRY if self.version >= (1, 3, 0) else "PCB Editor")
            else:
                name = "p{}".format(i % 2)
                self.top = home
                user32.SetForegroundWindow(home)
                time.sleep(1)
                pyautogui.hotkey("ctrl", "o")
                time.sleep(2)
                pyautogui.write(os.path.join(self.docs, name, name + ".kicad_pro"), interval=0.02)
                pyautogui.press("enter")
                self.until(name + " \u2014 ")
                time.sleep(gap)
                self.launcher("PCB Editor")
            self.until("PCB")
            user32.ShowWindow(self.top, 3)
            user32.SetForegroundWindow(self.top)
            if self.pw:
                try:
                    self.met.clear()
                    self.panel(self.pw)
                except SystemExit as e:
                    print("   调试口：", e)
            got = self.shown()
            said = "白的" if got is None else "{:.0f} 秒".format(got)
            print("{:2d} 隔 {} 秒再开：{}".format(i + 1, gap, said), flush=True)
            if got is None:
                blank += 1
                self.shot("白了")
            else:
                slow.append(got)
        print("开关 {} 次，白了 {} 次，最慢 {:.0f} 秒".format(times, blank, max(slow or [0])))
        if blank:
            raise SystemExit("面板会白")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[4] == "cdp":
        with sync_playwright() as Again.pw:
            Again(*sys.argv[1:3]).run(int(sys.argv[3]), "cdp")
    else:
        Again(*sys.argv[1:3]).run(int(sys.argv[3]), sys.argv[4])
