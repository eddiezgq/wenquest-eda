# -*- coding: utf-8 -*-
"""docs/帮助/*.md（中英对照）→ 中文、英文各一页网页帮助：python3 desktop/help/build.py（要 pip install markdown）

生成 desktop/help/zh、desktop/help/en，跟安装包走，面板上点“帮助”就开；官网 /help/wqeda/ 用同一份，
加 --web <文件夹> 时另带教程和演示视频（media/ 由官网仓库放）；再加 --cn 是国内站的，只写国内用的模型。

对照的写法只有四种，缺哪一种语言就报错，不会漏译：
  标题、表头、第一列、图说明：中文 / English
  表格：| … | 中文 | English |
  段落：一行中文，下一行 *English*
  列表：中文 *English*"""

from __future__ import annotations

import html
import os
import re
import shutil
import sys

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "帮助")
PAGES = [
    ("install", "问渠电子桌面版.md"),
    ("design", "用一段话设计电路板.md"),
    ("company", "企业版_从需求到投产资料.md"),
    ("library", "建自己的器件库.md"),
    ("lab", "教学实验_从一句话到一块板.md"),
]
PAIR = re.compile(r"^(.*?)\s*(?<!\*)\*(?!\*)(.+)(?<!\*)\*(?!\*)$")
HAN = re.compile("[\u4e00-\u9fff]")
NAMES = {  # 命令例子里由用户自己起的名字
    "物料表.csv": "bom.csv",
    "对库结果": "bom-result",
    "规格书.pdf": "datasheet.pdf",
    "厂家": "Maker",
    "读2N7002": "read-2N7002",
}
WORDS = {
    "zh": {
        "title": "问渠电子帮助", "brand": "问渠电子", "other": "English", "nav": "目录", "video": "先看视频",
        "tutorial": "教程：从例子到资料包", "power": "教程：做一块电源板",
        "demo": "演示：从一句话到虚拟工厂",
        "note": "画面是真实操作，等待的地方加快了；配音是 AI 合成的。",
    },
    "en": {
        "title": "WenQuest Electronics help", "brand": "WenQuest Electronics", "other": "中文", "nav": "Contents",
        "video": "Watch first", "tutorial": "Tutorial: from an example to a production package",
        "power": "Tutorial: make a power board",
        "demo": "Demo: from one sentence to a virtual factory",
        "note": "Real recordings with the waiting sped up. The voice is AI-generated.",
    },
}  # fmt: skip


def pick(text, lang, where):
    """“中文 / English” 取一种"""
    if " / " not in text:
        if HAN.search(text):
            raise SystemExit("缺英文：{}：{}".format(where, text))
        return text
    zh, en = text.split(" / ", 1)
    return zh if lang == "zh" else en


def one(text, lang, where):
    """把一篇对照的 markdown 变成一种语言的"""
    out, lines, i, code, head = [], text.split("\n"), 0, False, None
    while i < len(lines):
        s = lines[i]
        i += 1
        if s.startswith("```"):
            code = not code
        if code and lang == "en":  # 命令里由用户自己起的名字
            for a, b in NAMES.items():
                s = s.replace(a, b)
        if code or s.startswith("```") or not s.strip():
            out.append(s)
            head = None if not s.strip() else head
            continue
        if s.startswith("|"):
            c = [x.strip() for x in s.strip("|").split("|")]
            if head is None:
                head = c
                if c[-2:] != ["中文", "English"]:
                    raise SystemExit("表头最后两列要是“中文 | English”：{}：{}".format(where, s))
                first = [pick(x, lang, where) for x in c[:-2]]
                out.append("| " + " | ".join([*first, "" if first else " "]) + " |")
            elif set(s) <= set("|- "):
                out.append("| " + " | ".join(["---"] * (len(c) - 1)) + " |")
            else:
                if len(c) != len(head) or not c[-1] or not c[-2]:
                    raise SystemExit("这一行缺一格：{}：{}".format(where, s))
                first = [pick(x, lang, where) for x in c[:-2]]
                out.append("| " + " | ".join([*first, c[-2 if lang == "zh" else -1]]) + " |")
            continue
        m = re.match(r"^(#+ |!\[)(.*?)(\]\(.*\))?$", s)
        if m:
            tail = (m[3] or "").replace("图/zh-", "img/" + lang + "-")
            out.append(m[1] + pick(m[2], lang, where) + tail)
            continue
        m = re.match(r"^(> |- |\d+\. )?(.*)$", s)
        lead, body = m[1] or "", m[2]
        p = PAIR.match(body)
        if p and p[1]:
            zh, en = p[1], p[2]
        elif not p and i < len(lines) and (q := PAIR.match(lines[i].removeprefix(lead))) and not q[1]:
            zh, en = body, q[2]
            i += 1
        else:
            raise SystemExit("这一段不是中英成对的：{}：{}".format(where, s))
        out.append(lead + (zh if lang == "zh" else en))
    return "\n".join(out)


