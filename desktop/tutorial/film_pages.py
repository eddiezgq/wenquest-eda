# -*- coding: utf-8 -*-
"""演示视频里网页画的镜头（film.yaml 的 from: page），逐帧拍成 mp4：

    python film_pages.py <board.wrl> <three 的文件夹> <工作文件夹> --lang zh|en [--stills]

board.wrl 是真板子：`kicad-cli pcb export vrml --units mm`（KICAD9_3DMODEL_DIR 指到官方模型；GLB 会丢器件颜色）。
三维先拍一遍存成 frames/，各页、两种语言共用。
three 用 WenQuest 的 factory/digital/web/node_modules/three。--stills 只出每页几张静图，先看再拍。"""

import argparse
import base64
import functools
import http.server
import os
import subprocess
import threading

import yaml
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, FRAMES = 30, 300
GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


def serve(three, model, work):
    class H(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path):
            p = path.split("?")[0]
            for head, base in (("/three/", three), ("/frames/", os.path.join(work, "frames"))):
                if p.startswith(head):
                    return os.path.join(base, p[len(head) :])
            return model if p == "/board.wrl" else os.path.join(HERE, os.path.basename(p))

        def log_message(self, *_):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=HERE))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:{}".format(s.server_port)


def board(b, url, out):
    """真板子转 100°，300 帧，透明底"""
    os.makedirs(out, exist_ok=True)
    todo = [i for i in range(FRAMES) if not os.path.isfile(os.path.join(out, "{:04d}.webp".format(i)))]
    if not todo:
        return
    pg = b.new_page(viewport={"width": 1920, "height": 1080})
    pg.goto(url + "/film_board.html")
    pg.wait_for_function("window.ready", timeout=180000)
    for i in todo:
        data = pg.evaluate("(d) => window.frame(d)", -52 + 100 * i / (FRAMES - 1))
        with open(os.path.join(out, "{:04d}.webp".format(i)), "wb") as f:
            f.write(base64.b64decode(data.split(",")[1]))
    pg.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("three")
    ap.add_argument("work")
    ap.add_argument("--lang", choices=["zh", "en"], required=True)
    ap.add_argument("--stills", action="store_true")
    a = ap.parse_args()
    with open(os.path.join(HERE, "film.yaml"), encoding="utf-8") as f:
        shots = [q for q in yaml.safe_load(f)["shots"] if q.get("from") == "page"]
    out = os.path.join(a.work, "shots-" + a.lang)
    os.makedirs(out, exist_ok=True)
    url = serve(os.path.abspath(a.three), os.path.abspath(a.model), os.path.abspath(a.work))
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=GL)
        board(b, url, os.path.join(a.work, "frames"))
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        for q in shots:
            pg.goto("{}/film_pages.html?p={}&lang={}".format(url, q["do"], a.lang))
            pg.evaluate("document.fonts.ready")
            secs = q["secs"][a.lang]
            if a.stills:
                for i, t in enumerate((secs * 0.45, secs - 0.1)):
                    pg.evaluate("(t) => seek(t)", t)
                    pg.screenshot(
                        path=os.path.join(a.work, "still-{}-{}-{}.jpg".format(a.lang, q["do"], i)),
                        type="jpeg",
                        quality=90,
                    )
                continue
            path = os.path.join(out, q["do"] + ".mp4")
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS),
                   "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
                   "-pix_fmt", "yuv420p", path]  # fmt: skip
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            for i in range(round(secs * FPS)):
                pg.evaluate("(t) => seek(t)", i / FPS)
                p.stdin.write(pg.screenshot(type="jpeg", quality=92))
            p.stdin.close()
            if p.wait():
                raise SystemExit("没拍成：" + path)
            print(path)
        b.close()


if __name__ == "__main__":
    main()
