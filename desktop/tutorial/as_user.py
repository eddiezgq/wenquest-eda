# -*- coding: utf-8 -*-
"""当一回用户：装好的问渠电子，从桌面图标打开，用真鼠标、真键盘走完 Eddie 12-27 走的那条路。

    python as_user.py <安装文件夹> <截图文件夹>

新建工程 → PCB 编辑器 → 放例子 → 出板子（中途换一次语言）→ 确认 → 打开这块板 → 检查 → 打包。
不预先填设置、不替引擎开 UTF-8、不直接开 pcbnew.exe。1.3.0 起改从启动页的问渠入口进，不建工程。
调试口只用来问“按钮在屏幕上哪里、面板上写着什么”。没有真授权码：先看见门锁着，再把门拿掉。"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

import pyautogui
from playwright.sync_api import sync_playwright
from record import ENTRY, PORT, Show, user32, windows

BOARD = "drive-36v"
OTHERS = ("mc-comm", "remote-io", "drive-60v")  # greenhouse 单独走，它有工厂的问题单


class User(Show):
    def __init__(self, root, out):
        self.root, self.out, self.n = root, out, 0
        self.proc = self.page = None
        self.met = set()  # 见过的面板：窗口越开越多，别认错
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(root, "wenquest", "desktop", "RELEASE"), encoding="utf-8") as f:
            self.version = tuple(int(x) for x in f.read().strip().split("."))
        import ctypes

        b = ctypes.create_unicode_buffer(300)
        ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, b)
        self.docs = b.value

    def shot(self, name):
        self.n += 1
        pyautogui.screenshot(os.path.join(self.out, "{:02d}-{}.png".format(self.n, name)))
        print("{:02d} {}".format(self.n, name), flush=True)

    def fail(self, why):
        self.shot("不对")
        for d in glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "WenQuestEDA", "**", "草稿"), recursive=True):
            shutil.copytree(d, os.path.join(self.out, "草稿"), dirs_exist_ok=True)  # 出的板子带回来看
        raise SystemExit(why)

    def tops(self):
        """KiCad 的顶层窗口，标题 → 句柄"""
        pids = {w[4] for w in windows() if ENTRY in w[2] and w[1].startswith("wx")}
        return [w for w in windows() if w[4] in pids and w[2]]

    def until(self, title, secs=90):
        """等标题里有 title 的窗口能用；中间问什么就按回车（缺省的就是推荐的），问过什么都记下"""
        asked = []
        for _ in range(secs):
            time.sleep(1)
            for w in self.tops() or [w for w in windows() if "KiCad Settings" in w[2]]:
                if title in w[2] and user32.IsWindowEnabled(w[0]):
                    time.sleep(2)
                    if user32.IsWindowEnabled(w[0]):
                        if asked:
                            print("   KiCad 问了：", asked, flush=True)
                        self.top = w[0]
                        return asked
            mine = {w[4] for w in self.tops()} | {w[4] for w in windows() if "KiCad Settings" in w[2]}
            ask = [w for w in windows() if w[4] in mine and (w[1] == "#32770" or w[1].startswith("wxWindow"))]
            ask = [w for w in ask if w[2] and ENTRY not in w[2] and "\u2014" not in w[2] and "Loading" not in w[2]]
            ask = [w for w in ask if user32.IsWindowEnabled(w[0])]
            if ask:
                self.shot("问 " + "".join(c for c in ask[0][2] if c.isalnum() or c == " "))
                asked.append(ask[0][2])
                user32.SetForegroundWindow(ask[0][0])
                time.sleep(0.5)
                pyautogui.press("enter")
                time.sleep(1)
        self.fail("等不到窗口：{}；现在有 {}".format(title, [w[2] for w in windows() if w[2]]))

    def launcher(self, label):
        """点启动页上的一项：名字左边的大图标"""
        user32.SetForegroundWindow(self.top)
        time.sleep(0.5)
        r = next((w[3] for w in windows(self.top) if w[2] == label), None)
        if not r:
            self.fail("启动页上没有 " + label)
        pyautogui.moveTo(r[0] - 30, r[3], duration=0.6)
        pyautogui.click()

    def panel(self, pw):
        for _ in range(60):
            try:
                self.browser = pw.chromium.connect_over_cdp("http://127.0.0.1:{}".format(PORT))
                here = [p for c in self.browser.contexts for p in c.pages if "127.0.0.1" in p.url]
                self.page = next(p for p in here if p.url not in self.met)
                self.met.add(self.page.url)
                time.sleep(2)
                return
            except Exception:  # noqa: BLE001 —— 还没起来
                time.sleep(1)
        self.fail("面板没出来")

    def seen(self, sel):
        return self.page.evaluate(
            """s=>{const r=document.querySelector(s).getBoundingClientRect();
            return r.height>0&&r.top>=0&&r.bottom<=innerHeight}""",
            sel,
        )

    def icon(self):
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = "--remote-debugging-port={}".format(PORT)
        for k in ("PYTHONUTF8", "PYTHONIOENCODING"):
            os.environ.pop(k, None)
        links = [os.path.join(os.environ["PUBLIC"], "Desktop", n) for n in ("问渠电子.lnk", "WenQuest Electronics.lnk")]
        link = next((x for x in links if os.path.isfile(x)), None) or self.fail("桌面上没有图标")
        print("桌面图标：", os.path.basename(link))
        os.startfile(link)
        self.until(ENTRY)
        user32.ShowWindow(self.top, 3)
        time.sleep(2)
        self.shot("启动页")

    def editor(self):
        if self.version >= (1, 3, 0):
            self.launcher(ENTRY)
            asked = self.until("PCB")
            if asked:
                self.fail("点了入口还问：{}".format(asked))
        else:
            pyautogui.hotkey("ctrl", "n")
            time.sleep(3)
            self.shot("新建工程")
            pyautogui.write(os.path.join(self.docs, "11"), interval=0.03)
            pyautogui.press("enter")
            self.until("11 \u2014")
            self.shot("工程建好")
            self.launcher("PCB Editor")
            self.until("PCB Editor")
        user32.ShowWindow(self.top, 3)
        user32.SetForegroundWindow(self.top)
        time.sleep(3)

    def go(self):
        with sync_playwright() as pw:
            self.icon()
            self.editor()
            self.panel(pw)
            self.shot("面板锁着")
            if not self.page.locator("#code").is_visible():
                self.fail("没填授权码，面板却没锁")
            # 没有真授权码：关掉，把门拿掉，再从头打开一次，正好也是“第二次打开”
            os.system("taskkill /F /T /IM kicad.exe >nul")
            time.sleep(4)
            os.remove(os.path.join(self.root, "wenquest", "desktop", "RELEASE"))
            self.icon()
            if self.version >= (1, 3, 0):
                self.launcher(ENTRY)
            else:
                self.launcher("PCB Editor")
            self.until("PCB")
            user32.ShowWindow(self.top, 3)
            user32.SetForegroundWindow(self.top)
            self.panel(pw)
            self.shot("面板开了")
            print("面板语言按钮：", self.page.inner_text("#lang"))
            self.make(BOARD)
            self.look(pw)
            if self.version >= (1, 3, 0):
                self.rest(pw)

    def make(self, name, folder=None):
        self.name = name
        self.page.select_option("#ex", name)
        self.click("#play")
        self.page.wait_for_selector("#out .end", timeout=60000)
        self.made_en = self.page.inner_text("#lang") != "EN"
        self.click("#out button.go", 3)
        self.shot("点了出板子")
        said, job = self.page.inner_text("#out button.go"), self.page.inner_text("#job")
        print("   按钮：", said, "｜ 顶上：", job)
        if "0:0" not in said or not job or not self.seen("#job"):
            self.fail("点了出板子，看不出它在做")
        self.click("#lang", 2)  # Eddie 做到一半换了语言
        if "0:" not in self.page.inner_text("#out button.go") or not self.page.locator("#out button.go").is_disabled():
            self.fail("换语言以后，按钮看着像没在做")
        self.shot("做着的时候换语言")
        t = time.time()
        while not self.page.locator("#cf").count():
            time.sleep(3)
            now = self.page.locator("#out button.go")
            if now.count() and now.is_enabled() and not self.page.locator("#cf").count():
                self.fail("板子没出成：" + self.page.inner_text("#job"))
            if time.time() - t > 3000:
                self.fail("50 分钟还没出来")
        print("   出板子 {:.0f} 秒：{}".format(time.time() - t, self.page.inner_text("#job")))
        self.shot("板子出来了")
        print("   工程文件夹缺省：", self.page.input_value("#cf"))
        if self.version >= (1, 3, 0) and self.page.input_value("#cf").endswith("kicad"):
            self.fail("缺省把新板子塞进了上一块板子的文件夹")
        if folder or not self.page.input_value("#cf"):
            self.page.fill("#cf", "")
            self.type("#cf", folder or self.docs)
        self.type("#cp", "Eddie")
        self.click("#out button.go", 3)
        said = self.page.inner_text("#job")
        self.shot("确认")
        found = re.search(r"[A-Z]:\\.*\.kicad_pcb", said)
        self.file = found and found.group()
        if not found or not os.path.isfile(self.file):
            self.fail("确认以后没给出板子文件：" + said + self.page.inner_text("#msg"))

    def open_it(self, pw):
        """1.3.0 起面板上有“打开这块板”；以前只能回启动页开它的工程（编辑器菜单里没有“打开”）"""
        if self.page.locator("#openit").count():
            self.says = self.page.inner_text("#lang")
            self.click("#openit", 5)
            others = [w for w in windows() if w[1].startswith("wx") and self.name in w[2]]
            for _ in range(60):
                if others:
                    break
                time.sleep(1)
                others = [w for w in windows() if w[1].startswith("wx") and self.name in w[2]]
            if not others:
                self.fail("点了打开这块板，没有新窗口")
            self.top = others[0][0]
            user32.ShowWindow(self.top, 3)
            user32.SetForegroundWindow(self.top)
            self.panel(pw)  # 新窗口有自己的面板
            if self.page.inner_text("#lang") != self.says:
                self.fail("新窗口的语言和前一个窗口不一样")
            return
        self.top = next(w[0] for w in self.tops() if ENTRY in w[2])
        user32.SetForegroundWindow(self.top)
        time.sleep(1)
        pyautogui.hotkey("ctrl", "o")
        time.sleep(3)
        self.shot("回启动页开工程")
        pyautogui.write(self.file.replace(".kicad_pcb", ".kicad_pro"), interval=0.02)
        pyautogui.press("enter")
        self.until(BOARD + " \u2014 ")
        self.launcher("PCB Editor")
        self.until("PCB Editor")
        user32.ShowWindow(self.top, 3)
        self.met.clear()  # 同一个程序里换工程，面板还是那一个
        self.panel(pw)

    def look(self, pw):
        self.open_it(pw)
        time.sleep(5)
        self.shot("板子在编辑器里")
        self.click("#t-check")
        self.click("#run", 1)
        self.page.wait_for_selector("#rows .sum", timeout=300000)
        self.shot("检查")
        nums = self.page.locator("#rows .sum").inner_text().split()
        print("   检查：", " ".join(nums))
        if nums[0] != "0":
            self.fail("检查有不通过")
        self.click("#t-export")
        if self.version < (1, 3, 0):  # 以前要自己填；1.3.0 起留空就用打开的这块
            self.type("#efile", self.file)
        self.click("#pack", 1)
        self.page.wait_for_selector("#packed .say", timeout=300000)
        self.shot("打包")
        if self.version >= (1, 3, 0) and self.page.evaluate("document.documentElement.scrollWidth>innerWidth"):
            self.fail("面板被撑宽了")
        said = self.page.inner_text("#packed")
        print("   打包：", said.replace("\n", " ｜ ")[:600])
        made = [os.path.join(d, n) for d, _, ns in os.walk(os.path.dirname(os.path.dirname(self.file))) for n in ns]
        packs = [p for p in made if p.endswith(".zip")]
        if not packs:
            self.fail("没有资料包")
        with zipfile.ZipFile(packs[0]) as z:
            if z.testzip():
                self.fail("资料包坏了")
            print("   资料包：", os.path.basename(packs[0]), json.dumps(z.namelist(), ensure_ascii=False))
        if self.version >= (1, 3, 0):
            self.english()

    def english(self):
        """英文界面再导出一遍：包名、文件名不该有中文；板上定位点的字跟出板子时的语言走"""
        back = self.page.inner_text("#lang") == "EN"  # 按钮写 EN：现在是中文
        if back:
            self.click("#lang", 1)
        self.click("#pack", 1)
        self.page.wait_for_selector("#packed .say:has-text('-package.zip')", timeout=300000)
        self.shot("英文打包")
        folder = os.path.dirname(os.path.dirname(self.file))
        board = os.path.splitext(os.path.basename(self.file))[0]  # 同名的会叫 -2，不一定是例子的名字
        with zipfile.ZipFile(os.path.join(folder, board + "-package.zip")) as z:
            odd = [n for n in [*z.namelist(), *os.listdir(os.path.join(folder, "mfg"))] if not n.isascii()]
        if odd:
            self.fail("英文界面导出的文件名里还有中文：{}".format(odd))
        with open(self.file, encoding="utf-8") as f:
            words = set(re.findall('"(定位点|Fiducial)"', f.read()))
        print("   英文包：文件名没有中文；定位点写的是", words or "没有定位点")
        kicad = os.path.dirname(self.file)
        zh = []
        for n in os.listdir(kicad) if self.made_en else []:  # 用英文界面出的：原理图、电路板里都不该有中文
            if n.endswith((".kicad_sch", ".kicad_pcb", ".kicad_sym")) or n == "sym-lib-table":
                with open(os.path.join(kicad, n), encoding="utf-8") as f:
                    zh += [(n, x.strip()[:80]) for x in f if re.search("[\u4e00-\u9fff]", x)]
        print("   图是", "英文界面出的，里面的中文：{}".format(zh[:5] or "没有") if self.made_en else "中文界面出的")
        if zh:
            self.fail("英文界面出的图里还有中文：{}".format(zh[:20]))
        if words - {"Fiducial" if self.made_en else "定位点"}:
            self.fail("定位点的字和出板子时的语言不一样：{}".format(words))
        if back:
            self.click("#lang", 1)

    def said(self):
        return " ｜ ".join(x for x in (self.page.inner_text("#msg"), self.page.inner_text("#job")) if x)

    def rest(self, pw):
        """主路以外的按钮，每个都点一下（12-28）"""
        self.click("#t-check")
        self.locate("#rows .list li .head button", "检查里的定位")
        # 器件库
        self.click("#t-lib")
        self.page.wait_for_selector("#parts li", timeout=60000)
        every = self.page.locator("#parts li").count()
        self.type("#find", "ir21")
        some = self.page.locator("#parts li").count()
        self.shot("器件库")
        print("   器件库：全部 {}，搜 ir21 剩 {}".format(every, some))
        if not 0 < some < every:
            self.fail("器件库搜不了")
        # 帮助：在浏览器里打开
        self.click("#help", 10)
        now = [w[2] for w in windows() if w[1].startswith(("Chrome_WidgetWin", "MozillaWindow")) and w[2]]
        self.shot("帮助")
        print("   浏览器窗口：", now)
        if not any("问渠电子帮助" in t or "WenQuest Electronics help" in t for t in now):
            self.fail("点了帮助，浏览器没打开帮助：" + self.said())
        for exe in ("msedge.exe", "chrome.exe"):
            os.system("taskkill /F /IM {} >nul 2>nul".format(exe))  # 面板用的是 msedgewebview2.exe，不受影响
        time.sleep(2)
        user32.SetForegroundWindow(self.top)
        # 没密钥、密钥不对
        self.click("#t-design")
        print("   没密钥时：", self.page.inner_text("#ainow"), "；按钮能点：", self.page.locator("#ask").is_enabled())
        # 说不清楚的、做不了的
        for k in ("no-numbers", "ethernet"):
            self.page.select_option("#ex", k)
            self.click("#play", 4)
            self.shot("例子 " + k)
            print("   {}：".format(k), self.page.inner_text("#out").replace("\n", " ｜ ")[:300])
            if self.page.locator("#make").count():
                self.fail(k + " 不该能出板子")
        # 工厂问题单，放进带中文和空格的路径
        self.board("greenhouse", "C:\\我的 工程", pw)
        self.click("#t-check")
        self.click("#ifile", 3)
        self.shot("选问题单")
        self.paste(os.path.join(self.root, "wenquest", "examples", "demo", "样例", "温室控制_问题单.json"))
        pyautogui.press("enter")
        try:
            self.page.wait_for_selector("#issue .head", timeout=60000)
        except Exception:  # noqa: BLE001 —— 看它说了什么
            self.fail("问题单没打开：" + self.said())
        print("   问题单：", self.page.inner_text("#issue").replace("\n", " ｜ ")[:300])
        self.locate("#issue .head button", "问题单的定位")
        power = os.path.join(self.root, "wenquest", "examples", "ai-design", "power.yaml")
        for name in OTHERS + (("psu-3",) if os.path.exists(power) else ()):  # 旧版没有电源板的例子
            self.board(name, "C:\\我的 工程", pw)

    def paste(self, text):
        with open("clip.txt", "w", encoding="utf-8") as f:
            f.write(text)
        cmd = "Set-Clipboard (Get-Content clip.txt -Raw -Encoding UTF8)"
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], check=True)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(1)

    def locate(self, sel, what):
        if not self.page.locator(sel).count():
            self.fail(what + "没有按钮：" + self.said())
        self.click(sel, 4)
        self.shot(what)
        print("   {}：".format(what), self.said())
        if not re.search(r"[A-Z]+\d+", self.page.inner_text("#msg")):
            self.fail(what + "没选中器件")

    def board(self, name, folder, pw):
        """再出一块：每块都在新窗口里打开，旧窗口留着，像真用户那样越开越多"""
        os.makedirs(folder, exist_ok=True)
        self.click("#t-design")
        self.make(name, folder)
        self.look(pw)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    User(*sys.argv[1:]).go()
    print("走完了")