with open(os.path.join(HERE, "style.css"), encoding="utf-8") as _f:
    CSS = _f.read()


# 国内版安装包、国内站的说法：只讲国内用的模型；中文页也不用广告法不许的字眼。对不上就报错，不会悄悄漏
CN = {}
CN["zh"] = [
    ("在中国用 DeepSeek，在美国用 Claude。", "国内用 DeepSeek。"),
    ("我们用 `claude-sonnet-5-6` 实测，一次 2 到 6 美分。", "具体多少，看你选的模型和需求长短。"),
    ("第一次打开", "首次打开"),
    ("第一块板", "首块板"),
    ("第一个的结果", "前一个的结果"),
    ("弄坏第一处", "先弄坏一处"),
    ("弄坏第二处", "再弄坏一处"),
]
CN["en"] = [
    ("get your own key: Claude in the US, DeepSeek in China.", "get your own key. Use DeepSeek."),
    (
        "In our tests with `claude-sonnet-5-6`, one design cost 2 to 6 US cents.",
        "The cost depends on the model you choose and the length of the request.",
    ),
]


def page(lang, web=False, cn=False):
    w, nav, body, used = WORDS[lang], [], [], set()
    for key, name in PAGES:
        with open(os.path.join(DOCS, name), encoding="utf-8") as f:
            md = one(f.read(), lang, name)
        for a, b in CN[lang] if cn else ():
            used |= {a} if a in md else set()
            md = md.replace(a, b)
        title = re.match(r"# (.*)", md)[1]
        nav.append('<li><a href="#{}">{}</a></li>'.format(key, html.escape(title)))
        h = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
        fig = r'<figure><img src="\2" alt="\1" loading="lazy"><figcaption>\1</figcaption></figure>'
        h = re.sub(r'<p><img alt="(.*?)" src="(.*?)" ?/?></p>', fig, h)
        h = re.sub(r"<thead>.*?</thead>", "", h, flags=re.S)
        h = re.sub(r"<table>(?=\s*<tbody>\s*<tr>\s*<td>\d+</td>)", '<table class="num">', h)
        body.append('<section id="{}">\n{}\n</section>'.format(key, h))
    if cn and len(used) != len(CN[lang]):
        raise SystemExit("国内站要换的这几句找不到了：{}".format([a for a, _ in CN[lang] if a not in used]))
    if web:
        v = "".join(
            '<figure><video controls preload="none" poster="../media/{f}-{l}.jpg" src="../media/{f}-{l}.mp4"></video>'
            "<figcaption>{t}</figcaption></figure>".format(f=k + "-cn" if cn else k, l=lang, t=w[k])
            for k in ("tutorial", "power", "demo")  # 国内站用 -cn 的三段，画面里只有国内模型的名字
        )
        body.insert(0, '<section id="video"><h1>{}</h1>{}<p>{}</p></section>'.format(w["video"], v, w["note"]))
        nav.insert(0, '<li><a href="#video">{}</a></li>'.format(w["video"]))
    other = "en" if lang == "zh" else "zh"
    link = "" if cn and web else '<a class="lang" href="../{}/index.html">{}</a>'.format(other, w["other"])
    return """<!doctype html>
<html lang="{hl}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="icon" href="data:,"><style>{css}</style></head><body><div class="page">
<aside><b>{brand}</b>{link}
<nav aria-label="{nl}"><ul>{nav}</ul></nav></aside>
<main>{body}</main></div>{tail}</body></html>
""".format(
        hl="zh-CN" if lang == "zh" else "en",
        title=w["title"],
        css=CSS,
        brand=w["brand"],
        link=link,
        nl=w["nav"],
        nav="".join(nav),
        body="\n".join(body),
        tail='<script src="/assist.js" defer></script>' if web else "",  # 官网每一页都要有客服
    )


def main(argv):
    cn = "--cn" in argv
    argv = [x for x in argv if x != "--cn"]
    web = argv[1] if argv[:1] == ["--web"] else None
    for lang in ("zh",) if cn else ("zh", "en"):
        out = os.path.join(web or HERE, lang)
        shutil.rmtree(os.path.join(out, "img"), ignore_errors=True)
        os.makedirs(os.path.join(out, "img"))
        with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(page(lang, bool(web), cn))
        for n in sorted(os.listdir(os.path.join(DOCS, "图"))):
            if n.startswith(lang + "-"):
                shutil.copy2(os.path.join(DOCS, "图", n), os.path.join(out, "img", n))
        print(os.path.join(out, "index.html"))
        if not web:  # 国内版安装包用的，打包时换掉上面那一页（bundle.py --edition cn）
            with open(os.path.join(HERE, "cn-{}.html".format(lang)), "w", encoding="utf-8", newline="\n") as f:
                f.write(page(lang, cn=True))


if __name__ == "__main__":
    main(sys.argv[1:])
