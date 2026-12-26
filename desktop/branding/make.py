# -*- coding: utf-8 -*-
"""由 icon.svg 出图标，盖到 KiCad 源码的同名文件上（python desktop/branding/make.py；要 cairosvg、Pillow）"""

import io
import os
import re

import cairosvg
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "resources", "bitmaps_png")
# KiCad 9.0.9.1 里管理器和“关于”用的图标，名字最后一个数是像素
NAMES = """16_16 16_32 16_dark_16 16_dark_32 24_16 24_24 24_32 24_48 24_64 24_dark_16 24_dark_24 24_dark_32
24_dark_48 24_dark_64 32_32 32_dark_32 48 64 128 256 dark_48 dark_64 dark_128 dark_256""".split()


def png(px):
    return cairosvg.svg2png(url=os.path.join(HERE, "icon.svg"), output_width=px, output_height=px)


def main():
    for n in NAMES:
        with open(os.path.join(OUT, "png", f"icon_kicad_{n}.png"), "wb") as f:
            f.write(png(int(re.search(r"\d+$", n)[0])))
    sizes = [16, 24, 32, 48, 64, 256]
    ims = [Image.open(io.BytesIO(png(s))).convert("RGBA") for s in sizes]
    ims[-1].save(os.path.join(OUT, "icons", "icon_kicad.ico"), sizes=[(s, s) for s in sizes], append_images=ims[:-1])


if __name__ == "__main__":
    main()
