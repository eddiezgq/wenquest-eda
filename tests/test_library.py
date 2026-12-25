# -*- coding: utf-8 -*-
"""E2：来源登记的拦截、品类参数表。"""

import copy
import os

import yaml

from wqeda import library, parts
from wqeda.schema import structure

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "data", "sources.yaml"), encoding="utf-8") as _f:
    SOURCES = yaml.safe_load(_f)
PARTS = parts.Devices.load().entries


def refused(names, sources):
    """不许进公共库的器件：来源没登记，或条款没核准（立规矩之前就在的除外）"""
    ok = {p for s in sources["sources"] if s["terms_checked"] for p in s["parts"]}
    return sorted(set(names) - ok - set(sources["before_gate"]))


def test_no_part_without_a_cleared_source():
    assert refused(PARTS, SOURCES) == []
    assert refused([*PARTS, "NEW-PART"], SOURCES) == ["NEW-PART"]
    src = copy.deepcopy(SOURCES)
    src["sources"][0]["parts"].append("NEW-PART")
    assert refused(["NEW-PART"], src) == ["NEW-PART"]  # 登记了、条款没核准，照样不许
    src["sources"][0]["terms_checked"] = True
    assert refused(["NEW-PART"], src) == []


def test_register_matches_the_library():
    assert len(SOURCES["before_gate"]) <= 30 and set(SOURCES["before_gate"]) <= set(PARTS)  # 名单只减不增
    listed = [p for s in SOURCES["sources"] for p in s["parts"]]
    assert sorted(listed) == sorted(PARTS) and len(set(listed)) == len(listed)
    for s in SOURCES["sources"]:
        assert s["terms_note"] and (not s["terms_checked"] or s["terms_url"])
        for d in s["documents"]:
            assert d["url"] == PARTS[d["part"]]["datasheet"]["url"]


def test_category_table():
    cats = library.categories()
    assert set(cats) == set(structure.schema("part")["properties"]["category"]["enum"])
    for c, rows in cats.items():
        for k, m in rows.items():
            assert m["lo"] < m["hi"], (c, k)
            assert all(q in rows for q in (m["key"] if isinstance(m.get("key"), list) else [])), (c, k)


def test_existing_parts_fit_the_table():
    assert {n: library.missing(p) for n, p in PARTS.items() if library.missing(p)} == {}
    assert [s for p in PARTS.values() for s in library.suspicious(p)] == []


def test_unit_slip_and_missing_are_found():
    p = copy.deepcopy(PARTS["BSC040N08NS5"])
    p["params"]["rds_on_max"]["value"] = 4000
    p["params"]["vds"]["unit"] = "mV"
    del p["params"]["tj_max"]
    bad = library.suspicious(p)
    assert len(bad) == 2 and any("4000" in b for b in bad) and any("mV" in b for b in bad)
    assert library.missing(p) == [("tj_max", "最高结温")]
