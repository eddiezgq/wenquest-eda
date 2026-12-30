# -*- coding: utf-8 -*-
# ruff: noqa: E501
"""录屏 + 配音 + 字幕 → 成片：python compose.py <录屏文件夹> <kokoro 模型文件夹> <成片.mp4> --lang zh|en

一句话一个镜头：画面比话短就停在最后一帧，话比画面短就等画面放完。声音是 AI 合成的，片尾注明。"""

import argparse
import os
import re
import subprocess
import wave

import numpy as np
import sherpa_onnx as so
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = {"zh": 52, "en": 16}  # 和问渠其他视频同一把声音
SAY = {"zh": {"RS-485": "R S 四八五", "GND": "G N D"}, "en": {"RS-485": "R S four eighty five"}}
# 词库里没有的词，配音会直接跳过不念（“is not verified”少念一个词意思就变了）：在这里补读法；还查不到就报错
WORDS = {
    "wenquest": "w ˈ ɛ n k w ˌ ɛ s t", "kicad": "k ˈ i k ˌ æ d", "routes": "ɹ ˈ u t s", "minutes": "m ˈ ɪ n ə t s",
    "selects": "s ə l ˈ ɛ k t s", "datasheet": "d ˈ A ɾ ə ʃ ˌ i t", "gerbers": "ɡ ˈ ɜ ɹ b ə ɹ z",
    "materials": "m ə t ˈ ɪ ɹ i ə l z", "verified": "v ˈ ɛ ɹ ə f ˌ I d",
    "inputs": "ˈ ɪ n p ˌ ʊ t s", "outputs": "ˈ W t p ˌ ʊ t s", "circuits": "s ˈ ɜ ɹ k ə t s", "errors": "ˈ ɛ ɹ ə ɹ z",
    "terminals": "t ˈ ɜ ɹ m ə n ə l z", "currents": "k ˈ ɜ ɹ ə n t s",
    "opens": "ˈ O p ə n z", "exported": "ɛ k s p ˈ ɔ ɹ t ə d", "programs": "p ɹ ˈ O ɡ ɹ ˌ æ m z", "resistors": "ɹ ə z ˈ ɪ s t ə ɹ z",
}  # fmt: skip
FONT = "Noto Sans CJK SC"
ZOOM = {"top": "crop=1440:810:480:0,", "bottom": "crop=1440:810:480:230,"}  # 面板字小，放大 1.33 倍
TAIL = 3.0  # 话说完最多再等几秒；画面还没完就加快，并在画面上注明
CUT = {"zh": "等待已剪掉", "en": "Wait cut"}
NOTE = {"zh": ("画面加快 {:.1f} 倍", "配音由 AI 合成"), "en": ("Sped up {:.1f}×", "Voice: AI-generated")}


def seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)  # fmt: skip
    return float(r.stdout)


def lexicon(folder, out):
    """英文词库加上 WORDS → (新词库路径, 认得的词)"""
    with open(os.path.join(folder, "lexicon-us-en.txt"), encoding="utf-8") as f:
        rows = f.read().rstrip("\n").split("\n")
    known = {r.split(" ", 1)[0].lower() for r in rows}
    rows += ["{} {}".format(w, p) for w, p in WORDS.items() if w not in known]
    path = os.path.join(out, "lexicon-us-en.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    return path, known | set(WORDS)


def tts(folder, words):
    d = folder.rstrip("/") + "/"
    k = so.OfflineTtsKokoroModelConfig(
        model=d + "model.int8.onnx", voices=d + "voices.bin", tokens=d + "tokens.txt", data_dir=d + "espeak-ng-data",
        dict_dir=d + "dict", lexicon=words + "," + d + "lexicon-zh.txt")  # fmt: skip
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
    ap.add_argument("--script", default="script.yaml")
    a = ap.parse_args()
    with open(os.path.join(HERE, a.script), encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    tmp = a.out + ".parts"
    os.makedirs(tmp, exist_ok=True)
    words, known = lexicon(a.model, tmp)
    voice, t, subs, parts, notes = tts(a.model, words), 0.0, [], [], []
    for i, q in enumerate(doc["shots"]):
        text = q[a.lang]
        spoken = text.replace("“", "").replace("”", "")
        for k, v in SAY[a.lang].items():
            spoken = spoken.replace(k, v)
        lost = [w for w in re.findall(r"[A-Za-z']+", spoken) if w.lower() not in known]
        if lost:
            raise SystemExit("词库里没有，配音会跳过不念，在 WORDS 里补读法：" + "、".join(lost))
        g = voice.generate(spoken, sid=VOICE[a.lang], speed=1.0)
        wav = np.asarray(g.samples, np.float32)
        src = os.path.join(a.shots, q["do"] + ".mp4")
        if q.get("keep"):  # [头几秒, 尾几秒]：中间是等待，剪掉
            whole, (x, y) = src, q["keep"]
            src = os.path.join(tmp, q["do"] + ".mp4")
            flt = "select='lt(t,{})+gt(t,{:.3f})',setpts=N/30/TB".format(x, seconds(whole) - y)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", whole, "-vf", "fps=30," + flt, "-c:v", "libx264",
                            "-crf", "14", "-preset", "veryfast", src], check=True)  # fmt: skip
        talk = len(wav) / g.sample_rate
        raw = seconds(src)
        fast = max(1.0, raw / (talk + 0.4 + TAIL))
        long = max(raw / fast, talk + 0.9) + q.get("hold", 0)  # hold：末帧多停几秒，看清结果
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
        parts.append((src, w, long, fast, ZOOM.get(q.get("zoom"), "")))
        if q.get("note"):
            notes.append((t, t + long, q["note"][a.lang]))
        elif q.get("keep"):
            notes.append((t, t + long, CUT[a.lang]))
        elif fast > 1.15:
            notes.append((t, t + long, NOTE[a.lang][0].format(fast)))
        if i == len(doc["shots"]) - 1:
            notes.append((t, t + long, NOTE[a.lang][1]))
        t += long
    ass = os.path.join(tmp, "sub.ass")
    with open(ass, "w", encoding="utf-8") as f:
        f.write("[Script Info]\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,"
                "OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n"
                "Style: d,{},44,&H00FFFFFF,&H30000000,&H30000000,0,3,10,0,2,60,60,64\n"
                "Style: n,{},30,&H00FFFFFF,&H30000000,&H30000000,0,3,8,0,7,40,40,40\n\n[Events]\nFormat: Start,End,Style,Text\n"
                .format(FONT, FONT))  # fmt: skip
        for x, y, ln in subs:
            f.write("Dialogue: {},{},d,{}\n".format(stamp(x), stamp(y), ln))
        for x, y, ln in notes:
            f.write("Dialogue: {},{},n,{}\n".format(stamp(x), stamp(y), ln))
    cmd, chain, tags = ["ffmpeg", "-y", "-loglevel", "error"], [], ""
    for i, (v, w, d, fast, zoom) in enumerate(parts):
        cmd += ["-i", v, "-i", w]
        chain.append("[{}:v]setpts=PTS/{:.4f},fps=30,{}scale=1920:1080:flags=lanczos,setsar=1,tpad=stop_mode=clone:stop_duration=60,trim=duration={:.3f},"
                     "setpts=PTS-STARTPTS[v{}]".format(2 * i, fast, zoom, d, i))  # fmt: skip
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
