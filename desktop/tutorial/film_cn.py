# -*- coding: utf-8 -*-
"""国内版演示视频：旁白、讲解画面、工厂画面用国际版成片的，只换软件界面的五个镜头。

    python film_cn.py <国际版中文成片> <国内版录屏文件夹> <成片.mp4>

能这样换，是因为两版放的是同一块板子（examples/cn/greenhouse.yaml 和 examples/demo/greenhouse.yaml 的 expect 相同，
tests/test_edition.py 查）。录屏：desktop-tutorial.yml，script=film.yaml，edition=cn。"""

import os
import subprocess
import sys

import yaml
from compose import CUT, FONT, NOTE, ZOOM, seconds, split, stamp

HERE = os.path.dirname(os.path.abspath(__file__))
# 每个镜头在国际版成片里从第几秒到第几秒、话说到第几秒（画面切换和静音处量出来的）
AT = {
    "ask": (9.6, 22.8, 19.7),
    "route": (31.2, 40.3667, 37.3),
    "layout": (40.3667, 49.3, 46.2),
    "pack": (54.7, 65.0, 61.9),
    "issue": (87.3667, 95.8, 92.7),
}
SWITCH = 4.8  # route：先看下面的按钮，点了以后看上面的进度


HEAD = """[Script Info]
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV
Style: d,{0},44,&H00FFFFFF,&H30000000,&H30000000,0,3,10,0,2,60,60,64
Style: n,{0},30,&H00FFFFFF,&H30000000,&H30000000,0,3,8,0,7,40,40,40

[Events]
Format: Start,End,Style,Text
"""  # noqa: E501
FPS = 30


def encode(src, before, flt, frames, path):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *before, "-i", src, "-an", "-vf", flt, "-frames:v", str(frames)]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p"]
    cmd += ["-video_track_timescale", "15360"]
    subprocess.run([*cmd, path], check=True)


def screen(q, src, long, said, tmp):
    """一个软件界面镜头 → 滤镜：剪等待、加快、放大、字幕，和国际版那一段一样长"""
    raw, pre, note = seconds(src), "", None
    if q.get("keep"):
        x, y = q["keep"]
        pre = "fps=30,select='lt(t,{})+gt(t,{:.3f})',setpts=N/30/TB,".format(x, raw - y)
        raw, note = x + y, CUT["zh"]
    fast = max(1.0, raw / long)
    if fast > 1.15:
        note = NOTE["zh"][0].format(fast)
    note = q["note"]["zh"] if q.get("note") else note
    zoom = ZOOM.get(q.get("zoom"), "")
    if q["do"] == "route":
        zoom = "crop=1440:810:480:'if(lt(t,{:.2f}),230,0)',".format(SWITCH / fast)
    ass = os.path.join(tmp, q["do"] + ".ass")
    rows = split(q["zh"], 34)
    at, each = 0.4, (said - 0.4) / sum(map(len, rows))
    with open(ass, "w", encoding="utf-8") as f:
        f.write(HEAD.format(FONT))
        for r in rows:
            f.write("Dialogue: {},{},d,{}\n".format(stamp(at), stamp(at + each * len(r)), r))
            at += each * len(r)
        if note:
            f.write("Dialogue: {},{},n,{}\n".format(stamp(0), stamp(long + 1), note))
    return (
        "{}setpts=PTS/{:.4f},fps=30,{}scale=1920:1080:flags=lanczos,setsar=1,"
        "tpad=stop_mode=clone:stop_duration=60,ass={}".format(pre, fast, zoom, ass)
    )


def main(old, shots, out):
    with open(os.path.join(HERE, "film.yaml"), encoding="utf-8") as f:
        script = {q["do"]: q for q in yaml.safe_load(f)["shots"]}
    tmp, parts = out + ".parts", []
    os.makedirs(tmp, exist_ok=True)

    def add(src, before, flt, frames):
        parts.append(os.path.join(tmp, "{:02d}.mp4".format(len(parts))))
        encode(src, before, flt, frames, parts[-1])

    def keep(a, b):
        if b > a:
            add(old, ["-ss", "{:.4f}".format(a / FPS)], "fps=30,setsar=1", b - a)

    now = 0  # 按帧数算，不攒误差
    for do, (a, b, said) in AT.items():
        a, b, src = round(a * FPS), round(b * FPS), os.path.join(shots, do + ".mp4")
        keep(now, a)
        add(src, [], screen(script[do], src, (b - a) / FPS, said - a / FPS, tmp), b - a)
        now = b
    keep(now, round(seconds(old) * FPS))
    book = os.path.join(tmp, "list.txt")
    with open(book, "w", encoding="utf-8") as f:
        f.writelines("file '{}'\n".format(os.path.abspath(p)) for p in parts)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", book, "-i", old]
    cmd += ["-map", "0:v", "-map", "1:a"]
    subprocess.run([*cmd, "-c", "copy", "-movflags", "+faststart", out], check=True)
    print("{:.1f} 秒 → {}".format(seconds(out), out))


if __name__ == "__main__":
    main(*sys.argv[1:])
