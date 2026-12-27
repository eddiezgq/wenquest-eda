# -*- coding: utf-8 -*-
"""python desktop/wq_desktop [--work 文件夹] [--no-browser] [--parent 进程号]

python desktop/wq_desktop --library bom 物料表.csv --out 文件夹    （建库命令，见帮助“建自己的器件库”）

KiCad 自带的 Python 不认 PYTHONPATH，所以按文件夹跑。

启动后打印一行 JSON：{"url": 面板地址}。KiCad 里的面板和测试都读这一行。"""

from __future__ import annotations

import argparse
import json
import locale
import os
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [p for p in (os.path.join(ROOT, "desktop"), ROOT, os.path.join(ROOT, "lib")) if os.path.isdir(p)]

from wq_desktop import bridge, core, service  # noqa: E402


def default_work():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "WenQuestEDA")


def alive(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
    import ctypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0x102  # 还没结束
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def follow(pid, every=2.0):
    """KiCad 关了，引擎跟着退，不留在后台"""
    while alive(pid):
        time.sleep(every)
    os._exit(0)


def own_tools():
    """安装包把 ngspice、CalculiX、布线器和 Java 放在 tools/ 里；放到最前面，不用电脑上别的版本"""
    t = os.path.join(ROOT, "tools")
    have = [
        p
        for p in (os.path.join(t, "ngspice"), os.path.join(t, "ccx"), os.path.join(t, "java", "bin"))
        if os.path.isdir(p)
    ]
    if os.name == "nt":
        have.append(os.path.dirname(sys.executable))  # kicad-cli
        # 引擎用 pythonw（没有黑窗口）；它叫起来的脚本用 python，下面再叫的命令行程序才跟着不弹窗
        os.environ["WQEDA_KICAD_PYTHON"] = os.path.join(os.path.dirname(sys.executable), "python.exe")
    os.environ["PATH"] = os.pathsep.join(have + [os.environ.get("PATH", "")])
    jar = os.path.join(t, "freerouting.jar")
    if os.path.isfile(jar):
        os.environ["FREEROUTING_JAR"] = jar


def speak_utf8():
    """英文 Windows 的默认编码写不了中文，中文 Windows 的写不全；自己和叫起来的程序一律用 UTF-8"""
    os.environ["PYTHONUTF8"], os.environ["PYTHONIOENCODING"] = "1", "utf-8"
    for s in (sys.stdout, sys.stderr):  # pythonw 没有接管道时是 None
        if s is not None:
            s.reconfigure(encoding="utf-8", errors="replace")


def quiet_children():
    """Windows 上引擎没有窗口，它叫起来的命令行程序也不许弹黑窗口"""
    if os.name != "nt":
        return
    old = subprocess.Popen.__init__

    def init(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        old(self, *a, **k)

    subprocess.Popen.__init__ = init


def release():
    try:
        with open(core.RELEASE, encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def library(argv):
    """开始菜单里的建库命令：和 python -m wqeda.library 一样，器件库缺省就是面板用的那个文件夹"""
    from wqeda.library import __main__ as lib

    if not os.environ.get("WQEDA_LANG"):  # 跟电脑语言走；中文以外都用英文
        here = (locale.getlocale()[0] or "").lower()
        os.environ["WQEDA_LANG"] = "zh" if here.startswith(("zh", "chinese")) else "en"
    mine = core.Core(default_work()).lib_folder()
    if argv and argv[0] in lib.USES_LIB and lib.USES_LIB[argv[0]] not in argv:
        argv = [*argv, lib.USES_LIB[argv[0]], mine]
    return lib.main(argv)


def main():
    speak_utf8()
    if sys.argv[1:2] == ["--library"]:
        return library(sys.argv[2:])
    ap = argparse.ArgumentParser(prog="wq_desktop")
    ap.add_argument("--work", default=default_work())
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--parent", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    own_tools()
    quiet_children()
    os.environ.setdefault("WQEDA_NO_GLB", "1")  # 网页看三维用的文件，桌面版不出（KiCad 自己能看三维）
    srv, _, url = service.make_server(core.Core(a.work, bridge.connect, release()))
    print(json.dumps({"url": url}), flush=True)
    if a.parent:
        threading.Thread(target=follow, args=(a.parent,), daemon=True).start()
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
