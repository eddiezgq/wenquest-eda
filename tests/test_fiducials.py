# -*- coding: utf-8 -*-
"""光学定位点（ADR-0012）：写进设计描述、放上板子、挪了读得回来，不进网表和物料清单。"""

import copy
import os

import pytest
from conftest import DESIGNS

from wqeda import package, readback
from wqeda.schema import design as D

PATH = os.path.join(DESIGNS, "mc-comm", "design.yaml")
PCB = os.path.join(DESIGNS, "mc-comm", "kicad", "mc-comm.kicad_pcb")


def text():
    with open(PATH, encoding="utf-8") as f:
        return f.read()


def test_write_and_remove_leave_the_rest_alone(tmp_path):
    t = text()
    assert readback.set_fiducials(t, [[9, 74], [91, 6], [9, 6]]) == t
    none = readback.set_fiducials(t, [])
    assert "fiducials" not in none and readback.set_fiducials(none, [[9, 74], [91, 6], [9, 6]]) == t
    p = tmp_path / "d.yaml"
    p.write_text(readback.set_fiducials(t, [[10.5, 7]]), encoding="utf-8")
    assert D.expand(D.load_design(str(p)))["fiducials"] == [(10.5, 7)]


def test_wrong_shape_is_refused():
    doc = copy.deepcopy(D.load_design(PATH))
    doc["board"]["fiducials"] = [[1, 2, 3]]
    assert any("fiducials" in p or "定位点" in p for p in D.validate_design(doc))


def test_not_a_part():
    x = package.load(PATH)
    assert len(x["fiducials"]) == 3 and not any(p["ref"].startswith("FID") for p in x["parts"])
    assert "FID" not in package.cpl_csv(x) + package.bom_csv(x)


def test_on_the_board_and_back(tmp_path):
    pcbnew = pytest.importorskip("pcbnew")
    doc = D.load_design(PATH)
    kb = readback.read_kicad(PCB)
    ch = readback.compare(kb, doc)
    assert ch["none"], readback.describe(ch)
    b = pcbnew.LoadBoard(PCB)
    fid = next(f for f in b.GetFootprints() if f.GetReference() == "FID2")
    assert all(not p.GetNetname() for p in fid.Pads())
    fid.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(190.0), pcbnew.FromMM(107.0)))
    moved = str(tmp_path / "m.kicad_pcb")
    pcbnew.SaveBoard(moved, b)
    ch = readback.compare(readback.read_kicad(moved), doc)
    assert ch["fiducials"]["changed"] and "定位点改了" in readback.describe(ch) and not ch["moved"]
    assert "fiducials: [[9, 74], [90, 7], [9, 6]]" in readback.patch(text(), ch)
