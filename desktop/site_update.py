"""上线时改官网仓库里问渠电子的那几样：版本登记、中英帮助、国内帮助、教程视频和封面。只改文件，不提交、不上传。

python3 desktop/site_update.py <WenQuest 仓库> --version 1.3.0 --videos <文件夹> \
    --intl <国际版 .exe 的 sha256>:<字节数> --cn <国内版的>:<字节数>
<文件夹> 里要有 tutorial-、power- 开头的 zh.mp4、en.mp4、cn-zh.mp4 各三段。要 ffmpeg、pip install markdown。
之后照旧：官网仓库里跑 tools/site_cn/check_cn.py、提交、
cn-oss.yml -f product=wqeda、site-static.yml。"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SAVED = "https://github.com/eddiezgq/wenquest-eda/releases/download/v{v}/WenQuestEDA-{v}{cn}-Setup.exe"
# 封面取第几秒：布好的板子铺满画面那一帧。重录后要看一眼
VIDEOS = {
    "tutorial-zh": 72, "tutorial-en": 83, "tutorial-cn-zh": 72,
    "power-zh": 42, "power-en": 46.5, "power-cn-zh": 43.5,
}  # fmt: skip


def register(old, version, intl, cn, date):
    """versions.json 的 wqeda 那一项换成新版。国内地址（url_cn）去掉，等 cn-oss.yml 传完再写回：没传完不许指向旧文件"""
    got = dict(old, version=version, url=SAVED.format(v=version, cn=""), sha256=intl[0], size=intl[1], date=date)
    got["cn"] = {
        "version": version, "url": SAVED.format(v=version, cn="-cn"), "size": cn[1], "sha256": cn[0], "date": date,
    }  # fmt: skip
    return got


def digest(text):
    sha, _, size = text.partition(":")
    if not re.fullmatch("[0-9a-f]{64}", sha) or not size.isdigit():
        raise argparse.ArgumentTypeError("要写成 <64 位小写 sha256>:<字节数>")
    return sha, int(size)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("site")
    a.add_argument("--version", required=True)
    a.add_argument("--videos", required=True)
    a.add_argument("--intl", required=True, type=digest)
    a.add_argument("--cn", required=True, type=digest)
    a = a.parse_args(argv)
    with open(os.path.join(HERE, "..", "wqeda", "VERSION"), encoding="utf-8") as f:
        if f.read().strip() != a.version:
            raise SystemExit("wqeda/VERSION 不是 {}：帮助会写错版本，先切到发布的那个提交".format(a.version))
    missing = [v for v in VIDEOS if not os.path.isfile(os.path.join(a.videos, v + ".mp4"))]
    if missing:
        raise SystemExit("缺视频：{}".format(missing))

    path = os.path.join(a.site, "site", "download", "versions.json")
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    book = json.loads(raw)
    book["wqeda"] = register(book["wqeda"], a.version, a.intl, a.cn, datetime.date.today().isoformat())
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(book, ensure_ascii=False, indent=1) + ("\n" if raw.endswith("\n") else ""))

    build = [sys.executable, os.path.join(HERE, "help", "build.py"), "--web"]
    web = os.path.join(a.site, "site", "help", "wqeda")
    subprocess.run([*build, web], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([*build, tmp, "--cn"], check=True)
        shutil.copy(
            os.path.join(tmp, "zh", "index.html"), os.path.join(a.site, "tools", "site_cn", "help_wqeda", "index.html")
        )
    for v, at in VIDEOS.items():
        to = os.path.join(web, "media", v)
        shutil.copy(os.path.join(a.videos, v + ".mp4"), to + ".mp4")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at), "-i", to + ".mp4", "-frames:v", "1"]
        subprocess.run([*cmd, "-vf", "scale=1280:-1", "-q:v", "4", to + ".jpg"], check=True)
    subprocess.run([sys.executable, os.path.join("tools", "site_cn", "build.py")], cwd=a.site, check=True)


if __name__ == "__main__":
    main()
