# -*- coding: utf-8 -*-
# ruff: noqa: E501
"""演示视频里虚拟电路板厂的两个镜头（film.yaml 的 from: factory）：真枢纽、真网页、真历史库，录屏不摆拍。

    python film_factory.py <WenQuest 仓库> <演示文件夹> <录屏文件夹> --lang zh|en

演示文件夹是 `python3 -m wqeda.demo greenhouse --out …` 的结果。先投埋了错的一批，录“不合格 → 确认开单”；
再投改好的一批，录“连着合格 → 关单”。读数由那边的仿真引擎算，经总线进历史库，是仿真值。
要：PostgreSQL 16（临时库，用完删）、amqtt、playwright；工厂网页先 `npm ci && npm run build`（factory/digital/web）。
不改 WenQuest 仓库的任何文件：工厂清单用临时拷贝。"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

PG, DB, HUB = "/usr/lib/postgresql/16/bin/", 5439, 8142
BROKER = """
import asyncio
from amqtt.broker import Broker
async def main():
    b = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:1893"}, "ws": {"type": "ws", "bind": "127.0.0.1:9003"}},
                "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await b.start()
    await asyncio.Event().wait()
asyncio.run(main())
"""
# 引擎跑一批，每条消息照原样发上总线
BATCH = """
import sys, time
sys.path[:0] = sys.argv[1:3]
from sim.engine import Engine, routing_for, OP_UNITS
from wqbus.client import Bus
item, n, wo = sys.argv[3], int(sys.argv[4]), sys.argv[5]
bus = Bus("film", mode="teach").start()
class Clock:
    t = 0.0
    def now(self):
        return self.t
clock, sent = Clock(), []
def out(tp, ty, src, data, corr):
    if ty == "quality.measurement":
        data = {**data, "part_serial": wo + "/" + data["part_serial"]}
        sent.append(bus.publish(tp, ty, src, data, corr=corr))
eng = Engine(out, clock, mode="teach", auto_start=True, seed=7, status_every_s=1e9)
eng.set_reliability(0)
ops = routing_for(item)
for op, _ in ops:
    order = {"command": "dispatch", "work_order": wo, "operation": op, "qty": n, "item": item, "routing": ops}
    ok, why = eng.command(OP_UNITS[op][0], order, wo)
    assert ok, why
while eng.q and clock.t < 60 * 86400:
    clock.t = max(clock.t, eng.next_event_time())
    eng.run_due()
