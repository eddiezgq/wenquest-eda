# -*- coding: utf-8 -*-
"""E7：按网格接线时，不许把宽线叠在自己那段贴着别人焊盘的细线上（两块 AI 设计的板子各出过一处间距错误）。"""

import pytest

pcbnew = pytest.importorskip("pcbnew")
NEED, WIDE, THIN = 0.2, 0.25, 0.15


def _scene(thin, pad_at, size):
    """网络 A 的几段线（起点、终点、线宽）和网络 B 的一个焊盘，把 A 接起来 → (新加的线离焊盘多远, 接上没有)"""
    from shapely.geometry import LineString, box

    from wqeda.gen import route_fit as RF

    mm, at = pcbnew.ToMM, lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    board = pcbnew.BOARD()
    nets = {n: pcbnew.NETINFO_ITEM(board, n) for n in ("A", "B")}
    for n in nets.values():
        board.Add(n)
    for a, b in thin:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(at(*a))
        t.SetEnd(at(*b))
        t.SetWidth(pcbnew.FromMM(THIN))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(nets["A"])
        board.Add(t)
    fp = pcbnew.FOOTPRINT(board)
    fp.SetPosition(at(*pad_at))
    pad = pcbnew.PAD(fp)
    pad.SetShape(pcbnew.PAD_SHAPE_RECT)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetLayerSet(pcbnew.PAD.SMDMask())
    pad.SetSize(at(*size))
    pad.SetPosition(at(*pad_at))
    pad.SetNet(nets["B"])
    fp.Add(pad)
    board.Add(fp)
    before = {t.m_Uuid.AsString() for t in board.GetTracks()}
    assert RF.maze(board, "A", None, lambda *_: NEED, WIDE, ["F.Cu"], box(0, 0, 20, 12))
    gap = []
    for t in board.GetTracks():
        if t.m_Uuid.AsString() not in before:
            s, e = t.GetStart(), t.GetEnd()
            g = LineString([(mm(s.x), mm(s.y)), (mm(e.x), mm(e.y))]).buffer(mm(t.GetWidth()) / 2)
            gap.append(g.distance(RF._pad_poly(pad)))
    return min(gap), len(RF._pieces(board, "A")) == 1


def test_a_wide_line_does_not_ride_on_a_thin_one_next_to_a_pad():
    # 细线刚好离 B 的焊盘 0.2 mm；要接上的另一块，最近的落脚点正对着焊盘
    gap, joined = _scene([((8.5, 5.125), (16, 5.125)), ((8.5, 8.125), (9.5, 8.125))], (10, 4.6), (4, 0.5))
    assert joined and gap >= NEED


def test_a_diagonal_step_does_not_cut_the_corner_of_a_pad():
    """两个格子都空，斜着连过去却蹭到圆角（Windows 上布的温室控制，差 0.001 mm）：焊盘挪着试一圈"""
    short = []
    for dx in range(5):
        for dy in range(5):
            at = (9.0 + dx * 0.05, 6.0 + dy * 0.05)
            gap, joined = _scene([((5, 3.125), (7, 3.125)), ((11, 8.875), (13, 8.875))], at, (1.5, 1.5))
            assert joined
            if gap < NEED:
                short.append((at, round(gap, 4)))
    assert short == []
