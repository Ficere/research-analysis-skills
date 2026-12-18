#!/usr/bin/env python3
"""Build a source-bound draft chartspec.json from the discovered tables.

This is a starting point for the Agent: it maps every value to its cell
(file#sheet!col+row) or to an explicit mean over listed rows, and picks a
reasonable chart type / labels / units. Edit it to match the task (figure id,
titles, panels, colors, ordering, selected series, annotations).

Usage: python3 suggest_spec.py --work /app/work [--table T...] [--figure-id figure03]
                               [--agg mean|none] [--force]
Writes <work>/chartspec.json (unless it already exists and --force is not given)
and <work>/chartspec.draft.json always.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, to_number, write_json  # noqa: E402
from figlib import DEFAULT_PALETTE  # noqa: E402

UNIT_RE = re.compile(r"[\(\[\{]([^\(\)\[\]\{\}]{1,20})[\)\]\}]\s*$")
TIME_HINT = re.compile(r"(^|[_ ])(time|day|hour|min|sec|week|cycle|dose|conc|concentration|temp|wavelength|age)($|[_ ])", re.I)
GROUP_HINT = re.compile(r"(species|group|condition|treatment|batch|category|class|type|label|genotype|sample)", re.I)


def split_unit(h):
    m = UNIT_RE.search(h)
    if m:
        return h[: m.start()].strip() or h, m.group(1).strip()
    return h, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--table", default="")
    ap.add_argument("--figure-id", default="")
    ap.add_argument("--agg", default="auto", choices=["auto", "mean", "none"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    inv = read_json(work / "inventory.json", default={})
    tabs = read_json(work / "tables.json", default={"tables": []}).get("tables", [])
    if not tabs:
        raise SystemExit("no tables found — run read_sources.py first")
    # choose table
    chosen = None
    if a.table:
        chosen = next((t for t in tabs if t["id"] == a.table or t["file"] == a.table), None)
    if chosen is None:
        def score(t):
            num = len(t.get("numeric_cols", []))
            return (1 if num >= 1 and t["n_rows"] >= 2 else 0, num, -t["n_rows"])
        chosen = sorted(tabs, key=score, reverse=True)[0]
    t = read_json(work / "tables" / f"{chosen['id']}.json")
    header, rows = t["header"], t["rows"]
    cols = t.get("columns", [])
    num_cols = [c["name"] for c in cols if c["numeric_ratio"] >= 0.6]
    text_cols = [c["name"] for c in cols if c["numeric_ratio"] < 0.6]
    idx = {h: j for j, h in enumerate(header)}
    # x candidate: small-cardinality text column (group/species/condition), else first text column (sample id), else row order
    xcol = None
    best = None
    for h in text_cols:
        j = idx[h]
        uniq = sorted(set(str(r["values"][j]).strip() for r in rows if str(r["values"][j]).strip() != ""))
        if 2 <= len(uniq) <= 30:
            sc = (2 if GROUP_HINT.search(h) else 1, -len(uniq))
            if best is None or sc > best[0]:
                best = (sc, h, uniq)
    if best:
        xcol, xcats = best[1], best[2]
    elif text_cols:
        xcol = text_cols[0]
        xcats = None
    else:
        xcol, xcats = None, None
    series_cols = [c for c in num_cols if c != xcol]
    if not series_cols:
        raise SystemExit(f"table {chosen['id']} has no numeric columns to plot")
    # aggregation: if x is a small-cardinality category, mean by category is the useful draft
    agg = a.agg
    if agg == "auto":
        agg = "mean" if (xcats is not None and len(xcats) <= 12 and len(rows) > len(xcats)) else "none"
    image_hint = None
    for f in (read_json(work / "figures.json", default={}).get("figures", [])):
        image_hint = image_hint or f.get("file")
    panels_series = []
    panel_series = []
    for si, sc in enumerate(series_cols):
        name, unit = split_unit(sc)
        points = []
        if xcol is None:
            # x = row order, single series per numeric col
            for r in rows:
                v = to_number(r["values"][idx[sc]])
                if v is None:
                    continue
                points.append({"x": r["__row__"], "y": v, "source": {"file": chosen["file"], "sheet": chosen["sheet"],
                                                                     "col": sc, "row": r["__row__"], "value": v}})
        elif agg == "mean" and xcats is not None:
            for cat in xcats:
                vals = [(r, to_number(r["values"][idx[sc]])) for r in rows
                        if str(r["values"][idx[xcol]]).strip() == str(cat) and to_number(r["values"][idx[sc]]) is not None]
                if not vals:
                    continue
                mean_v = sum(v for _r, v in vals) / len(vals)
                points.append({"x": cat, "y": round(mean_v, 6),
                               "source": {"file": chosen["file"], "sheet": chosen["sheet"], "col": sc,
                                          "rows": [r["__row__"] for r, _v in vals], "agg": "mean", "value": round(mean_v, 6)},
                               "derived": False})
        else:
            for r in rows:
                v = to_number(r["values"][idx[sc]])
                if v is None:
                    continue
                xv = str(r["values"][idx[xcol]]).strip() if xcol else r["__row__"]
                points.append({"x": xv, "y": v, "source": {"file": chosen["file"], "sheet": chosen["sheet"],
                                                           "col": sc, "row": r["__row__"], "value": v}})
        if points:
            team = panel_series
            team.append({"name": name, "unit": unit, "color": DEFAULT_PALETTE[len(team) % len(DEFAULT_PALETTE)],
                         "points": points})
    if not panel_series:
        raise SystemExit("draft spec has no points")
    x_numeric = xcats is None and xcol is None
    xlabel = xcol or "row"
    numeric_series = xcol is not None and len(panel_series) == 1 and xcats is None
    chart = "line" if (numeric_series and TIME_HINT.search(xcol or "")) else ("grouped_bar" if len(panel_series) > 1 else "bar")
    if numeric_series:
        # keep x numeric if it parses as number
        vals = [p["x"] for p in panel_series[0]["points"]]
        if all(to_number(v) is not None for v in vals):
            for p in panel_series[0]["points"]:
                p["x"] = float(p["x"])
            x_numeric = True
    panels = [{
        "id": "A", "chart": chart, "title": f"{chosen['sheet'] or chosen['file']}",
        "x": {"label": split_unit(xlabel)[0] if xcol else "row", "unit": split_unit(xlabel)[1] if xcol else "", "values": xcats},
        "y": {"label": split_unit(series_cols[0])[0] if len(series_cols) == 1 else "Value",
              "unit": split_unit(series_cols[0])[1] if len(series_cols) == 1 else ""},
        "series": panel_series, "legend": len(panel_series) > 1,
    }]
    fig_id = a.figure_id or (inv.get("hints") or {}).get("figure_id") or (inv.get("hints") or {}).get("figureId") or chosen["file"].split(".")[0]
    fig_id = re.sub(r"[^0-9A-Za-z._-]+", "_", str(fig_id)) or "figure"
    spec = {
        "case_id": inv.get("case_id", "unknown-case"),
        "figure_id": fig_id,
        "title": inv.get("title", "") or chosen["file"],
        "subtitle": "",
        "caption": "",
        "source_note": f"Source: {chosen['file']}" + (f" / {chosen['sheet']}" if chosen["sheet"] else "") + f" (table {chosen['id']}). Generated from source cells; see source_map.json.",
        "width_mm": 170, "height_mm": 110,
        "layout": {"columns": 1},
        "style": {"palette": DEFAULT_PALETTE, "font_size": 11, "dpi": 300, "grid": True, "show_values": False},
        "panels": panels,
    }
    write_json(work / "chartspec.draft.json", spec)
    target = work / "chartspec.json"
    if a.force or not target.exists():
        write_json(target, spec)
        wrote = "chartspec.json"
    else:
        wrote = "chartspec.draft.json (chartspec.json exists — not overwritten)"
    print(f"SUGGEST table={chosen['id']} x={xcol or 'row'} series={len(panel_series)} agg={agg} chart={chart} id={fig_id} -> {wrote}")
    print("  Edit work/chartspec.json: set figure_id/title/panels/colors/annotations; then validate_spec.py -> render_figure.py -> finalize.py")


if __name__ == "__main__":
    main()
