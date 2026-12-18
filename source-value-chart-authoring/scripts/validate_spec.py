#!/usr/bin/env python3
"""Validate chartspec.json against the real source tables.

Checks:
  * structure: case_id, figure_id, panels, chart types, series/points
  * every data point has a source locator that resolves to an existing cell
    (file#sheet!col+row) and the cell value equals the plotted value; or an
    explicit aggregation over listed rows whose recomputed value equals the plot;
    derived values require a formula + inputs
  * categorical x values are declared in panel.x.values; no duplicate x per series
  * series names unique/non-empty; palette hex; sizes sane; labels present
  * writes work/source_ledger.json (mark -> cell), used by finalize/source_map

Usage: python3 validate_spec.py [--work /app/work] [--spec work/chartspec.json]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, to_number, write_json  # noqa: E402
from figlib import DEFAULT_PALETTE  # noqa: E402

CHART_TYPES = {"bar", "grouped_bar", "stacked_bar", "line", "scatter", "heatmap", "box"}
HEX_RE = __import__("re").compile(r"^#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?$")


def close(a, b, rel=1e-5, abs_=1e-6):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--spec", default="")
    a = ap.parse_args()
    work = Path(a.work)
    spec_path = Path(a.spec) if a.spec else work / "chartspec.json"
    errors, warnings = [], []
    spec = read_json(spec_path, default=None)
    if spec is None:
        errors.append(f"missing spec: {spec_path}")
        write_json(work / "spec_validation.json", {"ok": False, "errors": errors, "warnings": warnings})
        print("SPEC VALIDATION FAIL: 1 errors")
        print(" -", errors[0])
        return 1
    tabs_idx = read_json(work / "tables.json", default={"tables": []}).get("tables", [])
    tables = {}
    for t in tabs_idx:
        d = read_json(work / "tables" / f"{t['id']}.json", default=None)
        if d:
            tables[(d["file"], d.get("sheet", ""))] = d
            tables[("id", d["id"])] = d

    def find_table(src):
        if src.get("table_id") and ("id", src["table_id"]) in tables:
            return tables[("id", src["table_id"])]
        k = (src.get("file", ""), src.get("sheet", ""))
        if k in tables:
            return tables[k]
        # tolerate sheet naming differences
        for (f, s), d in tables.items():
            if isinstance(f, str) and f == src.get("file") and (not src.get("sheet") or s == src.get("sheet")):
                return d
        return None

    inv = read_json(work / "inventory.json", default={})
    if not spec.get("case_id"):
        errors.append("case_id missing")
    elif inv.get("case_id") and spec["case_id"] != inv["case_id"]:
        errors.append(f"case_id mismatch: spec={spec['case_id']} inventory={inv['case_id']}")
    if not spec.get("figure_id"):
        errors.append("figure_id missing")
    for k in ("width_mm", "height_mm"):
        v = to_number(spec.get(k))
        if v is None or not (20 <= v <= 600):
            warnings.append(f"{k} missing or unusual: {spec.get(k)!r} — default 170x110 mm used")
    style = spec.get("style") or {}
    for c in (style.get("palette") or DEFAULT_PALETTE):
        if not HEX_RE.match(str(c)):
            errors.append(f"style.palette color is not hex: {c!r}")
    panels = spec.get("panels") or []
    if not panels:
        errors.append("no panels")
    ledger = []
    marks = 0
    tables_used = set()
    seen_panel_ids = set()
    for pi, panel in enumerate(panels):
        where = f"panels[{pi}]"
        chart = panel.get("chart", "bar")
        if chart not in CHART_TYPES:
            errors.append(f"{where}: chart {chart!r} not in {sorted(CHART_TYPES)}")
        pid = panel.get("id", "")
        if pid in seen_panel_ids:
            errors.append(f"{where}: duplicate panel id {pid!r}")
        seen_panel_ids.add(pid)
        xcfg, ycfg = panel.get("x") or {}, panel.get("y") or {}
        if not str(ycfg.get("label", "")).strip():
            warnings.append(f"{where}: y.label empty — add the measured quantity (and unit)")
        if not str(xcfg.get("label", "")).strip():
            warnings.append(f"{where}: x.label empty — add the independent variable")
        series = panel.get("series") or []
        if not series:
            errors.append(f"{where}: no series")
        names = []
        palette = style.get("palette") or DEFAULT_PALETTE
        explicit = sum(1 for s in series if s.get("color"))
        if len(series) > len(palette) and explicit < len(series):
            warnings.append(f"{where}: {len(series)} series but palette has {len(palette)} colors — colors will repeat")
        for si, s in enumerate(series):
            sw = f"{where}.series[{si}]"
            nm = str(s.get("name", "")).strip()
            if not nm:
                errors.append(f"{sw}: name empty")
            if nm in names:
                errors.append(f"{sw}: duplicate series name {nm!r}")
            names.append(nm)
            if s.get("color") and not HEX_RE.match(str(s["color"])):
                errors.append(f"{sw}: color is not hex: {s['color']!r}")
            pts = s.get("points") or []
            if not pts:
                errors.append(f"{sw}: no points")
            seen_x = []
            for qi, p in enumerate(pts):
                pw = f"{sw}.points[{qi}]"
                marks += 1
                yv = p.get("y", p.get("value"))
                if yv is None:
                    errors.append(f"{pw}: no y/value")
                    continue
                if to_number(yv) is None:
                    errors.append(f"{pw}: y is not numeric: {yv!r}")
                    continue
                yv_f = float(yv)
                src = p.get("source") or {}
                if p.get("derived") or src.get("derived"):
                    if not (str(p.get("formula", "")).strip() and p.get("inputs")):
                        errors.append(f"{pw}: derived value needs formula + inputs")
                    else:
                        warnings.append(f"{pw}: derived value not checked against a cell (formula stated)")
                        ledger.append({"panel": pid, "series": nm, "x": p.get("x"), "y": yv_f, "derived": True,
                                       "formula": p.get("formula"), "source_label": "derived"})
                    continue
                if not src:
                    errors.append(f"{pw}: missing source locator (file/sheet/col/row) — every plotted value must map to a source cell")
                    continue
                tb = find_table(src)
                if tb is None:
                    errors.append(f"{pw}: source table not found: {src.get('file')}#{src.get('sheet', '')}")
                    continue
                tables_used.add(tb["id"])
                header = tb["header"]
                col = src.get("col")
                if isinstance(col, int):
                    col = header[col] if 0 <= col < len(header) else None
                if col is None or col not in header:
                    # tolerate omission of sheet for single-sheet CSV or trailing spaces
                    cands = [h for h in header if str(h).strip() == str(col).strip()] if col is not None else []
                    if cands:
                        col = cands[0]
                    else:
                        errors.append(f"{pw}: column {src.get('col')!r} not in {tb['file']}#{tb['sheet']} header {header[:8]}")
                        continue
                cj = header.index(col)
                rows_by_num = {r["__row__"]: r for r in tb["rows"]}
                if src.get("agg"):
                    rnums = src.get("rows") or ([src["row"]] if src.get("row") is not None else [])
                    if not rnums:
                        errors.append(f"{pw}: aggregated source needs rows")
                        continue
                    vals = []
                    for rn in rnums:
                        r = rows_by_num.get(rn)
                        if r is None:
                            errors.append(f"{pw}: row {rn} not found in {tb['file']}#{tb['sheet']}")
                            continue
                        v = to_number(r["values"][cj])
                        if v is not None:
                            vals.append(v)
                    if not vals:
                        errors.append(f"{pw}: no numeric cells for aggregation rows {rnums[:6]}")
                        continue
                    agg = src["agg"]
                    comp = sum(vals) / len(vals) if agg == "mean" else (sum(vals) if agg == "sum" else (min(vals) if agg == "min" else (max(vals) if agg == "max" else None)))
                    if comp is None:
                        errors.append(f"{pw}: unsupported agg {agg!r}")
                        continue
                    if not close(yv_f, comp, rel=1e-4, abs_=1e-6):
                        errors.append(f"{pw}: plotted {yv_f} != recomputed {agg} {comp} of rows {rnums[:6]} in {tb['file']}#{tb['sheet']}!{col}")
                    ledger.append({"panel": pid, "series": nm, "x": p.get("x"), "y": yv_f, "agg": agg,
                                   "file": tb["file"], "sheet": tb.get("sheet", ""), "col": col, "rows": rnums,
                                   "recomputed": comp, "match": close(yv_f, comp, rel=1e-4, abs_=1e-6),
                                   "source_label": f"{tb['file']}#{tb.get('sheet', '')}!{col}+rows{rnums[:6]}"})
                else:
                    rn = src.get("row")
                    r = rows_by_num.get(rn)
                    if r is None:
                        errors.append(f"{pw}: row {rn!r} not found in {tb['file']}#{tb['sheet']} (rows {min(rows_by_num) if rows_by_num else '?'}-{max(rows_by_num) if rows_by_num else '?'})")
                        continue
                    cell_raw = r["values"][cj]
                    cell = to_number(cell_raw)
                    if cell is None:
                        errors.append(f"{pw}: source cell {tb['file']}#{tb['sheet']}!{col}+r{rn} is not numeric: {cell_raw!r}")
                        continue
                    if not close(yv_f, cell):
                        errors.append(f"{pw}: plotted {yv_f} != source cell {cell} at {tb['file']}#{tb['sheet']}!{col}+r{rn}")
                    if src.get("value") is not None and not close(src["value"], cell):
                        errors.append(f"{pw}: source.value {src['value']} != cell {cell}")
                    ledger.append({"panel": pid, "series": nm, "x": p.get("x"), "y": yv_f, "file": tb["file"],
                                   "sheet": tb.get("sheet", ""), "col": col, "row": rn, "cell_value": cell,
                                   "match": close(yv_f, cell), "source_label": f"{tb['file']}#{tb.get('sheet', '')}!{col}+r{rn}"})
                xv = p.get("x", p.get("row", p.get("col")))
                key = str(xv)
                if key in seen_x and chart in ("bar", "grouped_bar", "stacked_bar", "line"):
                    errors.append(f"{pw}: duplicate x={xv!r} in the same series — use one point per category or switch to scatter")
                seen_x.append(key)
                if p.get("err") is not None:
                    e = p["err"]
                    vals = e if isinstance(e, (list, tuple)) else [e]
                    for ev in vals:
                        if to_number(ev) is None or float(ev) < 0:
                            errors.append(f"{pw}: error bar value must be a non-negative number: {e!r}")
        # categorical x declaration
        xvals = xcfg.get("values")
        if xvals and chart != "heatmap":
            xstr = [str(v) for v in xvals]
            if len(set(xstr)) != len(xstr):
                errors.append(f"{where}: x.values has duplicates")
            for s in series:
                for p in s.get("points", []):
                    if p.get("x") is not None and str(p.get("x")) not in xstr:
                        # numeric x with declared values is allowed only if numeric parsing matches
                        if not any(close(p.get("x"), v) for v in xvals if to_number(v) is not None):
                            errors.append(f"{where}: point x={p.get('x')!r} ({s.get('name')}) not in x.values {xstr[:8]}")
        if chart == "heatmap":
            if not (xcfg.get("values") and ycfg.get("values")):
                warnings.append(f"{where}: heatmap should declare x.values (columns) and y.values (rows)")
    if not ledger and not errors:
        warnings.append("no sourced data marks were validated")
    report = {"ok": not errors, "errors": errors, "warnings": warnings,
              "counts": {"panels": len(panels), "marks": marks, "points": len(ledger), "tables_used": sorted(tables_used)},
              "spec": str(spec_path)}
    write_json(work / "spec_validation.json", report)
    write_json(work / "source_ledger.json", {"figure_id": spec.get("figure_id"), "marks": ledger})
    print(f"SPEC VALIDATION {'PASS' if not errors else 'FAIL'}: marks={marks} sourced={len(ledger)} tables={len(tables_used)} errors={len(errors)} warnings={len(warnings)}")
    for e in errors[:25]:
        print(" -", e)
    for w in warnings[:12]:
        print(" ~", w)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
