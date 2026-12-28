"""测试点的线不能把供电的铺铜切成两半（12-28：Windows 上布的主控通信板，三个输出口没电）"""

import pytest

pcbnew = pytest.importorskip("pcbnew")
from shapely.geometry import LineString, box  # noqa: E402

from wqeda.gen import board as gb  # noqa: E402
from wqeda.gen import route_fit as RF  # noqa: E402


def pad(board, ref, net, x, y, w, h, layer, add=True):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(ref)
    p = pcbnew.PAD(fp)
    p.SetNumber("1")
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetSize(pcbnew.VECTOR2I(gb.MM(w), gb.MM(h)))
    on = pcbnew.LSET()
    on.AddLayer(layer)
    p.SetLayerSet(on)
    p.SetNet(net)
    fp.Add(p)
    fp.SetPosition(pcbnew.VECTOR2I(gb.MM(gb.ORIGIN[0] + x), gb.MM(gb.ORIGIN[1] + y)))
    p.SetPosition(fp.GetPosition())
    if add:
        board.Add(fp)
    return fp


def test_a_test_point_track_does_not_cut_the_supply_pour(tmp_path):
    b = pcbnew.NewBoard(str(tmp_path / "b.kicad_pcb"))
    b.SetCopperLayerCount(4)
    nets = {}
    for n in ("SIG", "VLOAD", "OTHER"):
        nets[n] = pcbnew.NETINFO_ITEM(b, n)
        b.Add(nets[n])
    ox, oy = gb.ORIGIN
    for a, c in (((0, 0), (30, 0)), ((30, 0), (30, 30)), ((30, 30), (0, 30)), ((0, 30), (0, 0))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(gb.MM(ox + a[0]), gb.MM(oy + a[1])))
        s.SetEnd(pcbnew.VECTOR2I(gb.MM(ox + c[0]), gb.MM(oy + c[1])))
        s.SetLayer(pcbnew.Edge_Cuts)
        b.Add(s)
    pad(b, "R1", nets["SIG"], 15, 8, 1, 1, pcbnew.F_Cu)
    pad(b, "R2", nets["VLOAD"], 3, 13, 1, 1, pcbnew.F_Cu)
    pad(b, "R3", nets["VLOAD"], 27, 13, 1, 1, pcbnew.F_Cu)
    pad(b, "R4", nets["OTHER"], 15, 6.5, 30, 13, pcbnew.B_Cu)  # 上半边底面占满，测试点只能去铺铜那一边
    gb.add_pour(b, nets["VLOAD"], "F.Cu", [(0.6, 11.5), (29.4, 11.5), (29.4, 14.5), (0.6, 14.5)])

    def load(_fpid):
        return pad(b, "TPX", nets["SIG"], 0, 0, 1, 1, pcbnew.B_Cu, add=False)

    RF.add_test_points(b, [("TP1", "SIG", "x")], load, lambda *_: 0.2, box(ox, oy, ox + 30, oy + 30))
    pour = box(ox + 2, oy + 12, ox + 28, oy + 14)
    mm = pcbnew.ToMM
    for t in b.GetTracks():
        if t.GetNetname() == "SIG" and t.GetClass() != "PCB_VIA" and t.IsOnLayer(pcbnew.F_Cu):
            ends = [(mm(q.x), mm(q.y)) for q in (t.GetStart(), t.GetEnd())]
            assert not LineString(ends).intersects(pour)
    gb.fill_zones(b)
    assert next(z for z in b.Zones()).GetFilledPolysList(pcbnew.F_Cu).OutlineCount() == 1


def test_the_router_never_sees_a_value_it_cannot_read():
    txt = """      (place FID3 109000.0 -106000.0 front 0.0 (PN 定位点))
      (place R1 1.0 -1.0 front 0.0 (PN "100k ±1%"))
      (place R2 1.0 -1.0 front 0.0 (PN 10k))
      (place U1 1.0 -1.0 front 0.0 (PN "TPS54360 (HSOIC)"))
"""
    got = gb.dsn_plain_values(txt)
    assert got.isascii()
    assert "(place FID3 109000.0 -106000.0 front 0.0 (PN -))" in got
    assert "(place R1 1.0 -1.0 front 0.0 (PN -))" in got
    assert "(PN 10k)" in got and '(PN "TPS54360 (HSOIC)")' in got
