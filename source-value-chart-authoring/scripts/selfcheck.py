#!/usr/bin/env python3
"""End-to-end self-check on three synthetic figure cases (NOT hidden cases).

A: grouped bar from CSV with SD error bars (long format control/treated).
B: 4-panel XLSX figure — line, scatter+error, heatmap, box — exercising all charts.
C: source-preserving edit of an existing SVG (text labels, one bar colour, added note)
   with untouched-element audit + PNG/PDF round-trip.
Negative tests: wrong plotted value, missing source locator, out-of-range row, wrong column.

Usage: python3 selfcheck.py [--work <dir>]
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from commonlib import read_json, write_json, write_text  # noqa: E402


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(args))
        print(r.stdout[-2500:])
        print(r.stderr[-2500:])
    return r


def make_xlsx(path, sheets):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        rels = []
        for i, (name, rows) in enumerate(sheets, start=1):
            xr = []
            for r, row in enumerate(rows, start=1):
                cells = []
                for c, val in enumerate(row):
                    ref = f"{chr(65 + c)}{r}"
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc}</t></is></c>')
                xr.append(f'<row r="{r}">' + "".join(cells) + "</row>")
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + "".join(xr) + "</sheetData></worksheet>")
            rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, start=1))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", '<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"></sst>')
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(sheets) + 1)) + "</Types>")


def load_table(work, tid):
    return read_json(work / "tables" / f"{tid}.json")


def pt(tb, row, col, y, x=None):
    return {"x": x, "y": y, "source": {"file": tb["file"], "sheet": tb.get("sheet", ""), "col": col, "row": row, "value": y}}


def case_a(base):
    inp, work, out = base / "in_a", base / "work_a", base / "out_a"
    for d in (inp, work, out):
        if d.exists():
            shutil.rmtree(d)
    inp.mkdir(parents=True)
    with open(inp / "enzyme_assay.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["condition", "treatment", "mean_activity_U_per_mg", "sd"])
        w.writerow(["baseline", "Control", 12.4, 1.1])
        w.writerow(["baseline", "Treated", 15.9, 1.4])
        w.writerow(["24h", "Control", 13.1, 1.3])
        w.writerow(["24h", "Treated", 22.8, 2.0])
        w.writerow(["48h", "Control", 11.8, 0.9])
        w.writerow(["48h", "Treated", 31.6, 2.7])
    write_json(inp / "case.json", {"case_id": "SYN-FIG-A", "title": "Enzyme activity by condition and treatment",
                                   "task_instruction": "Create a source-bound grouped bar chart with SD error bars.",
                                   "output_contract": {"case_id": "原样保留", "figure": "可编辑 SVG 图稿", "png": "PNG 预览", "pdf": "PDF 导出", "source_map": "值到源数据映射"}})
    write_text(inp / "task.md", "# Synthetic figure case A (not a hidden case)\n")
    work.mkdir()
    assert run([str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    assert run([str(HERE / "read_sources.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    tb = load_table(work, "Tenzyme_assay_csv")
    assert tb["header"][:2] == ["condition", "treatment"], tb["header"]
    rows = tb["rows"]
    xs = ["baseline", "24h", "48h"]
    series = []
    for tr in ("Control", "Treated"):
        pts = []
        for x in xs:
            for r in rows:
                if r["values"][0] == x and r["values"][1] == tr:
                    y = float(r["values"][2])
                    p = pt(tb, r["__row__"], "mean_activity_U_per_mg", y, x)
                    p["err"] = float(r["values"][3])
                    pts.append(p)
        series.append({"name": tr, "points": pts})
    spec = {
        "case_id": "SYN-FIG-A", "figure_id": "figure_a", "title": "Enzyme activity by condition and treatment",
        "subtitle": "Mean +/- SD; n = 3 independent wells per bar (synthetic example)",
        "caption": "Synthetic example for self-check. Values map to enzyme_assay.csv cells.",
        "source_note": "Source: enzyme_assay.csv, columns condition/treatment/mean_activity_U_per_mg/sd.",
        "width_mm": 150, "height_mm": 100, "layout": {"columns": 1},
        "style": {"font_size": 11, "dpi": 300, "grid": True, "show_values": False},
        "panels": [{"id": "A", "chart": "grouped_bar", "title": "",
                    "x": {"label": "Time", "unit": "h", "values": xs},
                    "y": {"label": "Activity", "unit": "U/mg"},
                    "series": series,
                    "annotations": [{"x1": "baseline", "x2": "48h", "y": 34.5, "text": "treatment x time (see stats file)"}]}],
    }
    write_json(work / "chartspec.json", spec)
    assert run([str(HERE / "validate_spec.py"), "--work", str(work)]).returncode == 0
    assert run([str(HERE / "render_figure.py"), "--spec", str(work / "chartspec.json"), "--out", str(out), "--work", str(work)]).returncode == 0
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out), "--input", str(inp)])
    assert r.returncode == 0, r.stdout
    res = read_json(out / "result.json")
    assert res["status"] == "ok" and res["figure_id"] == "figure_a"
    for k in ("figure", "png", "pdf", "source_map", "case_id"):
        assert k in res, k
    man = read_json(out / "figure_manifest.json")
    assert man["render"]["pdf_text_mode"] == "vector", man["render"].get("pdf_text_mode")
    assert man["render"]["svg_has_image"] is False and man["render"]["svg_text_elements"] > 5
    assert (man["render"].get("png_nonwhite_ratio") or 0) > 0.01
    print(f"SELFCHECK figure_a: PASS marks={man['source_marks']} pdf_mode={man['render']['pdf_text_mode']} png={man['render'].get('png_size')}")
    return work, out, inp, spec


def case_b(base):
    inp, work, out = base / "in_b", base / "work_b", base / "out_b"
    for d in (inp, work, out):
        if d.exists():
            shutil.rmtree(d)
    inp.mkdir(parents=True)
    rng = random.Random(9)
    tc = [["time_h", "Batch B1", "Batch B2", "Batch B3"]]
    for t in [0, 2, 4, 8, 12, 24]:
        tc.append([t, round(50 * math.exp(-0.10 * t) + rng.gauss(0, 0.6), 2),
                   round(48 * math.exp(-0.09 * t) + rng.gauss(0, 0.6), 2),
                   round(52 * math.exp(-0.12 * t) + rng.gauss(0, 0.6), 2)])
    dr = [["dose_uM", "response_frac", "sd"]]
    for d, r in [(0.01, 0.05), (0.1, 0.18), (0.3, 0.41), (1.0, 0.72), (3.0, 0.88), (10.0, 0.91)]:
        dr.append([d, r, round(0.03 + 0.01 * rng.random(), 3)])
    hm = [["row_label", "col_label", "value"]]
    for ri, row in enumerate(["Gene A", "Gene B", "Gene C"]):
        for ci, col in enumerate(["0h", "6h", "12h", "24h"]):
            hm.append([row, col, round(1.0 + ri * 0.4 + ci * 0.7 + rng.gauss(0, 0.1), 2)])
    bx = [["group", "measurement"]]
    for g, mu in [("WT", 10.0), ("Het", 8.2), ("KO", 5.1)]:
        for i in range(12):
            bx.append([g, round(mu + rng.gauss(0, 1.2), 2)])
    make_xlsx(inp / "figure_data.xlsx", [("TimeCourse", tc), ("DoseResponse", dr), ("Heatmap", hm), ("BoxData", bx)])
    write_json(inp / "case.json", {"case_id": "SYN-FIG-B", "title": "Four-panel figure from a workbook",
                                   "task_instruction": "Create a 2x2 multi-panel figure from figure_data.xlsx.",
                                   "output_contract": {"case_id": "原样保留", "deliverable": "多面板图稿 SVG", "result": "结构化结果"}})
    write_text(inp / "task.md", "# Synthetic figure case B (not a hidden case)\n")
    work.mkdir()
    assert run([str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    assert run([str(HERE / "read_sources.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    t_tc = load_table(work, "Tfigure_data_xlsx-TimeCourse")
    t_dr = load_table(work, "Tfigure_data_xlsx-DoseResponse")
    t_hm = load_table(work, "Tfigure_data_xlsx-Heatmap")
    t_bx = load_table(work, "Tfigure_data_xlsx-BoxData")
    assert len(t_tc["rows"]) == 6 and len(t_hm["rows"]) == 12, (len(t_tc["rows"]), len(t_hm["rows"]))
    # panel A: line
    xs = [float(r["values"][0]) for r in t_tc["rows"]]
    line_series = []
    for ci in range(1, 4):
        col = t_tc["header"][ci]
        pts = []
        for r in t_tc["rows"]:
            y = float(r["values"][ci])
            pts.append(pt(t_tc, r["__row__"], col, y, float(r["values"][0])))
        line_series.append({"name": col, "points": pts})
    # panel B: scatter + error
    sc_pts = []
    for r in t_dr["rows"]:
        x = float(r["values"][0])
        y = float(r["values"][1])
        p = pt(t_dr, r["__row__"], "response_frac", y, x)
        p["err"] = float(r["values"][2])
        sc_pts.append(p)
    # panel C: heatmap
    hm_cols, hm_rows = [], []
    cells = []
    for r in t_hm["rows"]:
        rl, cl, v = r["values"][0], r["values"][1], float(r["values"][2])
        if cl not in hm_cols:
            hm_cols.append(cl)
        if rl not in hm_rows:
            hm_rows.append(rl)
        cells.append({"x": cl, "row": rl, "value": v, "source": {"file": t_hm["file"], "sheet": t_hm["sheet"], "col": "value", "row": r["__row__"], "value": v}})
    # panel D: box
    groups = ["WT", "Het", "KO"]
    box_series = []
    for g in groups:
        pts = []
        for r in t_bx["rows"]:
            if r["values"][0] == g:
                pts.append({"y": float(r["values"][1]), "source": {"file": t_bx["file"], "sheet": t_bx["sheet"], "col": "measurement", "row": r["__row__"], "value": float(r["values"][1])}})
        box_series.append({"name": g, "points": pts})
    spec = {
        "case_id": "SYN-FIG-B", "figure_id": "figure_b", "title": "Four-panel source-bound figure from figure_data.xlsx",
        "subtitle": "Line, dose-response, heatmap and group comparison; every mark carries its source cell",
        "caption": "Synthetic 4-panel example for self-check.",
        "source_note": "Source: figure_data.xlsx sheets TimeCourse, DoseResponse, Heatmap, BoxData.",
        "width_mm": 210, "height_mm": 170, "layout": {"columns": 2},
        "style": {"font_size": 11, "dpi": 300, "grid": True, "show_values": True, "sig_figs": 3},
        "panels": [
            {"id": "A", "chart": "line", "title": "Hydrolysis time course", "x": {"label": "Time", "unit": "h"}, "y": {"label": "Remaining drug", "unit": "ug/mL"}, "series": line_series},
            {"id": "B", "chart": "scatter", "title": "Dose-response", "x": {"label": "Dose", "unit": "uM"}, "y": {"label": "Response", "unit": "fraction"}, "series": [{"name": "response", "points": sc_pts}]},
            {"id": "C", "chart": "heatmap", "title": "Expression matrix", "x": {"label": "Time", "unit": "", "values": hm_cols}, "y": {"label": "Gene", "unit": "", "values": hm_rows}, "series": [{"name": "matrix", "points": cells}]},
            {"id": "D", "chart": "box", "title": "Group comparison", "x": {"label": "Group"}, "y": {"label": "Measurement", "unit": "a.u."}, "series": box_series},
        ],
    }
    write_json(work / "chartspec.json", spec)
    v = run([str(HERE / "validate_spec.py"), "--work", str(work)])
    assert v.returncode == 0, v.stdout
    assert run([str(HERE / "render_figure.py"), "--spec", str(work / "chartspec.json"), "--out", str(out), "--work", str(work)]).returncode == 0
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out), "--input", str(inp)])
    assert r.returncode == 0, r.stdout
    man = read_json(out / "figure_manifest.json")
    assert man["render"]["pdf_text_mode"] == "vector", man["render"].get("pdf_text_mode")
    assert man["source_marks"] == 18 + 6 + 12 + 36, man["source_marks"]
    print(f"SELFCHECK figure_b: PASS marks={man['source_marks']} pdf_mode={man['render']['pdf_text_mode']} png={man['render'].get('png_size')}")
    return work, out, inp, spec


def case_c(base, work_a, out_a, inp_a):
    inp, work, out = base / "in_c", base / "work_c", base / "out_c"
    for d in (inp, work, out):
        if d.exists():
            shutil.rmtree(d)
    inp.mkdir(parents=True)
    work.mkdir()
    shutil.copy(out_a / "figure_a.svg", inp / "source_figure.svg")
    write_json(inp / "case.json", {"case_id": "SYN-FIG-C", "title": "Edit labels and one bar colour, preserve source",
                                   "task_instruction": "Edit the existing SVG: rename Control to Vehicle, recolour the Treated 48h bar, add a note; everything else unchanged.",
                                   "output_contract": {"case_id": "原样保留", "figure": "编辑后的 SVG", "png": "PNG", "pdf": "PDF"}})
    write_text(inp / "task.md", "# Synthetic figure case C (not a hidden case)\n")
    assert run([str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    assert run([str(HERE / "read_sources.py"), "--input", str(inp), "--work", str(work)]).returncode == 0
    fig_inv = read_json(work / "figures.json")["figures"][0]["svg"]
    assert fig_inv["texts"] and not fig_inv["has_image"]
    assert any("Control" in t["text"] for t in fig_inv["texts"])
    # find the Treated/48h bar data-source by inspecting svg data attrs
    svg_text = (inp / "source_figure.svg").read_text(encoding="utf-8")
    import re
    m = re.search(r'<rect[^>]*data-source="([^"]*)"[^>]*data-value="31\.6"[^>]*>', svg_text)
    if not m:
        m = re.search(r'<rect[^>]*data-value="31\.6"[^>]*data-source="([^"]*)"[^>]*>', svg_text)
    assert m, "could not find 48h Treated bar in synthetic SVG"
    src_label = m.group(1)
    plan = {
        "source_svg": "source_figure.svg", "output_id": "figure_c", "dpi": 200,
        "operations": [
            {"op": "replace_text", "old": "Control", "new": "Vehicle control", "all": True},
            {"op": "reflow_legend"},
            {"op": "set_attr", "select": {"data-source": src_label}, "attrs": {"fill": "#009E73"}},
            {"op": "add_text", "x": 410, "y": 22, "text": "Edited: labels + one bar colour", "size": 8, "role": "edit-note"},
        ],
    }
    write_json(work / "edit_plan.json", plan)
    assert run([str(HERE / "edit_svg.py"), "--plan", str(work / "edit_plan.json"), "--input", str(inp), "--work", str(work), "--out", str(out)]).returncode == 0
    rep = read_json(work / "edit_report.json")
    assert rep["ok"] and rep["changed_elements"] >= 1 and rep["changed_elements"] <= 14, rep
    new_inv = read_json(work / "edit_report.json")["after"]
    assert any("Vehicle control" in t["text"] for t in new_inv["texts"])
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out), "--input", str(inp)])
    assert r.returncode == 0, r.stdout
    res = read_json(out / "result.json")
    assert res["status"] == "ok" and res["mode"] == "edit"
    assert (out / "figure_c.png").exists() and (out / "figure_c.pdf").exists()
    print(f"SELFCHECK figure_c: PASS changed={rep['changed_elements']} png={rep.get('png_size')} pdf_mode={rep.get('pdf_text_mode')}")
    return work, out, inp


def negative_tests(base, work_a, spec_a):
    import copy
    cases = {}
    s = copy.deepcopy(spec_a)
    s["panels"][0]["series"][0]["points"][0]["y"] = 99.9
    cases["wrong_value"] = s
    s = copy.deepcopy(spec_a)
    del s["panels"][0]["series"][0]["points"][0]["source"]
    cases["missing_source"] = s
    s = copy.deepcopy(spec_a)
    s["panels"][0]["series"][0]["points"][0]["source"]["row"] = 999
    cases["bad_row"] = s
    s = copy.deepcopy(spec_a)
    s["panels"][0]["series"][0]["points"][0]["source"]["col"] = "not_a_column"
    cases["bad_col"] = s
    ok = True
    for tag, spec in cases.items():
        p = work_a / f"chartspec_neg_{tag}.json"
        write_json(p, spec)
        r = run([str(HERE / "validate_spec.py"), "--work", str(work_a), "--spec", str(p)])
        rejected = r.returncode != 0
        print(f"NEGATIVE {tag}: {'REJECTED as expected' if rejected else 'NOT REJECTED (BUG)'}")
        ok = ok and rejected
    # CJK title -> SVG text retains CJK, PDF falls back to raster honestly
    s = copy.deepcopy(spec_a)
    s["title"] = "酶活性随条件与处理的变化"
    s["figure_id"] = "figure_cjk"
    p = work_a / "chartspec_cjk.json"
    write_json(p, s)
    out = base / "out_cjk"
    assert run([str(HERE / "render_figure.py"), "--spec", str(p), "--out", str(out), "--work", str(work_a)]).returncode == 0
    man = read_json(work_a / "render_manifest.json")
    assert man["pdf_text_mode"] == "raster_fallback" and "酶活性" in (out / "figure_cjk.svg").read_text(encoding="utf-8")
    print("CJK: SVG keeps <text> in Chinese; PDF mode = raster_fallback (reported honestly)")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    base = Path(a.work) if a.work else HERE.parent / "work" / "selfcheck"
    base.mkdir(parents=True, exist_ok=True)
    wa, oa, ia, sa = case_a(base)
    wb, ob, ib, sb = case_b(base)
    wc, oc, ic = case_c(base, wa, oa, ia)
    neg = negative_tests(base, wa, sa)
    print("SELFCHECK RESULT:", "PASS" if neg else "FAIL", "(3 synthetic figure cases + 4 negative spec tests + CJK fallback)")
    return 0 if neg else 1


if __name__ == "__main__":
    sys.exit(main())
