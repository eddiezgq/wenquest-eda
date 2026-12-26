# -*- coding: utf-8 -*-
"""python desktop/wq_desktop [--work 文件夹] [--no-browser]（KiCad 自带的 Python 不认 PYTHONPATH，所以按文件夹跑）

启动后打印一行 JSON：{"url": 面板地址}。KiCad 里的面板和测试都读这一行。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [p for p in (os.path.join(ROOT, "desktop"), ROOT, os.path.join(ROOT, "lib")) if os.path.isdir(p)]

from wq_desktop import bridge, core, service  # noqa: E402


def default_work():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "WenQuestEDA")


def main():
    ap = argparse.ArgumentParser(prog="wq_desktop")
    ap.add_argument("--work", default=default_work())
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    os.environ.setdefault("WQEDA_NO_GLB", "1")  # 网页看三维用的文件，桌面版不出（KiCad 自己能看三维）
    srv, _, url = service.make_server(core.Core(a.work, bridge.connect()))
    print(json.dumps({"url": url}), flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
