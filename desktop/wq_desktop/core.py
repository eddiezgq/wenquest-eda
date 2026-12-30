# -*- coding: utf-8 -*-
"""面板能做的事（不管网页和接口）：检查板子、自主设计、出板子、器件库、导出。

判定全在 wqeda 里；这里只管文件放哪、哪些要人点头。AI 出的东西先放草稿文件夹，人确认以后才拷进工程文件夹，
而且另开一个文件夹，不碰原有文件。"""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import webbrowser
import zipfile

import yaml

from mcp_server.tools import Desk, ToolInputError
from wq_desktop import ai, english_pack, wq_license
from wqeda import i18n, parts, report
from wqeda.ai import loop, plan
from wqeda.checks import basic, layout, limits, netlist, process
from wqeda.schema import capability
from wqeda.schema import design as D

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HELP = os.path.join(ROOT, "desktop", "help")  # desktop/help/build.py 从 docs/帮助 生成
FACTORY = os.path.join(ROOT, "examples", "factories", "example-smt.yaml")
CASES = os.path.join(ROOT, "examples", "ai-design", "cases.yaml")
POWER = os.path.join(ROOT, "examples", "ai-design", "power.yaml")  # 电源板（E10），回答是人写的，不进考试
DEMOS = os.path.join(ROOT, "examples", "demo")  # 全程走通过的板子（E7），教学实验用第一块
CONFIRMED = {  # 确认记录里的提醒、文件名
    "zh": ("AI 起草，未经硬件验证。确认的是设计意图，不代表板子验证过", "确认记录.json"),
    "en": (
        "Drafted by AI, not verified on hardware. This confirms the design intent, not a verified board.",
        "confirmation.json",
    ),
}
SKIP_IN_PACKAGE = (".route", "__pycache__", "确认记录.json", "confirmation.json")
RELEASE = os.path.join(ROOT, "desktop", "RELEASE")  # 只有安装包里有：写着安装包的版本号
PRODUCT = "wqeda"  # 下载中心版本清单里的名字


