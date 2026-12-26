# -*- coding: utf-8 -*-
# ruff: noqa: E501
"""录屏 + 配音 + 字幕 → 成片：python compose.py <录屏文件夹> <kokoro 模型文件夹> <成片.mp4> --lang zh|en

一句话一个镜头：画面比话短就停在最后一帧，话比画面短就等画面放完。声音是 AI 合成的，片尾注明。"""

import argparse
import os
import subprocess
import wave

import numpy as np
import sherpa_onnx as so
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = {"zh": 52, "en": 16}  # 和问渠其他视频同一把声音
SAY = {"RS-485": "RS 四八五", "KiCad": "Ki CAD"}  # 中文配音的读法
FONT = "Noto Sans CJK SC"


def seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)  # fmt: skip
    return float(r.stdout)


def tts(folder):
    d = folder.rstrip("/") + "/"
    k = so.OfflineTtsKokoroModelConfig(
        model=d + "model.int8.onnx", voices=d + "voices.bin", tokens=d + "tokens.txt", data_dir=d + "espeak-ng-data",
        dict_dir=d + "dict", lexicon=d + "lexicon-us-en.txt," + d + "lexicon-zh.txt")  # fmt: skip
    fst = ",".join(d + n for n in ("date-zh.fst", "number-zh.fst", "phone-zh.fst"))
    model = so.OfflineTtsModelConfig(kokoro=k, num_threads=2)
    return so.OfflineTts(so.OfflineTtsConfig(model=model, rule_fsts=fst, max_num_sentences=1))


def stamp(t):
    return "{:d}:{:02d}:{:05.2f}".format(int(t // 3600), int(t // 60) % 60, t % 60)


def split(text, n):
    """一条字幕最多 n 个字，在标点后断开"""
    out, cur = [], ""
    for ch in text:
        cur += ch
        if len(cur) >= n * 0.55 and ch in "，。；：,.;" or len(cur) >= n and ch == " ":
            out.append(cur.strip())
            cur = ""
    return out + ([cur.strip()] if cur.strip() else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shots")
    ap.add_argument("model")
    ap.add_argument("out")
    ap.add_argument("--lang", choices=["zh", "en"], required=True)
    a = ap.parse_args()
    with open(os.path.join(HERE, "script.yaml"), encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    voice, t, subs, parts = tts(a.model), 0.0, [], []
    tmp = a.out + ".parts"
    os.makedirs(tmp, exist_ok=True)
    for i, q in enumerate(doc["shots"]):
        text = q[a.lang]
        spoken = text.replace("“", "").replace("”", "")
        if a.lang == "zh":
            for k, v in SAY.items():
                spoken = spoken.replace(k, v)
        g = voice.generate(spoken, sid=VOICE[a.lang], speed=1.0)
        wav = np.asarray(g.samples, np.float32)
        src = os.path.join(a.shots, q["do"] + ".mp4")
        talk = len(wav) / g.sample_rate
        long = max(seconds(src), talk + 0.9)
        pad = np.zeros(int(long * g.sample_rate), np.float32)
        at = int(0.4 * g.sample_rate)
        pad[at : at + len(wav)] = wav[: len(pad) - at]
        w = os.path.join(tmp, "{:02d}.wav".format(i))
        with wave.open(w, "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(g.sample_rate)
            f.writeframes((np.clip(pad, -1, 1) * 32767).astype("<i2").tobytes())
        lines = split(text, 34 if a.lang == "zh" else 80)
        n, at = sum(map(len, lines)), t + 0.4
        for ln in lines:
            d = talk * len(ln) / n
            subs.append((at, at + d, ln))
            at += d
        parts.append((src, w, long))
        t += long
    ass = os.path.join(tmp, "sub.ass")
    with open(ass, "w", encoding="utf-8") as f:
        f.write("[Script Info]\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,"
                "OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
                "Style: d,{},44,&H00FFFFFF,&H96000000,&H96000000,0,3,10,0,2,60,60,64\n\n[Events]\nFormat: Start,End,Style,Text\n"
                .format(FONT))  # fmt: skip
        for x, y, ln in subs:
            f.write("Dialogue: {},{},d,{}\n".format(stamp(x), stamp(y), ln))
    cmd, chain, tags = ["ffmpeg", "-y", "-loglevel", "error"], [], ""
    for i, (v, w, d) in enumerate(parts):
        cmd += ["-i", v, "-i", w]
        chain.append("[{}:v]fps=30,scale=1920:1080,setsar=1,tpad=stop_mode=clone:stop_duration=60,trim=duration={:.3f},"
                     "setpts=PTS-STARTPTS[v{}]".format(2 * i, d, i))  # fmt: skip
        tags += "[v{}][{}:a]".format(i, 2 * i + 1)
    chain.append("{}concat=n={}:v=1:a=1[v][s]".format(tags, len(parts)))
    chain.append("[v]ass={}[o]".format(ass.replace("\\", "/").replace(":", "\\:")))
    cmd += ["-filter_complex", ";".join(chain), "-map", "[o]", "-map", "[s]", "-c:v", "libx264", "-crf", "19", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-metadata", "title=" + doc["title"][a.lang],
            "-metadata", "comment=Voice: AI-generated", "-movflags", "+faststart", a.out]  # fmt: skip
    subprocess.run(cmd, check=True)
    print("{:.0f} 秒 → {}".format(t, a.out))


if __name__ == "__main__":
    main()
