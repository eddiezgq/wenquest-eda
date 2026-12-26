# -*- coding: utf-8 -*-
"""E7：按网格接线时，不许把宽线叠在自己那段贴着别人焊盘的细线上（两块 AI 设计的板子各出过一处间距错误）。"""

import pytest

pcbnew = pytest.importorskip("pcbnew")
NEED, WIDE, THIN = 0.2, 0.25, 0.15


def test_a_wide_line_does_not_ride_on_a_thin_one_next_to_a_pad():
    from shapely.geometry import LineString, box

    from wqeda.gen import route_fit as RF

    mm, at = pcbnew.ToMM, lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    board = pcbnew.BOARD()
    nets = {}
    for n in ("A", "B"):
        nets[n] = pcbnew.NETINFO_ITEM(board, n)
        board.Add(nets[n])

    def line(a, b, w, net):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(at(*a))
        t.SetEnd(at(*b))
        t.SetWidth(pcbnew.FromMM(w))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(nets[net])
        board.Add(t)
        return t

    line((8.5, 5.125), (16, 5.125), THIN, "A")  # 细线，刚好离 B 的焊盘 0.2 mm
    line((8.5, 8.125), (9.5, 8.125), THIN, "A")  # 要接上的另一块，最近的落脚点正对着焊盘
    fp = pcbnew.FOOTPRINT(board)
    fp.SetPosition(at(10, 4.6))
    pad = pcbnew.PAD(fp)
    pad.SetShape(pcbnew.PAD_SHAPE_RECT)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetLayerSet(pcbnew.PAD.SMDMask())
    pad.SetSize(at(4, 0.5))
    pad.SetPosition(at(10, 4.6))
    pad.SetNet(nets["B"])
    fp.Add(pad)
    board.Add(fp)
    before = {t.m_Uuid.AsString() for t in board.GetTracks()}
    assert RF.maze(board, "A", None, lambda *_: NEED, WIDE, ["F.Cu"], box(0, 0, 20, 12))
    fresh = [t for t in board.GetTracks() if t.m_Uuid.AsString() not in before]
    copper = RF._pad_poly(pad)
    for t in fresh:
        s, e = t.GetStart(), t.GetEnd()
        g = LineString([(mm(s.x), mm(s.y)), (mm(e.x), mm(e.y))]).buffer(mm(t.GetWidth()) / 2)
        assert g.distance(copper) >= NEED
    assert fresh and len(RF._pieces(board, "A")) == 1