def version():
    with open(os.path.join(ROOT, "wqeda", "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def near(folder, names):
    """板子所在文件夹和上一层里找"""
    for d in (folder, os.path.dirname(folder)):
        for n in names:
            if os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n)
    return None


def load_design(path):
    if path is None:
        return None, None
    raw = D.read_yaml(path)
    if raw.get("format") == D.VARIANT_FORMAT:
        base, var = D.load_variant(path)
        return D.apply_variant(base, var)[0], D.expand(base, var)
    doc = D.load_design(path)
    return doc, D.expand(doc)


def editor():
    """随包带的电路板编辑器，和引擎用的 Python 在同一个文件夹；没装成桌面版就没有"""
    exe = os.path.join(os.path.dirname(sys.executable), "pcbnew.exe" if os.name == "nt" else "pcbnew")
    return exe if os.path.isfile(exe) else None


class Jobs:
    """慢活（布线、出图）放后台做，面板隔一会儿来问"""

    def __init__(self):
        self.all, self.lock = {}, threading.Lock()

    def start(self, kind, fn):
        with self.lock:
            if any(j["state"] == "running" for j in self.all.values()):
                raise ToolInputError("上一件事还没做完，等它做完再来")
            n = "job{}".format(len(self.all) + 1)
            job = self.all[n] = {"id": n, "kind": kind, "state": "running", "result": None, "error": None}

        def go():
            try:
                job["result"] = fn()
                job["state"] = "done"
            except Exception as e:  # noqa: BLE001 —— 后台出错要让面板看见
                job["error"], job["state"] = str(e)[:1500], "failed"

        threading.Thread(target=go, daemon=True).start()
        return job

    def get(self, n):
        if n not in self.all:
            raise ToolInputError("没有这件事：{}".format(n))
        return self.all[n]


class Core:
    def __init__(self, work, connect=None, release=None):
        """work：草稿、记录放哪；connect：去连 KiCad 编辑器的函数，连不上返回 None（没有也能用）；
        release：安装包的版本号，有它才要授权码"""
        self.work, self.connect, self._bridge = os.path.abspath(work), connect, None
        self.release = release
        os.makedirs(self.work, exist_ok=True)
        self.keys = ai.Keys(self.work)
        self.desk, self.jobs, self.last = Desk(os.path.join(self.work, "草稿")), Jobs(), None
        self.now_issue = None

    @property
    def bridge(self):
        """面板比编辑器先起来，第一次常连不上，所以用到时再连"""
        if self._bridge is None and self.connect:
            self._bridge = self.connect()
        return self._bridge

    def lang(self, new=None):
        """界面语言记在这台电脑上。端口每次不同，浏览器自己的存储换个窗口就没了"""
        path = os.path.join(self.work, "lang.txt")
        if new is not None:
            if new not in ("zh", "en"):
                raise ToolInputError("语言只有 zh、en")
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            return {"lang": new}
        try:
            with open(path, encoding="utf-8") as f:
                got = f.read().strip()
        except OSError:
            return None
        return got if got in ("zh", "en") else None

    # ---------------------------------------------------------------- 授权、更新
    def licence(self):
        """KiCad 部分是自由软件，不锁；锁的只是问渠的面板。没装安装包（源码直接跑）不要授权码"""
        if not self.release:
            return {"need": False, "ok": True}
        st = wq_license.status()
        return {"need": True, "ok": st["ok"], "reason": st["reason"], "days_left": st.get("days_left", 0)}

    def licence_put(self, code):
        wq_license.save(str(code or ""))
        got = self.licence()
        if not got["ok"]:
            raise ToolInputError("授权码不对或已到期，请重新粘贴 / The code is not valid. Paste it again.")
        return got

    def update(self):
        """有新版就告诉版本号和下载页；没网当没有。不自动下载"""
        if not self.release:
            return {"new": None}
        region = "cn" if ai.edition() == "cn" else wq_license.status().get("region", "us")
        got = wq_license.check_update(PRODUCT, self.release, region)
        return {"new": got["version"] if got else None, "page": wq_license.DOWNLOAD[region]}

    def help(self, lang=None):
        """在浏览器里打开随包带的帮助，不联网"""
        page = os.path.join(HELP, "zh" if lang == "zh" else "en", "index.html")
        webbrowser.open(pathlib.Path(page).as_uri())
        return {"page": page}

    # ---------------------------------------------------------------- 检查
    def check(self, path=None):
        """查一块板子：给路径就读文件；不给就查编辑器里打开的那块（没存盘的改动也算）"""
        if path:
            path = os.path.abspath(path)
            if not path.endswith(".kicad_pcb") or not os.path.isfile(path):
                raise ToolInputError("要一个 .kicad_pcb 文件")
            from wqeda.readers import kicad

            model, folder = kicad.read(path), os.path.dirname(path)
        elif self.bridge:
            model, path = self.bridge.model(), self.bridge.path()
            folder = os.path.dirname(path)
        else:
            raise ToolInputError("没有打开的板子：在 KiCad 里打开一块，或者选一个板子文件")
        design = near(folder, ("design.yaml", "variant.yaml"))
        factory = near(folder, ("wqeda-factory.yaml",)) or FACTORY
        cap = capability.load(factory)
        doc, x = load_design(design)
        rows = basic.run(model, cap)["checks"] + process.run(model, cap, x) + limits.run(model, cap, x)
        if x:
            rows += layout.run(model, x) + netlist.run(doc, x)
            where = {}  # 单元 → 它的器件：电气检查点“定位”，选中整个功能块
            for uid, ps in loop.blocks.generate_by_unit(doc):
                for one in uid.split("+"):
                    where[one] = [q["ref"] for q in ps]
            for u in loop.blocks.calculate(doc, self.devices(), D.all_parts(doc)):
                rows += [
                    {
                        "key": "{}.{}".format(u["id"], c["key"]),
                        "name": "{}：{}".format(u["name"], c["name"]),
                        "status": c["status"],
                        "value": c["have"],
                        "limit": c["need"],
                        "unit": c["unit"],
                        "detail": c["note"] or c["rule"],
                        "at": [],
                        "refs": where.get(u["id"], []),
                    }
                    for c in u["checks"]
                ]
        from wqeda.factory import refs_of

        out = [
            {k: r.get(k) for k in ("key", "name", "status", "value", "limit", "unit", "why", "detail")}
            | {"refs": r.get("refs") or refs_of(r), "at": (r.get("at") or [])[:20]}
            for r in rows
        ]
        rank = {"fail": 0, "unknown": 1, "pending": 2, "pass": 3}
        out.sort(key=lambda r: rank[r["status"]])
        self.last = out
        return {
            "board": path,
            "design": design,
            "factory": cap.get("factory"),
            "rows": out,
            "example_factory": factory == FACTORY,
            "count": {s: sum(r["status"] == s for r in out) for s in rank},
        }

    # ---------------------------------------------------------------- 工厂的问题单（ADR-0011）
    def issue(self, issue, path=None):
        """打开一张问题单：格式不对不收；和打开的板子对一对——是不是这块板、设计改过没有、现在的设计这一项算出来多少"""
        from wqeda.mfg import __main__ as mfg
        from wqeda.mfg import product
        from wqeda.schema import structure

        bad = structure.check("issue", issue)
        if bad:
            raise ToolInputError("这不是问题单，或格式不对：" + "；".join(bad[:3]))
        self.now_issue = issue
        out = {"issue": issue, "board": None, "same_design": None, "now": None}
        path = os.path.abspath(path) if path else self.bridge.path() if self.bridge else None
        design = near(os.path.dirname(path), ("design.yaml", "variant.yaml")) if path else None
        if design is None:
            return out
        doc, x = mfg.load(design)
        out["board"] = x["name"]
        if x["name"] != issue["board"]:
            raise ToolInputError("这张单子是 {} 的，现在打开的是 {}".format(issue["board"], x["name"]))
        out["same_design"] = product.digest(doc) == issue["design_sha256"]
        t = issue["test"]
        steps = {s["code"]: s for s in product.fct_tests({"fct": mfg.fct.run(doc, self.devices())}, doc)}
        s = steps.get(t["code"])
        if s and s["nominal"] is not None and t["unit"] == s["unit"] and None not in (t["lo"], t["hi"]):
            out["now"] = {"value": s["nominal"], "ok": t["lo"] <= s["nominal"] <= t["hi"]}
        return out

    def issue_jump(self):
        if not self.bridge:
            raise ToolInputError("没连着 KiCad，跳不过去")
        if not self.now_issue:
            raise ToolInputError("先打开一张问题单")
        return self.bridge.select(self.now_issue["refs"])

    def jump(self, i):
        if not self.bridge:
            raise ToolInputError("没连着 KiCad，跳不过去")
        if self.last is None or not 0 <= i < len(self.last):
            raise ToolInputError("先查一遍")
        return self.bridge.select(self.last[i]["refs"])

    # ---------------------------------------------------------------- 自主设计
    def examples(self):
        return [{k: c[k] for k in ("key", "requirement", "requirement_en")} for c in recorded()]

    def play_example(self, key):
        """不要密钥：放一遍录好的回答"""
        case = next((c for c in recorded() if c["key"] == key), None)
        if case is None:
            raise ToolInputError("没有这个例子：{}".format(key))
        name = self._name(key)
        self.desk.start_design(case["requirement"], name, "例子")
        self.desk.jobs[name].rec["by"] = case["by"] if case.get("sample") else ai.RECORDED
        for a in case["answers"]:
            self.desk.submit_answer(name, a)
        return self.design(name)

    def ai_state(self):
        """只说有没有密钥、会用哪家，不给密钥本身"""
        who = self.keys.order()
        return {
            "region": ai.region(),
            "names": {w: ai.LABELS[w] for w in ai.MODELS},
            "have": {w: bool(self.keys.get(w)) for w in ai.MODELS},
            "use": who[0] if who else None,
            "model": ai.MODELS[who[0]]["model"] if who else None,
        }

    def ai_key(self, who, value):
        if who not in ai.MODELS:
            raise ToolInputError("不认识的 AI：{}".format(who))
        try:
            self.keys.put(who, value)
        except ai.AiError as e:
            raise ToolInputError(str(e)) from None
        return self.ai_state()

    def ai_design(self, requirement, model=None):
        """让 AI 设计：后台跑，最多三轮。model 只有测试才给"""
        requirement = str(requirement or "").strip()
        if not requirement:
            raise ToolInputError("先写要什么板子")
        model = model or ai.Model(self.keys)
        if isinstance(model, ai.Model) and not self.keys.order():
            raise ToolInputError("还没填 AI 密钥")
        name = self._name("board-" + datetime.datetime.now().strftime("%m%d-%H%M"))

        def go():
            self.desk.start_design(requirement, name, "面板")
            s = self.desk.jobs[name]
            try:
                while not s.over:
                    s.submit(model(requirement, s.catalog, s.feedback))
            except Exception:
                del self.desk.jobs[name]
                raise
            s.rec["by"] = model.by()
            return {"id": name, "usd": round(model.spent, 4)}

        return self.jobs.start("ai", go)

    def _name(self, base):
        n, k = base, 1
        while n in self.desk.jobs or os.path.exists(os.path.join(self.desk.work, n)):
            k += 1
            n = "{}-{}".format(base, k)
        return n

    def design(self, name):
        """给面板看的一次设计"""
        s = self.desk._job(name)
        rec = s.rec
        doc = rec["design"]
        blocks = (
            []
            if doc is None
            else [
                {"id": u["id"], "name": loop.blocks.NAMES[u["type"]][0], "name_en": loop.blocks.NAMES[u["type"]][1]}
                for b in doc["blocks"]
                for u in b["units"]
            ]
        )
        return {
            "id": name,
            "requirement": rec["requirement"],
            "by": rec["by"],
            "over": s.over,
            "status": rec["status"] if s.over else "again",
            "blocks": blocks,
            "count": rec["count"],
            "filled": [_named(f) for f in rec.get("filled") or []],
            **{k: rec.get(k) or [] for k in ("missing", "cannot", "conflicts", "questions")},
            "sources": rec.get("sources") or {},
            "rounds": [{k: r[k] for k in ("rejected", "problems", "fails")} for r in rec["rounds"]],
            "board": self._board_files(name),
        }

    def _board_files(self, name):
        out = os.path.join(self.desk.work, name)
        pcb = os.path.join(out, "kicad", name + ".kicad_pcb")
        try:
            with open(os.path.join(out, "out", "drc.json"), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        # 没布通的不给确认：拿去打开就是一块断线的板子
        return pcb if os.path.isfile(pcb) and d["errors"] == 0 and d["unconnected"] == 0 else None

    def make_board(self, name, lang=None):
        self.desk._ready(name)
        return self.jobs.start("board", lambda: self.desk.make_board(name, "en" if lang == "en" else "zh"))

    def confirm(self, name, folder, person, lang=None):
        """人点头：草稿拷进工程文件夹，另开一个子文件夹；同名的已经有就不盖"""
        rec = self.desk._ready(name)
        src = os.path.join(self.desk.work, name)
        if not self._board_files(name):
            raise ToolInputError("板子还没出，先出板子再确认")
        if not str(person or "").strip():
            raise ToolInputError("确认要写名字")
        if not folder or not os.path.isdir(folder):
            raise ToolInputError("工程文件夹不存在：{}".format(folder))
        dst = os.path.join(os.path.abspath(folder), name)
        if os.path.exists(dst):
            raise ToolInputError("{} 已经有了，不覆盖；换个文件夹".format(dst))
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".route"))
        note, record = CONFIRMED["en" if lang == "en" else "zh"]
        with open(os.path.join(dst, record), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "design": rec["name"],
                    "confirmed_by": str(person).strip()[:60],
                    "at": _now(),
                    "note": note,
                },
                f,
                ensure_ascii=False,
                indent=1,
            )
        return {"folder": dst, "board": os.path.join(dst, "kicad", name + ".kicad_pcb")}

    def open_board(self, path):
        """另开一个电路板编辑器窗口。从启动页进来的编辑器，菜单里没有“打开”，光给个路径用户打不开"""
        path = os.path.abspath(path or "")
        if not path.endswith(".kicad_pcb") or not os.path.isfile(path):
            raise ToolInputError("要一个 .kicad_pcb 文件")
        if not editor():
            raise ToolInputError("这里没有电路板编辑器，请自己用 KiCad 打开")
        subprocess.Popen([editor(), path], cwd=os.path.dirname(path))
        return {"board": path}

    # ---------------------------------------------------------------- 导出
    def export(self, board, lang=None):
        """板子文件夹里已有的制造资料，加上现出的报告，打一个包。不给路径就用编辑器里打开的那块。
        lang=en：包和里面的文件夹、文件都用英文名，内容一样"""
        en = lang == "en"
        if not board and self.bridge:
            board = self.bridge.path()
        board = os.path.abspath(board or "")
        if not board.endswith(".kicad_pcb") or not os.path.isfile(board):
            raise ToolInputError("要一个 .kicad_pcb 文件")
        folder = os.path.dirname(os.path.dirname(board))
        out, design = os.path.join(folder, "out"), near(os.path.dirname(board), ("design.yaml", "variant.yaml"))
        if not design or not os.path.isfile(os.path.join(out, "gerber.zip")):
            raise ToolInputError("这块板旁边没有设计描述和制造资料（out 文件夹）；现在只能导出问渠出的板子")
        name = os.path.splitext(os.path.basename(board))[0]
        rep = os.path.join(folder, "report")
        dev = self.devices()
        factory = near(os.path.dirname(board), ("wqeda-factory.yaml",)) or FACTORY
        made = {
            "zip": os.path.join(out, "gerber.zip"),
            "bom": os.path.join(out, "bom.csv"),
            "cpl": os.path.join(out, "pos.csv"),
        }
        got = report.build(design, factory, board, made, os.path.join(out, "drc.json"), devices=dev)
        report.write(rep, got, design, devices=dev)
        from wqeda.mfg import __main__ as mfg
        from wqeda.readers import kicad

        make = os.path.join(folder, "mfg")
        m = mfg.build(design, kicad.read(board), dev)
        mfg.write(make, m, design, "en" if en else "zh")
        names = mfg.EN_NAMES if en else {n: n for n in mfg.EN_NAMES}
        product = os.path.join(make, names["产品包.json"])
        with open(product, encoding="utf-8") as f:
            pack = json.load(f)
        path = os.path.join(folder, name + ("-package.zip" if en else "-资料包.zip"))
        dirs = ("fabrication", "production", "report-zh") if en else ("制造", "生产资料", "报告")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for base, src, files in (
                (dirs[0], out, ("gerber.zip", "bom.csv", "pos.csv")),
                (dirs[1], make, sorted(os.listdir(make))),
                (dirs[2], rep, sorted(os.listdir(rep))),
            ):
                for f in files:
                    z.write(os.path.join(src, f), "{}/{}/{}".format(name, base, f))
            z.write(design, "{}/{}".format(name, os.path.basename(design)))
            first = "{}/README.txt" if en else "{}/先读我.txt"
            z.writestr(
                first.format(name),
                english_pack.first(got["count"])
                if en
                else "未经硬件验证，不能直接投产。"
                "检查：通过 {pass}、不通过 {fail}、待核对 {pending}、未知 {unknown}。\n"
                "“未知”是器件数据没录，判不了，不是通过。\n".format(**got["count"]),
            )
            z.writestr("{}/English/report.html".format(name), english_pack.report(got, pack["gaps"]))
            for src, to, turn in (
                (os.path.join(rep, "calc.html"), "calculations.html", english_pack.calculations),
                (os.path.join(make, names["功能测试.csv"]), "functional-test.csv", i18n.en_csv),
                (os.path.join(make, names["在线测试.csv"]), "in-circuit-test.csv", i18n.en_csv),
                (os.path.join(make, names["扎针表.csv"]), "probes.csv", i18n.en_csv),
                (os.path.join(make, names["贴片程序.csv"]), "placement.csv", i18n.en_csv),
            ):
                with open(src, encoding="utf-8", newline="") as f:
                    z.writestr("{}/English/{}".format(name, to), turn(f.read()))
            have = [n.split("/", 1)[1] for n in z.namelist() if n != first.format(name)]
            z.writestr("{}/English/README.txt".format(name), english_pack.readme(got["count"], have))
        return {
            "file": path,
            "count": got["count"],
            "pack": product,
            "making": {
                "fiducials": pack["board"]["fiducials"],
                "covered": m["ict"]["covered"],
                "smt": pack["build"]["place_fast"] + pack["build"]["place_multi"],
                "back": pack["build"]["back_parts"],
                "ict": len(pack["ict"]),
                "fct": len(pack["fct"]),
                "gaps": pack["gaps"],
            },
        }

    # ---------------------------------------------------------------- 器件库
    def library(self):
        dev, own = self.devices(), set(parts.Devices.load(self.lib_folder()).entries)
        rows = [
            {
                "part": n,
                "maker": p.get("maker", ""),
                "category": p["category"],
                "own": n in own,
                "params": len(p.get("params") or {}),
                "checked": sum(bool(v.get("checked")) for v in (p.get("params") or {}).values()),
            }
            for n, p in sorted(dev.entries.items())
        ]
        return {"folder": self.lib_folder(), "rows": rows}

    def devices(self):
        """公共库加上自己的库，同一型号用自己的"""
        return parts.Devices.load_all(self.lib_folder())

    def lib_folder(self):
        d = os.path.join(self.work, "我的器件库")
        os.makedirs(d, exist_ok=True)
        return d

    def state(self):
        return {
            "version": version(),
            "release": self.release,
            "licence": self.licence(),
            "python": sys.version.split()[0],
            "work": self.work,
            "lang": self.lang(),
            "kicad": self.bridge is not None,
            "board": self.bridge.path() if self.bridge else None,
        }


EN = {
    "vin_v": "Input voltage", "vin_max_v": "Highest input voltage", "i_in_a": "Board’s own current",
    "ambient_c": "Ambient temperature", "phase_current_peak_a": "Peak phase current", "motor_power_w": "Motor power",
}  # fmt: skip


def recorded():
    """录好回答的例子：自主设计的几条、电源板，加上全程走通过的两块板"""
    out = []
    for path in (CASES, POWER):
        with open(path, encoding="utf-8") as f:
            out += yaml.safe_load(f)["cases"]
    for n in sorted(os.listdir(DEMOS)):
        if n.endswith(".yaml"):
            with open(os.path.join(DEMOS, n), encoding="utf-8") as f:
                out.append({"key": n[:-5], **yaml.safe_load(f)})
    return out


def _named(f):
    """补的数带上名字和单位，给人看"""
    m = {k: v for how in ("optional", "derive", "must") for k, v in plan.rules()[how].items()}.get(f["key"], {})
    return {**f, "name": m.get("name", f["key"]), "unit": m.get("unit", ""), "name_en": EN.get(f["key"], f["key"])}


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