time.sleep(3)
bus.stop()
print("测量", len(sent))
"""


def shot(name, setup, do, dur):
    return {
        "name": name, "hub": HUB, "url": "/boards", "viewport": [1440, 810], "wait": 5000, "setup": setup, "do": do, "dur": dur,
    }  # fmt: skip


def shots(lang):
    ok = {"zh": "确认开单", "en": "Confirm"}[lang]
    shut = {"zh": "关单", "en": "Close"}[lang]
    a = shot("failed", [], [
        {"at": 1.2, "ring": ".card-head .small", "for": 2.6},
        {"at": 4.0, "ring": ".issue p", "for": 5.0},
        {"at": 10.0, "ring": "button:has-text('%s')" % ok, "for": 1.4, "pad": 6},
        {"at": 11.2, "click": "button:has-text('%s')" % ok},
    ], 14.5)  # fmt: skip
    b = shot("passed", [], [
        {"at": 1.0, "ring": "td.ok", "for": 3.2},
        {"at": 4.6, "ring": "button.sm:has-text('%s')" % shut, "for": 1.2, "pad": 6},
        {"at": 5.6, "click": "button.sm:has-text('%s')" % shut},
    ], 9)  # fmt: skip
    return a, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("demo")
    ap.add_argument("out")
    ap.add_argument("--lang", choices=["zh", "en"], required=True)
    a = ap.parse_args()
    fac = os.path.join(os.path.abspath(a.repo), "factory")
    dig = os.path.join(fac, "digital")
    sys.path[:0] = [fac, os.path.join(os.path.abspath(a.repo), "tools", "video")]
    import screenrec
    from factory import board_pack
    from playwright.sync_api import sync_playwright

    # 页面上“谁确认”是登录的人：英文版用英文名字登录
    login = {"name": {"zh": "教师", "en": "Teacher"}[a.lang], "role": "manager", "mode": "teach"}

    def token(port, role="manager"):
        req = urllib.request.Request("http://127.0.0.1:%d/api/login" % port, method="POST", headers={"content-type": "application/json"}, data=json.dumps(login).encode())
        s = json.loads(urllib.request.urlopen(req, timeout=30).read())
        return {"token": s["token"], "user": s.get("user") or s}

    screenrec.hub_token = token

    good = os.path.join(a.demo, "greenhouse", "mfg", "产品包.json")
    wrong = os.path.join(a.demo, "埋错", "mfg", "产品包.json")
    tmp = tempfile.mkdtemp(prefix="film-")
    shutil.chown(tmp, "postgres")
    os.chmod(tmp, 0o755)
    plant, data, running = os.path.join(tmp, "wenquest-pcb.yaml"), os.path.join(tmp, "pg"), []
    env = {
        **os.environ, "WQ_PLANT_FILE": plant, "WQ_MODE": "teach", "WQ_AUTH": "local", "WQ_SECRET": "film", "WQ_MQTT_HOST": "127.0.0.1",
        "WQ_MQTT_PORT": "1893", "WQ_MQTT_WS": "ws://127.0.0.1:9003", "WQ_DB": "postgresql://postgres@127.0.0.1:%d/film" % DB,
        "WQ_TZ": "America/New_York",
    }  # fmt: skip

    def pg(*cmd):
        subprocess.run(["su", "postgres", "-c", " ".join(cmd)], check=True, stdout=subprocess.DEVNULL)

    def start(cmd, name, cwd=dig):
        log = open(os.path.join(tmp, name + ".log"), "a")  # noqa: SIM115
        running.append(subprocess.Popen(cmd, env=env, cwd=cwd, stdout=log, stderr=log))
        return running[-1]

    def batch(built, order):
        """换清单、重开枢纽、跑一批"""
        name = board_pack.add(good, plant, built)[1]["board"]["name"]
        hub = start([sys.executable, "-m", "uvicorn", "hub.app:app", "--port", str(HUB)], "hub")
        for _ in range(60):
            time.sleep(1)
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/api/config" % HUB, timeout=3)
                break
            except urllib.error.HTTPError:
                break
            except OSError:
                pass
        subprocess.run([sys.executable, "-c", BATCH, dig, fac, name, "10", order], env=env, cwd=dig, check=True)
        time.sleep(3)
        return hub

    try:
        shutil.copy(os.path.join(fac, "plants", "wenquest-pcb.yaml"), plant)
        pg(PG + "initdb", "-D", data, "-A", "trust")
        pg(PG + "pg_ctl", "-D", data, "-w", "-l", data + ".log", "-o", "'-p %d -k %s'" % (DB, tmp), "start")
        pg("createdb", "-h", "127.0.0.1", "-p", str(DB), "film")
        start([sys.executable, "-c", BROKER], "bus")
        time.sleep(3)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for q, built, order in zip(shots(a.lang), (wrong, None), ("WO-1", "WO-2"), strict=True):
                hub = batch(built, order)
                screenrec.record(b, q, a.lang, 0, screenrec.Path(a.out) / (q["name"] + ".mp4"))
                hub.terminate()
                hub.wait()
    except BaseException:
        for n in ("hub", "bus"):
            p = os.path.join(tmp, n + ".log")
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as f:
                    print("——", n, f.read()[-3000:], file=sys.stderr)
        raise
    finally:
        for p in running:
            p.kill()
        subprocess.run(["su", "postgres", "-c", PG + "pg_ctl -D %s -m immediate stop" % data], stdout=subprocess.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
