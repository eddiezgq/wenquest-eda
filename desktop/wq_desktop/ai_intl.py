# -*- coding: utf-8 -*-
"""Claude 的接口。只有国际版带这个文件（E8 决定 2）：国内版打包时不收它，面板里就没有这一家。

Claude 5.6 总是先想再答，不许强制调用工具、不许设采样参数。细节 2026-12-25 查自官方文档。"""

from __future__ import annotations

NAME = "claude"
LABEL = "Claude"
RECORDED = "Claude 事先作答并录下，不是接口调用"  # 例子的出处
MODEL = {
    "model": "claude-sonnet-5-6",
    "url": "https://api.anthropic.com/v1/messages",
    "price": (2.0, 10.0),
    "key": "ANTHROPIC_API_KEY",
}


def call(m, key, text, post, system, schema, max_tokens):
    got = post(m["url"], {"x-api-key": key, "anthropic-version": "2023-06-01"}, {
        "model": m["model"], "max_tokens": max_tokens, "system": system,
        "messages": [{"role": "user", "content": text}],
        "tools": [{"name": "submit_plan", "description": "交单子，只调用一次", "input_schema": schema}],
    })  # fmt: skip
    use = got.get("usage") or {}
    n_in = sum(int(use.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    calls = [b.get("input") for b in got.get("content") or [] if b.get("type") == "tool_use"]
    return calls, n_in, int(use.get("output_tokens") or 0), got.get("stop_reason") == "max_tokens"
