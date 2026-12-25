# -*- coding: utf-8 -*-
"""格式 1.0 的结构核对（ADR-0006）：自己写的核对程序和 jsonschema 库逐条对照，结论必须一样；转换程序。"""

import copy
import glob
import os
import random

import jsonschema
import pytest
import yaml

from wqeda import parts
from wqeda.blocks import docs
from wqeda.schema import capability, design, migrate, structure

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = {
    "design": ["designs/drv-joint/design.yaml", "designs/ctrl-ls/design.yaml"],
    "variant": ["designs/drv-joint-b/variant.yaml", "examples/*/variant.yaml"],
    "part": ["parts/*.yaml"],
    "block": ["wqeda/blocks/*.yaml"],
    "capability": ["examples/factories/*.yaml"],
}
JUNK = [None, True, 0, -1, 1.5, "", "x", [], [1], {}, {"x": 1}]


def _docs(kind):
    paths = [p for g in FILES[kind] for p in sorted(glob.glob(os.path.join(ROOT, g)))]
    assert paths
    return [design.read_yaml(p) for p in paths]


def _spoil(doc, rnd):
    """随机改坏一处：删字段、加字段、换值、删列表项"""
    node = doc
    while True:
        keys = list(node) if isinstance(node, dict) else list(range(len(node)))
        if not keys:
            return
        k = rnd.choice(keys)
        if isinstance(node[k], (dict, list)) and node[k] and rnd.random() < 0.85:
            node = node[k]
            continue
        act = rnd.random()
        if act < 0.25:
            del node[k]
        elif act < 0.4 and isinstance(node, dict):
            node["extra_field"] = rnd.choice(JUNK)
        else:
            node[k] = copy.deepcopy(rnd.choice(JUNK))
        return


@pytest.mark.parametrize("kind", sorted(FILES))
def test_same_verdict_as_jsonschema(kind):
    sch = structure.schema(kind)
    jsonschema.Draft202012Validator.check_schema(sch)
    ref = jsonschema.Draft202012Validator(sch)
    rnd = random.Random(20261225)
    files = _docs(kind)
    for d in files:
        assert structure.check(kind, d) == [] and ref.is_valid(d)
    bad = 0
    for i in range(400):
        d = copy.deepcopy(files[i % len(files)])
        _spoil(d, rnd)
        mine = structure.check(kind, d)
        assert (not mine) == ref.is_valid(d), (mine, [e.message for e in ref.iter_errors(d)])
        bad += bool(mine)
    assert bad > 100  # 确实改坏了不少，不是走过场


def test_unknown_keyword_is_refused():
    with pytest.raises(ValueError, match="没实现"):
        structure._check("x", {"type": "string", "format": "date"}, "")


def test_old_format_says_how_to_convert():
    for f in (design.validate_design, parts.validate, capability.validate):
        kind = {design.validate_design: "design", parts.validate: "part", capability.validate: "capability"}[f]
        assert any("migrate" in m for m in f({"format": "wqeda.{}/1".format(kind)}))
    assert any("migrate" in m for m in design.validate_variant({"format": "wqeda.variant/1"}, {}))


def _old(text):
    """把 1.0 的设计描述退回旧写法：去掉单元编号和端口"""
    doc = yaml.safe_load(text)
    doc["format"] = "wqeda.design/1"
    for b in doc["blocks"]:
        for u in b.get("units") or []:
            del u["id"], u["ports"]
    return doc


@pytest.mark.parametrize("name", ["drv-joint", "ctrl-ls"])
def test_migrate_design_keeps_the_circuit(name):
    with open(os.path.join(ROOT, "designs", name, "design.yaml"), encoding="utf-8") as f:
        text = f.read()
    old = _old(text)
    new = yaml.safe_load(migrate.migrate("# 注释要留着\n" + yaml.safe_dump(old, allow_unicode=True, sort_keys=False)))
    assert new == yaml.safe_load(text)
    assert design.expand(old) == design.expand(new)


def test_migrate_keeps_comments_and_asks_for_what_it_cannot_know():
    old = "# 来历\nformat: wqeda.capability/1\nfactory: 某厂  # 名字\npcb: {track_min_mm: 0.1}\n"
    with pytest.raises(ValueError, match="--source"):
        migrate.migrate(old)
    new = migrate.migrate(old, source="工厂填报")
    assert "# 来历" in new and "# 名字" in new and yaml.safe_load(new)["source"] == "工厂填报"
    with pytest.raises(ValueError, match="--category"):
        migrate.migrate("format: wqeda.part/1\npart: X\nmaker: Y\n")
    with pytest.raises(ValueError, match="不是旧格式"):
        migrate.migrate(new)


def test_capability_value_may_carry_its_own_source():
    cap = {"source": "整表", "pcb": {"track_min_mm": 0.1, "drill_min_mm": {"value": 0.2, "source": "报价单"}}}
    assert capability.value(cap, "drill_min_mm") == 0.2 and capability.source(cap, "drill_min_mm") == "报价单"
    assert capability.value(cap, "track_min_mm") == 0.1 and capability.source(cap, "track_min_mm") == "整表"
    assert capability.value(cap, "layers_max") is None
    assert set(structure.schema("capability")["properties"]["pcb"]["properties"]) == set(capability.ITEMS)


def test_bad_part_file_is_reported_not_skipped(tmp_path):
    (tmp_path / "X.yaml").write_text("format: wqeda.part/1.0\npart: X\n", encoding="utf-8")
    with pytest.raises(design.DesignError, match="X.yaml"):
        parts.Devices.load(str(tmp_path))


def test_unit_params_and_ports_are_checked():
    d = design.load_design(os.path.join(ROOT, FILES["design"][0]))
    u = next(u for b in d["blocks"] for u in b["units"] if u["type"] == "gate_drive")
    u["ports"].pop("GH_A")
    u["ports"]["GX"] = "GX"
    p = design.validate_design(d)
    assert any("GH_A 没写" in m for m in p) and any("没有端口 GX" in m for m in p)
    del u["params"]["driver"]
    u["params"]["what"] = 1
    p = design.validate_design(d)
    assert any("缺参数 driver" in m for m in p) and any("不认识的参数 what" in m for m in p)
    assert docs.check_unit({"type": "nope"}) == ["不认识的功能块种类 nope"]
