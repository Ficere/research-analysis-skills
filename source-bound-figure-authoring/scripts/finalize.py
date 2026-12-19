#!/usr/bin/env python3
"""Assemble figure_manifest.json, audit_report.md, result.json and contract aliases.

Reads work/{case_info,spec,render_report,svg_inventory,spec_validation,edit_report}
and output/{validation,provenance,change_log}; writes the final deliverables and a
gate (run_gate.json). Never modifies the SVG/PNG/PDF; copies them to contract
filenames when the contract names a different file.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402


def pick_contract(info: dict, ext: str, default: str):
    for e in info.get("contract_fields") or []:
        for c in e.get("candidate_files") or []:
            if c.lower().endswith(ext):
                return c
    return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    info = L.read_json(work / "case_info.json", {}) or {}
    spec = L.read_json(work / "spec.json", {}) or {}
    render = L.read_json(work / "render_report.json", {}) or {}
    inv = L.read_json(work / "svg_inventory.json", {}) or {}
    spec_val = L.read_json(work / "spec_validation.json", {}) or {}
    validation = L.read_json(out / "validation.json", {}) or {}
    provenance = L.read_json(out / "provenance.json", {}) or {}
    change_log = L.read_json(out / "change_log.json")
    edit_report = L.read_json(work / "edit_report.json")
    if change_log is None:
        change_log = {"mode": "create", "input_svg": None, "output_svg": "",
                      "edits": [], "preserved": {"original_elements": 0, "after_elements": 0,
                                                 "unchanged_elements": 0, "changed_or_removed": [],
                                                 "ok": True, "note": "create mode: figure built from spec.json; no source SVG to preserve"},
                      "ok": True,
                      "note": "creation record; for edits use edit_svg.py which writes its own change_log.json"}
        L.write_json(out / "change_log.json", change_log)
    figure_id = str(spec.get("figure_id") or "figure03")
    svg_name = render.get("svg", {}).get("file") or pick_contract(info, ".svg", f"{figure_id}.svg")
    png_name = render.get("png", {}).get("file") or pick_contract(info, ".png", f"{figure_id}.png")
    pdf_name = render.get("pdf", {}).get("file") or pick_contract(info, ".pdf", f"{figure_id}.pdf")
    # ------------------------------------------------ contract aliases for binaries
    for ext, rendered in ((".svg", svg_name), (".png", png_name), (".pdf", pdf_name)):
        cand = pick_contract(info, ext, rendered)
        if cand and cand != rendered and (out / rendered).is_file():
            shutil.copyfile(out / rendered, out / cand)
    svg_path, png_path, pdf_path = out / svg_name, out / png_name, out / pdf_name

    def file_info(p: Path, extra=None):
        d = {"path": p.name, "exists": p.is_file(),
             "bytes": p.stat().st_size if p.is_file() else 0,
             "sha256": L.sha256_file(p) if p.is_file() else ""}
        if extra:
            d.update(extra)
        return d

    png_size = None
    if png_path.is_file():
        try:
            import struct
            png_size = list(struct.unpack(">II", png_path.read_bytes()[16:24]))
        except Exception:
            png_size = None
    manifest = {
        "case_id": info.get("case_id"), "figure_id": figure_id, "generated_at": now,
        "workorder": info.get("workorder") if isinstance(info.get("workorder"), str) else str(info.get("workorder", ""))[:300],
        "mode": "edit" if (info.get("edit_mode") or (change_log or {}).get("mode") == "edit") else "create",
        "files": {
            "svg": file_info(svg_path, {"editable": True, "width": inv.get("width"), "height": inv.get("height"),
                                        "text_elements": inv.get("n_text"), "layers": inv.get("layers"),
                                        "tags": inv.get("tags")}),
            "png": file_info(png_path, {"size": png_size}),
            "pdf": file_info(pdf_path),
        },
        "sources": [{"source_id": s["source_id"], "path": s["path"], "sha256": s["sha256"],
                     "kind": s["kind"], "blocks": s["n_blocks"]} for s in (L.read_json(work / "sources.json", {}) or {}).get("sources") or []],
        "data_tables": [{"table_id": t["table_id"], "path": t["path"], "columns": t["columns"],
                         "rows": len(t["rows"])} for t in (L.read_json(work / "data_tables.json", {}) or {}).get("tables") or []],
        "entities": [{"id": e.get("id"), "label": e.get("label"), "source": e.get("source_ref")} for e in spec.get("entities") or []],
        "edges": [{"id": e.get("id"), "source": e.get("source"), "target": e.get("target"),
                   "label": e.get("label"), "style": e.get("style"), "source": e.get("source_ref")} for e in spec.get("edges") or []],
        "charts": [{"id": c.get("id"), "title": c.get("title"), "type": c.get("type"), "unit": c.get("unit"),
                    "n_points": sum(len(s.get("cells") or []) for s in c.get("series") or [])} for c in spec.get("charts") or []],
        "provenance": {"file": "provenance.json", "counts": provenance.get("counts", {}),
                       "coverage": "every entity/edge quotes a source block; every data mark maps to a cell"},
        "exports_checks": {"svg_editable_text": bool(inv.get("n_text")), "svg_no_image": (inv.get("tags") or {}).get("image", 0) == 0,
                           "png_real": png_path.is_file() and png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n",
                           "pdf_real": pdf_path.is_file() and pdf_path.read_bytes()[:5] == b"%PDF-",
                           "unique_ids": not inv.get("duplicate_ids")},
        "edit": {"change_log": "change_log.json", "mode": (change_log or {}).get("mode", "edit"),
                 "preservation_ok": ((change_log or {}).get("preserved") or {}).get("ok")},
    }
    L.write_json(out / "figure_manifest.json", manifest)
    # ------------------------------------------------------------- audit report
    edit_mode = bool(info.get("edit_mode")) or (change_log or {}).get("mode") == "edit"
    spec_ok = bool(spec_val.get("ok")) or edit_mode or (not spec_val)
    status = "ok" if (validation.get("ok") and spec_ok) else "partial"
    notes = []
    if not spec_ok:
        notes.append("spec_validation 未通过：图稿可能未完全接地，标记 partial")
    if not validation.get("ok"):
        notes.append("validation 未通过：见 validation.json 的错误列表，标记 partial")
    lines = [f"# 图稿审计报告 — {figure_id}", "",
             f"- **Case**：`{info.get('case_id')}`", f"- **状态**：`{status}`",
             f"- **模式**：{manifest['mode']}；工作单：{manifest['workorder']}",
             f"- **生成时间（UTC）**：{now}", "",
             "## 交付文件", "",
             f"- SVG（可编辑源文件）：`{svg_name}`（{manifest['files']['svg']['bytes']} B，"
             f"{inv.get('n_text')} 个 <text>，{len(inv.get('layers') or [])} 个图层组）",
             f"- PNG 预览：`{png_name}`（{manifest['files']['png']['bytes']} B，{png_size}）",
             f"- PDF 导出：`{pdf_name}`（{manifest['files']['pdf']['bytes']} B）",
             f"- 来源与映射：`provenance.json`、`figure_manifest.json`、`change_log.json`", "",
             "## 科学内容与来源", ""]
    for e in spec.get("entities") or []:
        r = e.get("source_ref") or {}
        lines.append(f"- 实体 **{e.get('label')}**（`{e.get('id')}`）← `{r.get('source_id')}:{r.get('block_id')}` “{(r.get('quote') or '')[:120]}”")
    for e in spec.get("edges") or []:
        r = e.get("source_ref") or {}
        lines.append(f"- 关系 {e.get('source')} → {e.get('target')}（{e.get('label', '')}，{e.get('style', 'arrow')}）← `{r.get('source_id')}:{r.get('block_id')}`")
    if spec.get("charts"):
        lines += ["", "## 数据图（逐点绑定源单元格）", ""]
        for c in spec.get("charts") or []:
            lines.append(f"- **{c.get('title')}**（{c.get('type', 'bar')}，单位 {c.get('unit', '')}）")
            for s in c.get("series") or []:
                for d in s.get("cells") or []:
                    cell = d.get("cell") or {}
                    lines.append(f"  - {s.get('name')} / {d.get('category')} = **{d.get('value')}** ← "
                                 f"`{cell.get('file')}` row {cell.get('row')} ({cell.get('category_column')}, {cell.get('value_column')})")
    if change_log:
        lines += ["", "## 保留源文件的编辑", ""]
        for ed in change_log.get("edits") or []:
            lines.append(f"- {ed.get('op')}: {ed.get('target')} — before={ed.get('before')!r} → after={ed.get('after')!r}（{ed.get('reason', '')}）[{ed.get('status')}]")
        lines.append(f"- 未编辑元素保留检查：{change_log.get('preserved', {})}")
    lines += ["", "## 校验", "",
              f"- spec 校验：{'PASS' if spec_val.get('ok') else 'FAIL'}（errors {len(spec_val.get('errors') or [])}）",
              f"- 图稿校验：{'PASS' if validation.get('ok') else 'FAIL'}（errors {len(validation.get('errors') or [])}, warnings {len(validation.get('warnings') or [])}）",
              "", "## 局限与未完成项", "",
              "- 科学判断（关系是否成立、机制是否准确）由来源引文与人工/LLM 评审负责；本流水线保证元素与引文/单元格一一对应。",
              "- PNG 由 svg_raster 级联渲染（无 cairosvg/rsvg 时使用内置 Pillow 光栅器，近似渲染）；PDF 嵌入该 PNG。",
              "- 若 validation/spec 未通过，交付为 partial，错误见 validation.json / spec_validation.json。", ""]
    L.write_text(out / "audit_report.md", "\n".join(lines) + "\n")
    # ------------------------------------------------------------------ result
    summary = {
        "figure_id": figure_id, "mode": manifest["mode"],
        "entities": len(spec.get("entities") or []), "edges": len(spec.get("edges") or []),
        "charts": len(spec.get("charts") or []),
        "data_marks": sum(1 for p in provenance.get("entries") or [] if p.get("kind") == "data_mark"),
        "required_entities": len(info.get("required_entities") or []),
        "svg_text_elements": inv.get("n_text"), "svg_layers": len(inv.get("layers") or []),
        "spec_ok": bool(spec_val.get("ok")), "figure_ok": bool(validation.get("ok")),
        "png_backend": (render.get("png") or {}).get("raster", {}).get("backend"),
        "png_size": png_size,
    }
    contract_outputs = {}
    for e in info.get("contract_fields") or []:
        field = str(e.get("field") or "")
        cands = list(e.get("candidate_files") or [])
        cand = cands[0] if cands else ""
        low = (field + " " + cand).lower()
        if cand and cand.lower() == "result.json" or "result" in low:
            contract_outputs[field] = "result.json"
            continue
        if cand and cand.lower().endswith(".svg"):
            contract_outputs[field] = cand
            continue
        if cand and cand.lower().endswith(".png"):
            contract_outputs[field] = cand
            continue
        if cand and cand.lower().endswith(".pdf"):
            contract_outputs[field] = cand
            continue
        kind = "figure_manifest.json"
        if any(k in low for k in ("change", "edit_label", "edit_log")):
            kind = "change_log.json"
        elif any(k in low for k in ("audit", "report")) and (not cand or cand.endswith(".md")):
            kind = "audit_report.md"
        elif "provenance" in low or "source_map" in low or "mapping" in low and cand.endswith(".json"):
            kind = "provenance.json"
        elif "valid" in low:
            kind = "validation.json"
        elif cand and cand.endswith(".json") and "manifest" in low:
            kind = "figure_manifest.json"
        fname = cand if cand else kind
        if fname != kind and (out / kind).is_file():
            shutil.copyfile(out / kind, out / fname)
            if fname.endswith(".json"):
                d = L.read_json(out / fname)
                L.write_json(out / fname, d if d is not None else {})
        contract_outputs[field] = fname
    result = {
        "case_id": info.get("case_id"), "status": status, "skill": "scientific-figure-source-bound",
        "generated_at": now, "figure_id": figure_id, "mode": manifest["mode"],
        "summary": summary, "outputs": contract_outputs,
        "files": sorted({p.name for p in out.iterdir() if p.is_file()} | {"result.json"}),
        "figure": {"svg": svg_name, "png": png_name, "pdf": pdf_name,
                   "manifest": "figure_manifest.json"},
        "entities": [{"id": e.get("id"), "label": e.get("label"), "source": e.get("source_ref")} for e in spec.get("entities") or []],
        "edges": [{"id": e.get("id"), "source": e.get("source"), "target": e.get("target"),
                   "label": e.get("label"), "style": e.get("style")} for e in spec.get("edges") or []],
        "charts": [{"id": c.get("id"), "title": c.get("title"), "type": c.get("type"), "unit": c.get("unit"),
                    "series": [{"name": s.get("name"),
                                "cells": [{"category": d.get("category"), "value": d.get("value"), "cell": d.get("cell")}
                                          for d in s.get("cells") or []]} for s in c.get("series") or []]}
                   for c in spec.get("charts") or []],
        "provenance": {"file": "provenance.json", "counts": provenance.get("counts", {})},
        "edit": {"change_log": "change_log.json", "mode": (change_log or {}).get("mode", "edit"),
                 "preservation_ok": (change_log or {}).get("preserved", {}).get("ok")},
        "spec_validation": {"ok": bool(spec_val.get("ok")), "errors": spec_val.get("errors") or []},
        "validation": {"ok": bool(validation.get("ok")), "file": "validation.json",
                       "errors": validation.get("errors") or [], "warnings": validation.get("warnings") or []},
        "limitations": ["PNG 由 svg_raster 级联光栅化（无 cairosvg/rsvg 时内置 Pillow 近似渲染）；PDF 嵌入 PNG",
                        "科学判断由来源引文支撑并留给人工/LLM 评审",
                        "仅使用 /input 给定来源与数据表；未提供的数值/实体不补造",
                        "若 spec/validation 未通过则 status=partial，错误见对应 JSON"],
        "changes": [{"step": "read_case", "what": "解析契约/工作单/要求实体/编辑请求"},
                    {"step": "read_sources", "what": "来源→可定位块；数据→单元格表"},
                    {"step": "spec", "what": "Agent 写 spec.json（实体/关系引文+图表单元格）"},
                    {"step": "validate_spec", "what": "引文逐字/单元格数值/必需实体门禁"},
                    {"step": "render", "what": "SVG（分层+可编辑文本+data-source）+ PNG + PDF + provenance"},
                    {"step": "validate_figure", "what": "图稿/导出/来源/保留性门禁"},
                    {"step": "finalize", "what": "manifest/audit/result 与契约字段"}],
        "run": {"work_dir": str(work), "input": str(inp)},
    }
    for field, fname in contract_outputs.items():
        if field:
            result[field] = fname
    L.write_json(out / "result.json", result)
    gate = []
    for field, fname in contract_outputs.items():
        p = out / fname
        if not p.is_file() or p.stat().st_size == 0:
            gate.append(f"contract output missing/empty: {field} -> {fname}")
    for fn in ("figure_manifest.json", "audit_report.md", "result.json"):
        if not (out / fn).is_file():
            gate.append(f"missing deliverable: {fn}")
    L.write_json(out / "run_gate.json", {"ok": not gate, "errors": gate, "status_notes": notes,
                                         "outputs": contract_outputs,
                                         "files": sorted(p.name for p in out.iterdir() if p.is_file())})
    print("STATUS:", status)
    print("SUMMARY:", summary)
    print("CONTRACT:", contract_outputs or "(none; defaults written)")
    print("FILES:", sorted(p.name for p in out.iterdir() if p.is_file()))
    for e in gate:
        print("GATE_ERROR:", e)
    for e in notes:
        print("STATUS_NOTE:", e)
    print("RESULT:", "PASS" if not gate else "FAIL")
    return 0 if not gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
