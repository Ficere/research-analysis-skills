#!/usr/bin/env python3
"""Render a validated figure spec into editable SVG + PNG preview + PDF.

Reads <work>/spec.json, writes:
  <output>/<figure>.svg   layered, editable (<text>, data-source/data-value), no raster
  <output>/<figure>.png   raster preview (svg_raster cascade; Pillow builtin fallback)
  <output>/<figure>.pdf   real PDF embedding the rendered page
  <work>/render_report.json, <work>/svg_inventory.json, <output>/provenance.json

Names follow output_contract candidates when they name .svg/.png/.pdf files.
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figlib as F  # noqa: E402
import mllib_fig as L  # noqa: E402
import svg_model as M  # noqa: E402
import svg_raster  # noqa: E402


def pick_contract(info: dict, ext: str, default: str):
    for e in info.get("contract_fields") or []:
        for c in e.get("candidate_files") or []:
            if c.lower().endswith(ext):
                return c, e.get("field")
    return default, ""


def ref_key(ref):
    if not isinstance(ref, dict):
        return ""
    return f"{ref.get('source_id', '')}:{ref.get('block_id', '')}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--max-side", type=int, default=2400)
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    info = L.read_json(work / "case_info.json", {}) or {}
    sources = L.read_json(work / "sources.json", {}) or {}
    tables = L.read_json(work / "data_tables.json", {}) or {}
    spec = L.read_json(work / "spec.json")
    if not isinstance(spec, dict):
        print("ERROR: work/spec.json missing; write the grounded figure spec first")
        return 2
    figure_id = str(spec.get("figure_id") or "figure03")
    svg_name, svg_field = pick_contract(info, ".svg", f"{figure_id}.svg")
    png_name, png_field = pick_contract(info, ".png", f"{figure_id}.png")
    pdf_name, pdf_field = pick_contract(info, ".pdf", f"{figure_id}.pdf")
    canvas_spec = spec.get("canvas") or {}
    W = int(canvas_spec.get("width") or (900 if str(spec.get("orientation", "")).lower() == "portrait" else 1400))
    H = int(canvas_spec.get("height") or (1200 if str(spec.get("orientation", "")).lower() == "portrait" else 900))
    title = str(spec.get("title") or "")
    subtitle = str(spec.get("subtitle") or "")
    cv = F.Canvas(W, H, title, subtitle)
    F.draw_header(cv, title, subtitle)
    F.draw_panels(cv, spec.get("panels") or [])
    # ------------------------------------------------------------ diagram
    entities = spec.get("entities") or []
    edges = spec.get("edges") or []
    diag = {"nodes": [], "edges": [], "rows": spec.get("diagram_rows")}
    for e in entities:
        n = {"id": e["id"], "label": e.get("label", e["id"]), "source_key": ref_key(e.get("source_ref")),
             "note": e.get("note"), "fill": e.get("fill"), "stroke": e.get("stroke")}
        for k in ("x", "y", "w", "h"):
            if k in e:
                n[k] = e[k]
        diag["nodes"].append(n)
    for r in edges:
        diag["edges"].append({"id": r.get("id"), "source": r.get("source"), "target": r.get("target"),
                              "label": r.get("label", ""), "style": r.get("style", "arrow"),
                              "source_key": ref_key(r.get("source_ref"))})
    dbox = spec.get("diagram_box") or (spec.get("diagram") or {}).get("box")
    charts = spec.get("charts") or []
    if entities:
        if not dbox:
            dbox = [40, 96, W - 80, int((H - 150) * (0.46 if charts else 0.9))]
        F.draw_diagram(cv, diag, box=dbox)
    # -------------------------------------------------------------- charts
    chart_info = []
    for ci, c in enumerate(charts):
        box = c.get("panel")
        if not box:
            top = (dbox[1] + dbox[3] + 24) if dbox else 96
            h = max(220, int((H - top - 70) / max(1, len(charts))))
            box = [40, top + ci * h, W - 80, h - 16]
        res = F.draw_chart(cv, c, box=box)
        chart_info.append({"id": c.get("id", f"C{ci + 1}"), "title": c.get("title", ""),
                           "type": c.get("type", "bar"), "box": box,
                           "categories": res.get("categories", []), "values": res.get("values", [])})
    if spec.get("legend_items"):
        lp = spec.get("legend_box") or [40, H - 78, 400, 24]
        F.draw_legend(cv, spec["legend_items"], lp[0], lp[1])
    # ------------------------------------------------------------- sources
    notes = spec.get("sources_note")
    if not notes:
        refs = []
        for e in entities + edges:
            r = e.get("source_ref") or {}
            k = ref_key(r)
            if k and k not in refs:
                refs.append(k)
        files = []
        for c in charts:
            for s in c.get("series") or []:
                for d in s.get("cells") or []:
                    f = (d.get("cell") or {}).get("file")
                    if f and f not in files:
                        files.append(f)
        notes = []
        if refs:
            notes.append("Sources: " + "; ".join(refs))
        if files:
            notes.append("Data: " + "; ".join(files) + " (values mapped cell-by-cell; see provenance.json)")
    if notes:
        F.draw_sources(cv, notes)
    svg_text = cv.to_svg()
    svg_path = out / svg_name
    svg_path.write_text(svg_text, encoding="utf-8")
    # ------------------------------------------------------------- raster/PDF
    raster = svg_raster.rasterize(str(svg_path), str(out / png_name), scale=a.scale, max_side=a.max_side)
    pdf_res = {"ok": False, "error": "not attempted"}
    if raster.get("ok"):
        try:
            pdf_res = F.png_to_pdf(out / png_name, out / pdf_name)
        except Exception as e:  # noqa: BLE001
            pdf_res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    # ---------------------------------------------------------- provenance
    prov = []
    for e in entities:
        prov.append({"kind": "entity", "id": e.get("id"), "label": e.get("label"),
                     "source": e.get("source_ref"), "source_key": ref_key(e.get("source_ref"))})
    for r in edges:
        prov.append({"kind": "edge", "id": r.get("id"), "label": r.get("label", ""),
                     "from": r.get("source"), "to": r.get("target"), "style": r.get("style", "arrow"),
                     "source": r.get("source_ref"), "source_key": ref_key(r.get("source_ref"))})
    for c in charts:
        for s in c.get("series") or []:
            for d in s.get("cells") or []:
                cell = d.get("cell") or {}
                prov.append({"kind": "data_mark", "chart": c.get("id"), "series": s.get("name"),
                             "category": d.get("category"), "value": d.get("value"), "label": d.get("label"),
                             "cell": cell,
                             "source_key": f"{cell.get('file', '')}#row={cell.get('row', '')},column={cell.get('value_column', '')}"})
    L.write_json(out / "provenance.json", {
        "case_id": info.get("case_id"), "figure_id": figure_id,
        "entries": prov,
        "counts": {"entities": len(entities), "edges": len(edges),
                   "data_marks": sum(1 for p in prov if p["kind"] == "data_mark"),
                   "charts": len(charts)},
    })
    # ------------------------------------------------------- svg inventory
    root, _ = M.parse_svg(svg_path)
    texts, ids, tags, layers = [], [], {}, []
    for el in M.walk(root):
        tag = M.local(el.tag)
        tags[tag] = tags.get(tag, 0) + 1
        if el.get("id"):
            ids.append(el.get("id"))
            if tag == "g":
                layers.append(el.get("id"))
        if tag == "text":
            texts.append("".join(el.itertext()))
    inv = {"svg": svg_name, "width": W, "height": H, "tags": tags, "layers": layers,
           "n_ids": len(ids), "duplicate_ids": sorted({i for i in ids if ids.count(i) > 1}),
           "texts": texts, "n_text": len(texts),
           "data_source_attrs": sum(1 for el in M.walk(root) if el.get("data-source")),
           "data_value_attrs": sum(1 for el in M.walk(root) if el.get("data-value"))}
    L.write_json(work / "svg_inventory.json", inv)
    report = {"figure_id": figure_id, "svg": {"file": svg_name, "field": svg_field, "bytes": svg_path.stat().st_size},
              "png": {"file": png_name, "field": png_field, "ok": bool(raster.get("ok")), "raster": raster,
                      "bytes": (out / png_name).stat().st_size if (out / png_name).is_file() else 0},
              "pdf": {"file": pdf_name, "field": pdf_field, "ok": bool(pdf_res.get("ok")), "result": pdf_res,
                      "bytes": (out / pdf_name).stat().st_size if (out / pdf_name).is_file() else 0},
              "inventory": {k: inv[k] for k in ("width", "height", "n_text", "n_ids", "duplicate_ids", "tags",
                                                "data_source_attrs", "data_value_attrs")},
              "provenance_counts": {"entities": len(entities), "edges": len(edges),
                                    "data_marks": sum(1 for p in prov if p["kind"] == "data_mark")}}
    L.write_json(work / "render_report.json", report)
    print("SVG:", svg_name, report["svg"]["bytes"], "bytes | texts:", inv["n_text"], "| layers:", len(layers))
    print("PNG:", png_name, "ok=", raster.get("ok"), "backend=", raster.get("backend"), raster.get("size", ""), "err=", raster.get("error", ""))
    print("PDF:", pdf_name, "ok=", pdf_res.get("ok"), pdf_res.get("size", ""), pdf_res.get("error", ""))
    print("RESULT:", "PASS" if raster.get("ok") and pdf_res.get("ok") else "PARTIAL")
    return 0 if (raster.get("ok") and pdf_res.get("ok")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
