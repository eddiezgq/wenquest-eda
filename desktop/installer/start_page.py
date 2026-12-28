# -*- coding: utf-8 -*-
"""从启动页走进问渠面板，用真鼠标点（accept.ps1、desktop-build.yml 用）：
    python start_page.py <bin 文件夹> <截图文件夹> <一块现成的 .kicad_pcb> [--engine] [--bare] [--allow=窗口标题]

12-27 Eddie 第一次装就卡在启动页；以前的验收都是直接开 pcbnew.exe，没从这里走过。
走两遍：第一遍没有工程；第二遍工程里已经有板子，不许动它。从打开到编辑器出来，KiCad 不许问任何问题。
--engine：还要看面板的引擎起来了。--bare：裸编出来的、没放软件渲染的，只有“没有 OpenGL”的提示可以按掉。
--allow：再放过一个窗口。
会先清掉问渠的 KiCad 设置，好像第一次打开一样，所以只在 CI 上跑。"""

import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import shutil
import subprocess
import sys
import time

from PIL import ImageGrab

u = ctypes.windll.user32
u.SetProcessDPIAware()
ENTRY = "WenQuest Electronics"  # 和 desktop/patches/0003-start.patch 里的标题一样
CALL = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def text(h):
    b = ctypes.create_unicode_buffer(300)
    u.GetWindowTextW(h, b, 300)
    return b.value


def each(start, *a):
    got = []
    start(*a, CALL(lambda h, _: got.append(h) or True), 0)
    return got


def windows(pid):
    """这个程序看得见的顶层窗口"""
    out = []
    for h in each(u.EnumWindows):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h) and text(h):
            out.append(h)
    return out


def click(label):
    """标题左边那个大图标"""
    r = wt.RECT()
    u.GetWindowRect(label, ctypes.byref(r))
    u.SetCursorPos(r.left - 30, r.bottom)
    time.sleep(0.3)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)


def enter(h):
    u.SetForegroundWindow(h)
    time.sleep(0.3)
    u.keybd_event(13, 0, 0, 0)
    u.keybd_event(13, 0, 2, 0)


def project():
    b = ctypes.create_unicode_buffer(300)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, b)  # “文档”
    for d, _, names in os.walk(b.value):
        if "WenQuest.kicad_pro" in names:
            return os.path.join(d, "WenQuest.kicad_pcb")
    return None


def walk(exe, shot, engine, skip):
    p = subprocess.Popen([exe])
    try:
        clicked, seen, same = 0, [], 0
        for i in range(60):
            time.sleep(3)
            if p.poll() is not None:
                raise SystemExit("kicad.exe 自己退出了：{}".format(p.returncode))
            tops = windows(p.pid)
            now = [text(h) for h in tops]
            if now != seen:
                print(i * 3, "秒", now, flush=True)
                seen, same = now, 0
            same += 1
            if any(t.startswith("WenQuest \u2014 PCB") or t.startswith("WenQuest \u2014 电路板") for t in now) and all(
                u.IsWindowEnabled(h) for h in tops
            ):
                break
            front = [h for h in tops if u.IsWindowEnabled(h)]
            label = [c for h in front for c in each(u.EnumChildWindows, h) if text(c) == ENTRY]
            if label and not clicked:
                time.sleep(2)
                ImageGrab.grab().save(shot + "-1.png")
                u.SetForegroundWindow(u.GetAncestor(label[0], 2))
                click(label[0])
                clicked = 1
            elif front and not label and text(front[0]) in skip:
                enter(front[0])
            elif front and not label and same > 5:  # 停了 15 秒：在等人回答
                ImageGrab.grab().save(shot + "-问了.png")
                raise SystemExit("KiCad 在等人回答：{}".format(text(front[0])))
        else:
            ImageGrab.grab().save(shot + "-没开.png")
            raise SystemExit("点了入口，电路板编辑器没开" if clicked else "启动页上没有问渠的入口")
        time.sleep(15)
        ImageGrab.grab().save(shot + "-2.png")
        top = text(u.GetForegroundWindow())
        if "PCB" not in top and "电路板" not in top:
            raise SystemExit("编辑器开了，但被挡在后面，最前面是：" + top)
        if engine:
            q = "Get-CimInstance Win32_Process -Filter 'ParentProcessId={}' | % CommandLine".format(p.pid)
            kids = subprocess.run(["powershell", "-NoProfile", "-Command", q], capture_output=True).stdout
            if b"wq_desktop" not in kids:
                raise SystemExit("编辑器开了，面板的引擎没起来")
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        time.sleep(5)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def skips(rest):
    more = [r[8:] for r in rest if r.startswith("--allow=") and r[8:]]
    return more + (["Information", "Warning"] if "--bare" in rest else [])


def main(bin_, shots, sample, *rest):
    exe, opt = os.path.join(bin_, "kicad.exe"), ("--engine" in rest, skips(rest))
    if not os.environ.get("CI"):
        raise SystemExit("只在 CI 上跑：它会清掉问渠的 KiCad 设置")
    if project():
        raise SystemExit("这台机器上已经有 WenQuest 工程，走不成“第一次”")
    shutil.rmtree(os.path.join(os.environ["APPDATA"], "WenQuestEDA", "9.0"), ignore_errors=True)
    walk(exe, os.path.join(shots, "start-first"), *opt)
    board = project()
    if not board or not os.path.isfile(board):
        raise SystemExit("工程没有建好")
    print("工程：", os.path.dirname(board))
    shutil.copyfile(sample, board)
    before = digest(board)
    walk(exe, os.path.join(shots, "start-again"), *opt)
    if digest(board) != before:
        raise SystemExit("第二次点入口改动了已有的板子")
    print("从启动页走进面板：两遍都对")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:])
