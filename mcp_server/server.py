# -*- coding: utf-8 -*-
"""MCP 服务端：把 tools.py 的七个工具交给外部 AI 客户端（标准输入输出）。

    WQEDA_WORK=产物文件夹 python -m mcp_server

不联网，不收密钥；只往 WQEDA_WORK 里写文件。"""

from __future__ import annotations

import os
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from .tools import Desk, ToolInputError

HOW = (
    "问渠电子的电路板设计工具。做法：start_design 交需求，拿到目录和回答格式；按格式写单子，submit_answer 交回来；"
    "不合格会告诉你哪里不行、能改什么，最多三轮。每个数都要引用需求原文，不许猜；没有的功能如实写进 unsupported。"
    "合格后 make_board 出板子。结果都是草稿，要人确认，你不能替人确认。"
)


def create_server(work=None):
    desk, mcp = Desk(work or os.environ.get("WQEDA_WORK") or "ai-designs"), FastMCP("wenquest-eda", instructions=HOW)

    def call(fn, *args):
        try:
            return fn(*args)
        except ToolInputError as e:
            raise ToolError(str(e)) from e

    @mcp.tool
    def start_design(requirement: str, name: str, client: str = "没写") -> dict[str, Any]:
        """开始一次设计。requirement：人写的需求原文，不要改写。name：英文短名。client：你是谁（记进记录）"""
        return call(desk.start_design, requirement, name, client)

    @mcp.tool
    def submit_answer(design_id: str, answer: dict[str, Any]) -> dict[str, Any]:
        """交一轮单子（格式见 start_design 的 answer_form）。返回哪里不行，或结局"""
        return call(desk.submit_answer, design_id, answer)

    @mcp.tool
    def explain_block(kind: str) -> dict[str, Any]:
        """一种功能块的端口、参数和说明"""
        return call(desk.explain_block, kind)

    @mcp.tool
    def list_candidates(design_id: str, unit: str, param: str) -> dict[str, Any]:
        """某个单元的某个型号参数，库里同类型号哪些够用"""
        return call(desk.list_candidates, design_id, unit, param)

    @mcp.tool
    def get_summary(design_id: str) -> str:
        """给人看的一页说明"""
        return call(desk.get_summary, design_id)

    @mcp.tool
    def get_design(design_id: str) -> str:
        """合格的设计描述（YAML）"""
        return call(desk.get_design, design_id)

    @mcp.tool
    def make_board(design_id: str) -> dict[str, Any]:
        """摆放、布线、出制造文件、跑 KiCad 检查。要几分钟"""
        return call(desk.make_board, design_id)

    return mcp
