# -*- coding: utf-8 -*-
"""本机接口：只听 127.0.0.1，每次启动换一个口令，别的网页和别的电脑调不到。"""

from __future__ import annotations

import hmac
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from mcp_server.tools import ToolInputError
from wqeda import i18n

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 2_000_000
STATIC = {"/": ("panel.html", "text/html; charset=utf-8")}


OPEN = ("/api/state", "/api/licence", "/api/update", "/api/help", "/api/lang")  # 没授权码也能调的


def routes(core):
    """{路径: 函数(请求 JSON) → 结果}"""
    return {
        "/api/state": lambda q: core.state(),
        "/api/licence": lambda q: core.licence_put(q.get("code")),
        "/api/update": lambda q: core.update(),
        "/api/lang": lambda q: core.lang(q.get("lang") or ""),
        "/api/help": lambda q: core.help(q.get("lang")),
        "/api/check": lambda q: core.check(q.get("path")),
        "/api/jump": lambda q: core.jump(int(q["i"])),
        "/api/issue": lambda q: core.issue(q["issue"], q.get("path")),
        "/api/issue/jump": lambda q: core.issue_jump(),
        "/api/examples": lambda q: core.examples(),
        "/api/design/example": lambda q: core.play_example(q["key"]),
        "/api/ai/state": lambda q: core.ai_state(),
        "/api/ai/key": lambda q: core.ai_key(q["who"], q.get("value")),
        "/api/design/ai": lambda q: core.ai_design(q.get("requirement")),
        "/api/design/get": lambda q: core.design(q["id"]),
        "/api/design/board": lambda q: core.make_board(q["id"], q.get("lang")),
        "/api/design/confirm": lambda q: core.confirm(q["id"], q.get("folder"), q.get("person"), q.get("lang")),
        "/api/board/open": lambda q: core.open_board(q.get("path")),
        "/api/job": lambda q: core.jobs.get(q["id"]),
        "/api/export": lambda q: core.export(q.get("board"), q.get("lang")),
        "/api/library": lambda q: core.library(),
    }


SHOWN = ("name", "why", "detail", "unit", "reason", "what", "by", "questions", "problems", "gaps", "error", "source")


def english(got):
    """{程序写的中文: 英文}：只收要显示的那几项，面板切到英文时用。原来的字不动"""
    out = {}

    def walk(v, show):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, k in SHOWN)
        elif isinstance(v, list):
            for x in v:
                walk(x, show)
        elif show and isinstance(v, str):
            e = i18n.en(v)
            if e != v:
                out[v] = e

    walk(got, False)
    return out


def make_server(core, port=0, token=None):
    token, table = token or secrets.token_urlsafe(24), routes(core)

    class H(BaseHTTPRequestHandler):
        server_version, sys_version = "WenQuestEDA", ""

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, dict) and self.headers.get("X-WQ-Lang"):  # 面板要：另附英文，原样的中文照给
                body = {**body, "_en": english(body)}
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy", "default-src 'self' 'unsafe-inline' data:; frame-ancestors 'none'"
            )
            self.end_headers()
            self.wfile.write(data)

        def _local(self):
            """挡住“把别的域名指到本机”的网页：Host 必须是本机"""
            return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            if u.path not in STATIC or not self._local():
                return self._send(404, {"error": "没有这一页"})
            name, ctype = STATIC[u.path]  # 页面里没有数据，口令在网址 # 后面，不会进请求
            path = os.path.join(HERE, name)
            if not os.path.isfile(path):
                return self._send(404, {"error": "面板还没做"})
            with open(path, "rb") as f:
                self._send(200, f.read(), ctype)

        def do_POST(self):  # noqa: N802
            if not self._local() or not hmac.compare_digest(self.headers.get("X-WQ-Token", ""), token):
                return self._send(403, {"error": "口令不对"})
            where = urlparse(self.path).path
            fn = table.get(where)
            if fn is None:
                return self._send(404, {"error": "没有这个操作"})
            if where not in OPEN and not core.licence()["ok"]:
                return self._send(403, {"error": "先填授权码 / Enter the licence code first"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAX_BODY:
                    return self._send(413, {"error": "内容太大"})
                q = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(q, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, {"error": "请求不是 JSON 对象"})
            try:
                self._send(200, fn(q))
            except ToolInputError as e:
                self._send(400, {"error": str(e)})
            except KeyError as e:
                self._send(400, {"error": "缺这一项：{}".format(e.args[0])})
            except Exception as e:  # noqa: BLE001 —— 出错写给面板，服务不退出
                self._send(500, {"error": "出错了：{}".format(str(e)[:800])})

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    return srv, token, "http://127.0.0.1:{}/#{}".format(srv.server_address[1], token)
