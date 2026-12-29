# -*- coding: utf-8 -*-
"""资料包里的 English 文件夹：检查报告的英文版，加一张“每个文件是什么、每列是什么”的说明。

判定和数照抄中文报告，一项不多、一项不少；译不出的原样留中文，不猜。"""

from __future__ import annotations

import html
import re

from wqeda.i18n import en, en_html
from wqeda.mfg.__main__ import EN_NAMES

WORD = {"fail": "Fail", "unknown": "Unknown", "pending": "To verify", "pass": "Pass"}
COLOUR = {"fail": "#a8231b", "unknown": "#7d5a00", "pending": "#7d5a00", "pass": "#14613f"}
WARN = "Drafted by AI and not verified on hardware. Not ready for production."
FILES = [
    (
        "design.yaml",
        "Design description: requirement, function blocks and parameters. Editable text.",
    ),
    ("制造/gerber.zip", "Gerber and drill files for the board supplier."),
    ("制造/bom.csv", "Bill of materials."),
    ("制造/pos.csv", "Placement positions (x, y, rotation, side)."),
    (
        "生产资料/贴片程序.csv",
        "Placement program, generic table. Columns: order, reference, part number, value, "
        "package, side (顶 top, 底 bottom), X mm, Y mm, angle, machine (高速 high-speed, 多功能 "
        "multi-function), body length mm, body width mm, largest nozzle diameter mm, "
        "polarised.",
    ),
    (
        "生产资料/在线测试.csv",
        "In-circuit test. Columns: number, what is measured (电阻 resistor, 电容 capacitor, 二极管 "
        "diode, 短路 short), reference, net A, net B, nominal, lower limit, upper limit, unit, "
        "note.",
    ),
    (
        "生产资料/扎针表.csv",
        "Probe list. Columns: net, probe on, reference.pin, X mm, Y mm, note (扎不到 cannot be "
        "reached).",
    ),
    (
        "生产资料/功能测试.csv",
        "Functional test. Columns: step, function block, what to test, how, where to measure, "
        "nominal, lower limit, upper limit, unit, where the limit comes from. 未知 means an "
        "engineer must set the value.",
    ),
    ("生产资料/生产资料.md", "Summary of the production files, in Chinese."),
    ("生产资料/产品包.json", "Product package read by the WenQuest factory software."),
    ("生产资料/mfg.json", "The same production data for other programs."),
    ("报告/report.html", "Full report in Chinese, with the temperature map."),
    ("报告/report.md", "The same report as plain text, in Chinese."),
    ("报告/calc.html", "Calculations for every function block, in Chinese. English copy: English/calculations.html."),
    ("报告/calc.md", "The same calculations as plain text, in Chinese."),
    ("报告/board-model.json.gz", "Board geometry as data, for other programs."),
    ("报告/report.json", "The report as data, for other programs."),
    ("English/report.html", "Every check result, in English."),
    ("English/calculations.html", "Calculations for every function block, in English."),
    ("English/functional-test.csv", "Functional test in English, same rows and values."),
    ("English/in-circuit-test.csv", "In-circuit test in English, same rows and values."),
    ("English/probes.csv", "Probe list in English, same rows and values."),
    ("English/placement.csv", "Placement program in English, same rows and values."),
]


DIRS = {"制造": "fabrication", "生产资料": "production", "报告": "report-zh"}


def english_name(n):
    """中文名的包里的路径 → 英文名的包里的路径"""
    head, _, tail = n.partition("/")
    return "{}/{}".format(DIRS[head], EN_NAMES.get(tail, tail)) if head in DIRS else n


FILES += [(english_name(n), what) for n, what in FILES if english_name(n) != n]


def first(count):
    """英文名的包最外面那张 README.txt"""
    return (
        WARN + "\nChecks: pass {pass}, fail {fail}, to verify {pending}, unknown {unknown}.\n"
        "“Unknown” means part data is missing. It is not a pass.\n"
        "Start with English/README.txt. It lists every file. Names ending in -zh hold Chinese text.\n"
    ).format(**count)


