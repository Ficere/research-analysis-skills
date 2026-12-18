#!/usr/bin/env python3
"""Apply a source-preserving edit plan to an existing SVG and export PNG/PDF.

Plan: work/edit_plan.json
{
  "source_svg": "inputs/figure03.svg",      # relative to /input (or abs)
  "output_id": "figure03",
  "operations": [
    {"op": "replace_text", "old": "old label", "new": "new label", "select": {"data-role": "tick-label"}},
    {"op": "set_text", "select": {"id": "title"}, "text": "New title"},
    {"op": "set_attr", "select": {"data-role": "data-bar", "data-series": "Control"}, "attrs": {"fill": "#0072B2"}},
    {"op": "add_text", "x": 40, "y": 30, "text": "Note", "size": 9},
    {"op": "remove", "select": {"id": "obsolete"}}
  ]
}

Every element NOT selected by an operation must stay identical (audit report lists changed
indices). Data-value edits go through the source-bound chartspec + render_figure.py, not here.

Usage: python3 edit_svg.py --plan work/edit_plan.json --input /input --work /app/work --out /app/output
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, write_json  # noqa: E402
from figlib import find_font  # noqa: E402
from svgio import apply_edit_plan, inventory, svg_to_canvas  # noqa: E402


def resolve_source(src, inp, work):
    p = Path(src)
    if p.is_absolute() and p.exists():
        return p
    for base in (inp, work, inp.parent):
        q = Path(base) / src
        if q.exists():
            return q
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="/app/work/edit_plan.json")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    work, out, inp = Path(a.work), Path(a.out), Path(a.input)
    out.mkdir(parents=True, exist_ok=True)
    plan = read_json(a.plan, default=None)
    if plan is None:
        raise SystemExit(f"edit plan missing: {a.plan}")
    src = resolve_source(plan.get("source_svg") or plan.get("source") or "", inp, work)
    if not src.exists():
        raise SystemExit(f"source SVG not found: {src}")
    out_id = plan.get("output_id") or src.stem
    out_id = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(out_id))
    out_svg = out / f"{out_id}.svg"
    report = apply_edit_plan(src, plan, out_svg)
    inv_before = inventory(src)
    inv_after = inventory(out_svg)
    report["before"] = {k: inv_before.get(k) for k in ("element_count", "texts", "has_image", "width", "height", "viewBox")}
    report["after"] = {k: inv_after.get(k) for k in ("element_count", "texts", "has_image", "width", "height", "viewBox")}
    errors = []
    if inv_after.get("has_image"):
        errors.append("edited SVG contains <image> — not editable vector")
    if not inv_after.get("texts"):
        errors.append("edited SVG has no <text> elements")
    for op in report["operations"]:
        if op.get("kind") != "add_text" and op.get("matched", 0) == 0:
            errors.append(f"operation {op.get('kind')} matched 0 elements (select too strict?): {op.get('attrs') or op.get('old') or ''}")
    if inv_after.get("element_count", 0) < inv_before.get("element_count", 0) - plan.get("max_removed", 3):
        errors.append("edited SVG lost many elements — check remove operations")
    # round-trip raster/PDF
    cv, skipped = svg_to_canvas(out_svg)
    dpi = int(plan.get("dpi") or 300)
    png_path, pdf_path = out / f"{out_id}.png", out / f"{out_id}.pdf"
    png_ok = png_mode = None
    if not a.no_png:
        ok, msg = cv.to_png(str(png_path), dpi=dpi, font_path=find_font())
        png_ok, png_mode = ok, msg
        report["png"] = png_path.name if ok else None
        report["png_note"] = msg
        if ok:
            report["png_bytes"] = png_path.stat().st_size
            report["png_sha256"] = hashlib.sha256(png_path.read_bytes()).hexdigest()
            try:
                from PIL import Image
                with Image.open(png_path) as im:
                    report["png_size"] = list(im.size)
                    small = im.convert("L").resize((64, 48))
                    px = list(small.getdata())
                    report["png_nonwhite_ratio"] = round(sum(1 for v in px if v < 250) / max(1, len(px)), 4)
            except Exception as e:
                report["png_note"] = f"inspection failed: {e}"
    else:
        report["png"] = None
    if not a.no_pdf:
        ok, mode, msg = cv.to_pdf(str(pdf_path), meta_title=out_id, dpi=dpi, font_path=find_font())
        report["pdf"] = pdf_path.name if ok else None
        report["pdf_text_mode"] = mode if ok else None
        report["pdf_note"] = msg
        if ok:
            report["pdf_bytes"] = pdf_path.stat().st_size
            report["pdf_sha256"] = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
            with open(pdf_path, "rb") as fh:
                report["pdf_header_ok"] = fh.read(5) == b"%PDF-"
    else:
        report["pdf"] = None
    report["roundtrip_skipped"] = skipped
    report["errors"] = errors
    report["ok"] = not errors
    report["source_sha256"] = hashlib.sha256(src.read_bytes()).hexdigest()
    report["output_sha256"] = hashlib.sha256(out_svg.read_bytes()).hexdigest()
    write_json(work / "edit_report.json", report)
    print(f"EDIT {'PASS' if report['ok'] else 'FAIL'}: id={out_id} ops={len(report.get('operations', []))} changed={report.get('changed_elements')} png={report.get('png')} pdf={report.get('pdf')} ({report.get('pdf_text_mode')})")
    for e in errors:
        print(" -", e)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
