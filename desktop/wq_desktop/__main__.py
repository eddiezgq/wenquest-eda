# -*- coding: utf-8 -*-
"""python desktop/wq_desktop [--work 文件夹] [--no-browser] [--parent 进程号]

KiCad 自带的 Python 不认 PYTHONPATH，所以按文件夹跑。

启动后打印一行 JSON：{"url": 面板地址}。KiCad 里的面板和测试都读这一行。"""

from __future__ import annotations

import argparse
import json
import os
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


def main():
    ap = argparse.ArgumentParser(prog="wq_desktop")
    ap.add_argument("--work", default=default_work())
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--parent", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    os.environ.setdefault("WQEDA_NO_GLB", "1")  # 网页看三维用的文件，桌面版不出（KiCad 自己能看三维）
    srv, _, url = service.make_server(core.Core(a.work, bridge.connect()))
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