def rows_of(rep):
    """中文报告里计数的每一项，按同样的口径（wqeda/report.py 的 count）"""
    out = []
    for u in rep["electrical"]["units"]:
        out += [(u["name"], c["name"], c["status"], c["have"], c["need"], c["unit"], c["rule"]) for c in u["checks"]]
    for title, rows in (("Fabrication, files and nets", rep["process"]), ("Layout rules", rep["layout"])):
        out += [(title, r["name"], r["status"], r["value"], r["limit"], r["unit"], r.get("detail") or "") for r in rows]
    th = rep["thermal"]
    for r in (th or {}).get("rows", []):
        if r["model"] in ("mosfet", "calc"):
            name = "Board temperature at " + r["ref"]
            out.append(("Temperature (estimate)", name, r["status"], r.get("t_board_c"), r.get("t_limit_c"), "℃", ""))
    if th and not th["rows"]:
        out.append(("Temperature (estimate)", "Board temperature", th["status"], None, None, "℃", th["detail"]))
    return out


def _num(v):
    if v is None:
        return ""
    return "{:g}".format(float("{:.4g}".format(v))) if isinstance(v, (int, float)) else html.escape(en(str(v)))


def report(rep, gaps):
    e = lambda s: html.escape(en(s) if isinstance(s, str) else str(s))  # noqa: E731
    n = rep["count"]
    L = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{} board report</title><style>"
        "body{{font:15px/1.6 'Segoe UI',system-ui,sans-serif;max-width:1000px;margin:32px auto;padding:0 20px;"
        "color:#17231d}}"
        "table{{border-collapse:collapse;width:100%}}td,th{{border-top:1px solid #cfd8d1;padding:6px 10px;"
        "text-align:left;vertical-align:top}}.n{{min-width:80px}}h2{{margin-top:32px}}</style></head><body>".format(html.escape(rep["name"])),
        "<h1>Board report: {} (rev {})</h1><p><b>{}</b></p>".format(html.escape(rep["name"]), e(rep["rev"]), WARN),
        "<p>Pass {pass}, fail {fail}, to verify {pending}, unknown {unknown}. “Unknown” means part data is missing. "
        "It is not a pass. “To verify” means nobody has compared the data with the datasheet.</p>".format(**n),
        "<p>Checked against: {}</p>".format(
            "a fictional example factory" if rep["fictional_factory"] else e(rep["factory"] or "")
        ),
    ]
    last = None
    for group, name, status, have, need, unit, note in rows_of(rep):
        if group != last:
            L.append(("</table>" if last else "") + "<h2>{}</h2><table>".format(e(group)))
            L.append("<tr><th>Check</th><th>Result</th><th>Value</th><th>Limit</th><th>Rule or note</th></tr>")
            last = group
        value, limit = ("{} {}".format(_num(v), e(unit)).strip() if v is not None else "" for v in (have, need))
        L.append(
            "<tr><td>{}</td><td style='color:{}'><b>{}</b></td>"
            "<td class='n'>{}</td><td class='n'>{}</td><td>{}</td></tr>".format(
                e(name), COLOUR[status], WORD[status], value, limit, e(note)
            )
        )
    L.append("</table>" if last else "")
    todo = "".join("<li>{}</li>".format(e(g)) for g in gaps)
    L.append("<h2>Still missing for production</h2><ul>{}</ul>".format(todo))
    L.append("</body></html>\n")
    return "\n".join(L)


def calculations(page):
    """计算书英文版。中文版标题后面跟着英文名，译完成了两遍，去掉一遍"""
    return re.sub(r"<h2>([^<]+) <span class='sub'>\1</span></h2>", r"<h2>\1</h2>", en_html(page))


def readme(count, names):
    """names：包里真有的文件；说明里没写到的也列出来，不漏"""
    known = dict(FILES)
    L = [WARN, "Checks: pass {pass}, fail {fail}, to verify {pending}, unknown {unknown}.".format(**count), ""]
    L.append("Files in this package. The English folder holds the documents you need to read. "
             "This list also explains the Chinese files. Text you typed yourself "
             "and original datasheet titles are not translated.\n")
    for n in names:
        L.append("{}\n    {}".format(n, known.get(n, "")).rstrip())
    return "\n".join(L) + "\n"
