"""反复开关电路板编辑器，看右边的问渠面板会不会一片白（12-29 走查碰到一次，用户碰上只能重开程序）。

python desktop/tutorial/reopen.py <安装文件夹> <截图放哪> <次数>
不接调试口，和用户的情形一样：只看屏幕上面板那一块有没有字。白了就截图、记一次，接着试。"""

import os
import random
import sys
import time

import pyautogui
from as_user import User
from record import ENTRY, user32, windows

WM_CLOSE = 0x0010


class Again(User):
    def icon(self):
        """从桌面图标打开，不带调试口"""
        os.environ.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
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

    def run(self, times):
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
            user32.PostMessageW(self.top, WM_CLOSE, 0, 0)
            for _ in range(200):
                if not any(w[0] == self.top for w in windows()):
                    break
                time.sleep(0.05)
            gap = rnd.choice((0, 0.2, 0.5, 1, 2, 4))
            time.sleep(gap)
            self.top = home
            self.launcher(ENTRY if self.version >= (1, 3, 0) else "PCB Editor")
            self.until("PCB")
            user32.ShowWindow(self.top, 3)
            user32.SetForegroundWindow(self.top)
            got = self.shown()
            print("{:2d} 隔 {} 秒再开：{}".format(i + 1, gap, "白的" if got is None else "{:.0f} 秒".format(got)), flush=True)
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
    Again(*sys.argv[1:3]).run(int(sys.argv[3]))
