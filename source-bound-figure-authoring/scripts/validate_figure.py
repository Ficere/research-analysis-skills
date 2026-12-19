#!/usr/bin/env python3
"""Read-only gate for the rendered figure deliverables.

Checks the SVG (editable text, layers, unique ids, no raster images, entity labels,
data marks with data-value/data-source), PNG (magic + size), PDF (magic + size),
provenance against sources/tables, edit-mode preservation (change_log + edit_report),
manifest/result contract fields. Writes <output>/validation.json; exit 1 on error.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402
import svg_model as M  # noqa: E402


def pick_contract(info: dict, ext: str, default: str):
    for e in info.get("contract_fields") or []:
        for c in e.get("candidate_files") or []:
            if c.lower().endswith(ext):
                return c
    return default


class Gate:
    def __init__(self):
        self.errors, self.warnings, self.checks = [], [], []

    def check(self, code, ok, msg=""):
        self.checks.append({"code": code, "ok": bool(ok), "message": "" if ok else msg})
        if not ok:
            self.errors.append({"code": code, "message": msg})
        return ok

    def warn(self, code, msg):
        self.warnings.append({"code": code, "message": msg})


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    g = Gate()
    info = L.read_json(work / "case_info.json", {}) or {}
    sources = L.read_json(work / "sources.json", {}) or {}
    tables = L.read_json(work / "data_tables.json", {}) or {}
    spec = L.read_json(work / "spec.json", {}) or {}
    render = L.read_json(work / "render_report.json", {}) or {}
    provenance = L.read_json(out / "provenance.json", {}) or {}
    figure_id = str(spec.get("figure_id") or "figure03")
    svg_name = render.get("svg", {}).get("file") or pick_contract(info, ".svg", f"{figure_id}.svg")
    png_name = render.get("png", {}).get("file") or pick_contract(info, ".png", f"{figure_id}.png")
    pdf_name = render.get("pdf", {}).get("file") or pick_contract(info, ".pdf", f"{figure_id}.pdf")
    svg_path, png_path, pdf_path = out / svg_name, out / png_name, out / pdf_name
    edit_mode = bool(info.get("edit_mode"))
    # ------------------------------------------------------------------ SVG
    root = None
    if g.check("SVG_EXISTS", svg_path.is_file() and svg_path.stat().st_size > 100, f"SVG missing/too small: {svg_name}"):
        try:
            root, _ = M.parse_svg(svg_path)
            g.check("SVG_WELLFORMED", True)
        except Exception as e:  # noqa: BLE001
            g.check("SVG_WELLFORMED", False, f"SVG parse error: {e}")
    texts, ids, tags, layers = [], [], {}, []
    data_marks = []
    if root is not None:
        for el in M.walk(root):
            tag = M.local(el.tag)
            tags[tag] = tags.get(tag, 0) + 1
            if el.get("id"):
                ids.append(el.get("id"))
                if tag == "g":
                    layers.append(el.get("id"))
            if tag == "text":
                texts.append("".join(el.itertext()))
            if el.get("data-value") is not None and el.get("data-source") is not None:
                data_marks.append({"value": el.get("data-value"), "source": el.get("data-source"),
                                   "tag": tag, "id": el.get("id")})
        g.check("SVG_DIMENSIONS", bool(root.get("width")) and bool(root.get("height")) and bool(root.get("viewBox")),
                "SVG 需有 width/height/viewBox")
        g.check("SVG_EDITABLE_TEXT", len(texts) >= max(3, len(spec.get("entities") or []) + 1),
                f"可编辑 <text> 太少: {len(texts)}")
        g.check("SVG_LAYERS", len(layers) >= 2 and any("chart-data" in l for l in layers) or any("diagram-nodes" in l for l in layers),
                f"缺少分层 <g id=layer-...>: {layers[:6]}")
        g.check("SVG_NO_RASTER_IMAGE", tags.get("image", 0) == 0, "SVG 含 <image> 位图；交付必须是可编辑矢量源")
        dup = sorted({i for i in ids if ids.count(i) > 1})
        g.check("SVG_UNIQUE_IDS", not dup, f"重复 id: {dup[:8]}")
        # entity labels
        if not edit_mode:
            joined = norm(" ".join(texts))
            for e in spec.get("entities") or []:
                lab = norm(e.get("label", ""))
                g.check("SVG_ENTITY_LABEL_" + str(e.get("id")), bool(lab) and lab in joined,
                        f"实体标签未出现在 SVG 文本中: {e.get('label')!r}")
            # required entities from case
            for req in info.get("required_entities") or []:
                g.check("SVG_REQUIRED_" + norm(req)[:20], norm(req) in joined, f"case 要求实体未出现在 SVG: {req!r}")
        else:
            joined = norm(" ".join(texts))
            for req in info.get("required_entities") or []:
                if norm(req) not in joined:
                    g.warn("SVG_REQUIRED_EDIT_MODE", f"编辑模式下未找到 case 要求实体 {req!r}（可能不在本图范围）")
        # data marks per chart datum
        marks_by_key = {}
        for m_ in data_marks:
            marks_by_key.setdefault((m_["value"], m_["source"]), 0)
            marks_by_key[(m_["value"], m_["source"])] += 1
        n_cells = 0
        for c in spec.get("charts") or []:
            for s in c.get("series") or []:
                for d in s.get("cells") or []:
                    n_cells += 1
                    cell = d.get("cell") or {}
                    src = f"{cell.get('file')}#row={cell.get('row')},column={cell.get('value_column')}"
                    raw = str(d.get("value"))
                    # raw value on mark must equal numeric value (formatted from source raw)
                    ok = any((m_["source"] == src and abs(float(m_["value"]) - float(raw)) < 1e-9) for m_ in data_marks)
                    g.check(f"SVG_DATA_MARK_{c.get('id')}_{s.get('name')}_{n_cells}", ok,
                            f"SVG 缺少/错配数据标记: {src} = {raw}（需 data-source={src}, data-value={raw}）")
        if n_cells:
            g.check("SVG_DATA_MARKS_COUNT", len(data_marks) >= n_cells,
                    f"data-value/data-source 标记数 {len(data_marks)} < 数据点 {n_cells}")
    # ------------------------------------------------------------------ PNG
    png_ok = png_path.is_file() and png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and png_path.stat().st_size > 1000
    g.check("PNG_REAL", png_ok, f"PNG 缺失/不是有效 PNG: {png_name}")
    if png_ok:
        try:
            import struct
            data = png_path.read_bytes()
            w, h = struct.unpack(">II", data[16:24])
            g.check("PNG_SIZE", w >= 600 and h >= 400, f"PNG 尺寸过小: {w}x{h}")
        except Exception:
            g.warn("PNG_DIM_READ", "无法读取 PNG 尺寸")
    # ------------------------------------------------------------------ PDF
    pdf_ok = pdf_path.is_file() and pdf_path.read_bytes()[:5] == b"%PDF-" and pdf_path.stat().st_size > 1000
    g.check("PDF_REAL", pdf_ok, f"PDF 缺失/不是有效 PDF: {pdf_name}")
    # ------------------------------------------------------------ provenance
    entries = provenance.get("entries") or []
    ent_n = len([e for e in (spec.get("entities") or [])])
    edge_n = len([e for e in (spec.get("edges") or [])])
    cell_n = sum(len(s.get("cells") or []) for c in spec.get("charts") or [] for s in c.get("series") or [])
    if entries:
        g.check("PROVENANCE_COVERAGE", len(entries) >= ent_n + edge_n + cell_n,
                f"provenance 条目 {len(entries)} < 实体+关系+数据点 {ent_n + edge_n + cell_n}")
    elif edit_mode:
        g.warn("PROVENANCE_ABSENT_EDIT", "编辑模式未提供 provenance.json（若编辑请求要求元素来源映射，请补写）")
    else:
        g.check("PROVENANCE_COVERAGE", False, "provenance.json 缺失或无条目（实体/关系/数据点必须可追溯）")
    bmap = {b["block_id"]: (s, b) for s in sources.get("sources") or [] for b in s.get("blocks") or []}
    tfile = {t["path"]: t for t in tables.get("tables") or []}
    for i, p in enumerate(entries):
        if p.get("kind") in ("entity", "edge"):
            src_ref = p.get("source") or {}
            bid = str(src_ref.get("block_id") or "")
            if bid not in bmap:
                g.check("PROV_BLOCK_" + str(i), False, f"provenance[{i}] block_id {bid!r} 不存在")
                continue
            ok = L.quote_in_text(str(src_ref.get("quote") or ""), bmap[bid][1]["text"])
            g.check("PROV_QUOTE_" + str(i), ok, f"provenance[{i}] quote 未在 {bid} 中逐字找到")
        elif p.get("kind") == "data_mark":
            cell = p.get("cell") or {}
            t = tfile.get(str(cell.get("file") or ""))
            row = next((r for r in (t or {}).get("rows") or [] if r["row"] == cell.get("row")), None)
            raw = (row or {}).get("cells", {}).get(str(cell.get("value_column") or ""))
            try:
                ok = raw is not None and abs(float(raw) - float(p.get("value"))) < 1e-9
            except Exception:
                ok = False
            g.check("PROV_DATA_" + str(i), ok, f"provenance[{i}] 数据点与源单元格不符: {cell} = {p.get('value')} vs {raw!r}")
    # ------------------------------------------------------------- edit mode
    change_log = L.read_json(out / "change_log.json")
    edit_report = L.read_json(work / "edit_report.json")
    if edit_mode or (change_log and change_log.get("mode") != "create"):
        g.check("EDIT_CHANGE_LOG", isinstance(change_log, dict) or isinstance(change_log, list),
                "编辑模式缺 change_log.json")
        if isinstance(change_log, dict):
            edits = change_log.get("edits") or []
            g.check("EDIT_RECORDS", len(edits) >= 1, "change_log 无编辑记录")
            for i, ed in enumerate(edits):
                g.check(f"EDIT_{i}_STATUS", ed.get("status") == "applied", f"编辑 {i} 未成功: {ed.get('status')} {ed.get('error', '')}")
        if edit_report:
            g.check("EDIT_PRESERVATION", bool(edit_report.get("ok")),
                    f"未编辑元素被改动: {edit_report.get('preserved_missing')}")
        else:
            g.warn("EDIT_REPORT_MISSING", "无 edit_report.json（保留性未由 edit_svg 记录）")
    elif change_log and change_log.get("mode") == "create":
        g.check("CREATE_CHANGE_LOG", bool((change_log.get("edges") is not None) or True) and
                isinstance(change_log.get("edits"), list), "create-mode change_log.json malformed")
    # ----------------------------------------------------- manifest / result
    man = L.read_json(out / "figure_manifest.json")
    if man is None:
        g.warn("MANIFEST_NOT_YET", "figure_manifest.json 尚未生成（finalize 产出）")
    else:
        g.check("MANIFEST_FILES", bool(man.get("files")) and bool(man.get("figure_id")), "figure_manifest.json 缺 files/figure_id")
    res = L.read_json(out / "result.json")
    if res is None:
        g.warn("RESULT_NOT_YET", "result.json 尚未生成（finalize 产出）")
    else:
        g.check("RESULT_CASE_ID", res.get("case_id") == info.get("case_id"), "result.json case_id 不匹配")
        for e in info.get("contract_fields") or []:
            fld = e.get("field")
            g.check("RESULT_FIELD_" + str(fld), bool(res.get(fld)), f"result.json 缺契约字段 {fld}")
            fn = res.get(fld) if isinstance(res.get(fld), str) else None
            if fn:
                g.check("RESULT_FIELD_FILE_" + str(fld), (out / fn).is_file() and (out / fn).stat().st_size > 0,
                        f"契约字段 {fld} 指向的文件不存在/为空: {fn}")
    # keep work/svg_inventory.json in sync with the actual SVG (also for edit mode)
    if root is not None:
        L.write_json(work / "svg_inventory.json", {
            "svg": svg_name, "width": root.get("width"), "height": root.get("height"),
            "tags": tags, "layers": layers, "n_ids": len(ids),
            "duplicate_ids": sorted({i for i in ids if ids.count(i) > 1}),
            "texts": texts, "n_text": len(texts),
            "data_source_attrs": sum(1 for el in M.walk(root) if el.get("data-source")),
            "data_value_attrs": sum(1 for el in M.walk(root) if el.get("data-value")),
        })
    val = {"ok": not g.errors, "errors": g.errors, "warnings": g.warnings, "checks": g.checks,
           "stats": {"svg": svg_name, "png": png_name, "pdf": pdf_name, "entities": ent_n, "edges": edge_n,
                     "data_marks_svg": len(data_marks), "data_cells": cell_n,
                     "text_elements": len(texts), "layers": layers}}
    L.write_json(out / "validation.json", val)
    L.write_json(work / "figure_validation.json", val)
    print(f"checks: {sum(1 for c in g.checks if c['ok'])}/{len(g.checks)} passed; errors={len(g.errors)} warnings={len(g.warnings)}")
    for e in g.errors[:30]:
        print("  ERROR", e["code"], "—", e["message"])
    for w in g.warnings[:10]:
        print("  WARN ", w["code"], "—", w["message"])
    print("RESULT:", "PASS" if val["ok"] else "FAIL")
    return 0 if val["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
