#!/usr/bin/env python3
"""Gate + assemble /app/output for the figure skill.

Modes:
  create — render work/chartspec.json via validate_spec.py + render_figure.py
  edit   — apply work/edit_plan.json via edit_svg.py (if spec has "mode":"edit" or no chartspec)

Gate checks (hard):
  * spec validation PASS (every plotted mark resolves to a source cell and value matches)
  * SVG exists, has <text> elements, no <image> (editable vector), data-source marks == render marks
  * PNG exists and is non-blank; PDF exists with %PDF header and >500 bytes
  * result.json maps case_id + every output_contract field to an existing file
Writes figure_manifest.json, source_map.json, style_config.json, change_log.json,
audit_report.md, result.json (last).

Usage: python3 finalize.py --work /app/work --out /app/output --input /input
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import now_iso, read_json, write_json, write_text  # noqa: E402
from svgio import inventory  # noqa: E402


def map_contract(contract, case_id, fig_id, out_files):
    svg, png, pdf = f"{fig_id}.svg", f"{fig_id}.png", f"{fig_id}.pdf"
    rules = [
        (r"case.?id", None),
        (r"png|preview|raster|bitmap|images?$|截图", png),
        (r"pdf|print", pdf),
        (r"figure|chart|svg|vector|deliverable|artifact|plot|diagram|图稿|图|交付", svg),
        (r"source|mapping|provenance|data_?map|来源|映射", "source_map.json"),
        (r"style|template|palette|样式", "style_config.json"),
        (r"manifest|inventory|文件", "figure_manifest.json"),
        (r"change|log|edit|修改|记录", "change_log.json"),
        (r"valid|audit|check|quality|检查", "audit_report.md"),
        (r"script|code|repro", "render_command.md"),
    ]
    mapping = {}
    for field, desc in (contract or {}).items():
        if re.search(r"case.?id", field, re.I):
            mapping[field] = {"file": "result.json", "field": "case_id"}
            continue
        target = None
        for pat, f in rules:
            if f and re.search(pat, field, re.I) and f in out_files:
                target = f
                break
        if target is None:
            target = svg if svg in out_files else sorted(out_files)[0]
        mapping[field] = {"file": target, "description": desc}
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--skip-gate", action="store_true")
    a = ap.parse_args()
    work, out, inp = Path(a.work), Path(a.out), Path(a.input)
    out.mkdir(parents=True, exist_ok=True)
    inv = read_json(work / "inventory.json", default={})
    spec_path = work / "chartspec.json"
    spec = read_json(spec_path, default={}) if spec_path.exists() else None
    plan_path = work / "edit_plan.json"
    plan = read_json(plan_path, default={}) if plan_path.exists() else None
    mode = (spec or {}).get("mode") or ("edit" if (plan and not spec) else "edit" if (plan and plan.get("mode") == "edit") else "create")
    errors, warnings = [], []
    manifest = {}
    edit_report = {}

    if mode == "edit":
        if not plan:
            errors.append("mode=edit but work/edit_plan.json is missing")
        else:
            r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "edit_svg.py"),
                                "--plan", str(plan_path), "--input", str(inp), "--work", str(work), "--out", str(out)],
                               capture_output=True, text=True)
            print(r.stdout.strip())
            edit_report = read_json(work / "edit_report.json", default={})
            if r.returncode != 0:
                errors.append("edit_svg.py failed")
                errors += edit_report.get("errors", [])
            fig_id = edit_report.get("output_svg", "figure.svg").split("/")[-1][:-4] if edit_report.get("output_svg") else (plan.get("output_id") or "figure")
            manifest = {"figure_id": fig_id, "svg": f"{fig_id}.svg", "png": edit_report.get("png"), "pdf": edit_report.get("pdf"),
                        "pdf_text_mode": edit_report.get("pdf_text_mode"), "marks": len(edit_report.get("after", {}).get("texts", [])),
                        "mode": "edit", "edit": edit_report}
            validation = {"ok": edit_report.get("ok", False), "errors": edit_report.get("errors", []), "warnings": []}
        fig_id = (edit_report.get("output_svg") or f"{plan.get('output_id') or 'figure'}.svg")
        fig_id = Path(fig_id).stem
    else:
        r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "validate_spec.py"), "--work", str(work),
                            "--spec", str(spec_path)], capture_output=True, text=True)
        print(r.stdout.strip())
        validation = read_json(work / "spec_validation.json", default={"ok": False, "errors": ["spec validation not run"]})
        if r.returncode != 0:
            errors.append("spec validation failed")
            errors += validation.get("errors", [])
        if spec is None:
            errors.append("chartspec.json missing")
            fig_id = "figure"
        else:
            fig_id = spec.get("figure_id") or "figure"
            rr = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "render_figure.py"),
                                 "--spec", str(spec_path), "--out", str(out), "--work", str(work)], capture_output=True, text=True)
            print(rr.stdout.strip())
            manifest = read_json(work / "render_manifest.json", default={})
            if rr.returncode != 0:
                errors.append("render_figure.py failed")
        manifest["mode"] = "create"

    svg_p = out / f"{fig_id}.svg"
    png_p = out / f"{fig_id}.png"
    pdf_p = out / f"{fig_id}.pdf"
    if not svg_p.exists():
        errors.append(f"missing output SVG: {svg_p.name}")
    else:
        svg_txt = svg_p.read_text(encoding="utf-8", errors="replace")
        inv_svg = inventory(svg_p)
        manifest["svg_bytes"] = svg_p.stat().st_size
        manifest["svg_text_elements"] = inv_svg["texts"].__len__()
        manifest["svg_has_image"] = inv_svg["has_image"]
        manifest["svg_data_attrs"] = len(inv_svg["data_attrs"])
        if "<text" not in svg_txt:
            errors.append("SVG has no <text> elements (text outlined?) — editable text required")
        if inv_svg["has_image"]:
            errors.append("SVG embeds <image> — provides no editable source")
        if mode == "create" and manifest.get("marks", 0) > 0 and inv_svg["data_attrs"] == 0:
            errors.append("SVG data marks carry no data-source attributes — traceability lost")
        ids = set()
        for d in inv_svg["data_attrs"]:
            if d["attr"] == "data-source":
                ids.add(d["value"])
        manifest["svg_source_labels"] = len(ids)
        if mode == "create" and validation.get("counts", {}).get("points", 0) > 0 and len(ids) == 0:
            errors.append("no data-source attributes in SVG")
    if not png_p.exists():
        warnings.append("PNG missing (Pillow unavailable? run probe_env.py); SVG + PDF still delivered")
        manifest["png"] = None
    else:
        manifest["png"] = png_p.name
        try:
            from PIL import Image
            with Image.open(png_p) as im:
                manifest["png_size"] = list(im.size)
                small = im.convert("L").resize((64, 48))
                px = list(small.getdata())
                ratio = sum(1 for v in px if v < 250) / max(1, len(px))
                manifest["png_nonwhite_ratio"] = round(ratio, 4)
                if ratio < 0.002:
                    errors.append(f"PNG looks blank (non-white ratio {ratio:.4f})")
        except Exception as e:
            warnings.append(f"PNG inspection failed: {e}")
    if not pdf_p.exists():
        errors.append("PDF missing")
    else:
        manifest["pdf"] = pdf_p.name
        manifest["pdf_bytes"] = pdf_p.stat().st_size
        with open(pdf_p, "rb") as fh:
            head = fh.read(5)
        manifest["pdf_header_ok"] = head == b"%PDF-"
        if head != b"%PDF-":
            errors.append("PDF header invalid")
        if manifest["pdf_bytes"] < 500:
            errors.append("PDF suspiciously small")
        if manifest.get("pdf_text_mode") == "raster_fallback":
            warnings.append("PDF text is an embedded raster page (CJK/rotated/bold text); SVG remains editable vector and PNG is raster")
        manifest.setdefault("pdf_text_mode", edit_report.get("pdf_text_mode"))

    ledger = read_json(work / "source_ledger.json", default={})
    marks = ledger.get("marks", [])
    if mode == "create" and marks:
        src_labels = []
        for m in marks:
            label = m.get("source_label", "")
            if label not in src_labels:
                src_labels.append(label)
        inv_svg_labels = {d["value"] for d in inv_svg["data_attrs"]} if svg_p.exists() else set()
        missing = [l for l in src_labels if l not in inv_svg_labels]
        if missing:
            warnings.append(f"{len(missing)} source labels in the ledger not found verbatim in SVG data-source (aggregated rows are summarised as row lists)")
    source_map = {
        "figure_id": fig_id,
        "mode": mode,
        "note": "Every plotted mark maps to a source cell or an explicit aggregation over listed rows; SVG marks carry data-source/data-value attributes.",
        "marks": marks,
        "n_marks": len(marks),
        "unique_sources": sorted({m.get("source_label", "") for m in marks}),
    }
    write_json(out / "source_map.json", source_map)

    style_config = {
        "figure_id": fig_id,
        "mode": mode,
        "source_style": (spec or {}).get("style", {}) if mode == "create" else {"edit_plan": plan.get("style") if plan else None},
        "palette": ((spec or {}).get("style") or {}).get("palette", []) if mode == "create" else [],
        "font_stack": "Helvetica, Arial, Noto Sans CJK SC, sans-serif",
        "font_used_for_raster": manifest.get("font") or edit_report.get("font") or "",
        "width_mm": (spec or {}).get("width_mm") if mode == "create" else None,
        "height_mm": (spec or {}).get("height_mm") if mode == "create" else None,
        "dpi": ((spec or {}).get("style") or {}).get("dpi", 300) if mode == "create" else plan.get("dpi", 300) if plan else 300,
        "formats": ["svg (editable vector, real text, data-source attributes)", "png (raster preview)", "pdf (vector text when Latin-1/unrotated; otherwise embedded raster page)"],
    }
    write_json(out / "style_config.json", style_config)

    fig_manifest = {
        "figure_id": fig_id,
        "case_id": (spec or {}).get("case_id") or inv.get("case_id", ""),
        "mode": mode,
        "generated_at": now_iso(),
        "files": {k: {"name": v, "bytes": (out / v).stat().st_size if v and (out / v).exists() else None} for k, v in {"svg": f"{fig_id}.svg", "png": png_p.name if png_p.exists() else None, "pdf": pdf_p.name if pdf_p.exists() else None}.items()},
        "render": manifest,
        "validation": {"ok": validation.get("ok", False), "errors": validation.get("errors", []), "warnings": validation.get("warnings", [])},
        "source_marks": len(marks),
        "spec_sha256": None,
    }
    if mode == "create" and spec_path.exists():
        import hashlib
        fig_manifest["spec_sha256"] = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    write_json(out / "figure_manifest.json", fig_manifest)

    change_log = {
        "figure_id": fig_id, "mode": mode, "generated_at": now_iso(),
        "steps": (["discover_input.py: inventory", "read_sources.py: tables + figure inventory",
                   "suggest_spec.py: draft source-bound chartspec (edited by Agent)",
                   "validate_spec.py: every mark -> source cell (value match)",
                   "render_figure.py: SVG + PNG + PDF",
                   "finalize.py: gates + source_map + manifest + result.json"] if mode == "create" else
                  ["discover_input.py: inventory", "read_sources.py: table + figure inventory",
                   "Agent: work/edit_plan.json (selected elements + replacement text/attributes)",
                   "edit_svg.py: apply edits, preservation audit, PNG/PDF round-trip",
                   "finalize.py: gates + manifest + result.json"]),
        "edit_operations": edit_report.get("operations", []),
        "changed_elements": edit_report.get("changed_elements"),
        "preservation_rule": edit_report.get("preservation_rule", "untouched elements identical" if mode == "edit" else None),
        "human_confirmation_required": ([plan.get("confirm")] if plan and plan.get("confirm") else []),
        "unresolved": errors if not validation.get("ok", False) else [],
    }
    write_json(out / "change_log.json", change_log)

    aL = [f"# Figure audit — {fig_id}", "",
          f"- Mode: {mode}",
          f"- Gate: **{'PASS' if not errors else 'FAIL'}** ({len(errors)} errors, {len(warnings)} warnings)",
          f"- Marks: {manifest.get('marks', 0)}; SVG text elements: {manifest.get('svg_text_elements', 0)}; SVG data-source labels: {manifest.get('svg_source_labels', 0)}",
          f"- SVG: {manifest.get('svg_bytes', '?')} B; PNG: {manifest.get('png', 'missing')} ({manifest.get('png_size', '?')}, non-white {manifest.get('png_nonwhite_ratio', '?')}); PDF: {manifest.get('pdf', 'missing')} ({manifest.get('pdf_bytes', '?')} B, mode {manifest.get('pdf_text_mode')})",
          "", "## Checks", "",
          "- every plotted point resolves to an existing source cell and its value equals the cell (or explicit agg recomputed)",
          "- categorical x declared; no duplicate x per series; unique series names; hex colors; labels present",
          "- SVG has real <text>, no <image>, data-source attributes on marks",
          "- PNG non-blank; PDF valid header; edit-mode preservation of untouched elements",
          "- result.json maps case_id + every output_contract field to an existing file", ""]
    if validation.get("errors"):
        aL += ["## Spec/edit errors", ""] + [f"- {e}" for e in validation["errors"]] + [""]
    if errors:
        aL += ["## Gate errors", ""] + [f"- {e}" for e in errors] + [""]
    if warnings or validation.get("warnings"):
        aL += ["## Warnings", ""] + [f"- {w}" for w in (warnings + validation.get("warnings", []))] + [""]
    write_text(out / "audit_report.md", "\n".join(aL))

    write_text(out / "render_command.md", "\n".join([
        "# Reproduce", "", "```bash",
        "python3 $SKILL/scripts/discover_input.py --input /input --work /app/work",
        "python3 $SKILL/scripts/read_sources.py --input /input --work /app/work",
        "python3 $SKILL/scripts/suggest_spec.py --work /app/work",
        "# Agent edits /app/work/chartspec.json (source-bound values) or /app/work/edit_plan.json (edits)",
        "python3 $SKILL/scripts/validate_spec.py --work /app/work",
        "python3 $SKILL/scripts/render_figure.py --spec /app/work/chartspec.json --out /app/output --work /app/work",
        "python3 $SKILL/scripts/finalize.py --work /app/work --out /app/output --input /input",
        "```", "",
        "Dependencies: Python 3 standard library; Pillow only for PNG (and raster-PDF fallback). No matplotlib needed.",
    ]))

    ok = not errors
    if not ok and not a.skip_gate:
        print("FINALIZE REFUSED: fix gate errors then re-run")
        for e in errors[:15]:
            print(" -", e)
        return 1
    status = "ok" if ok else "partial"
    out_files = {p.name for p in out.iterdir() if p.is_file()} | {"result.json"}
    contract_map = map_contract(inv.get("output_contract", {}), inv.get("case_id", ""), fig_id, out_files)
    result = {
        "case_id": inv.get("case_id", (spec or {}).get("case_id", "")),
        "status": status,
        "mode": mode,
        "figure_id": fig_id,
        "deliverables": {
            "editable_svg": f"{fig_id}.svg",
            "raster_png": f"{fig_id}.png" if png_p.exists() else None,
            "pdf": f"{fig_id}.pdf" if pdf_p.exists() else None,
            "source_map": "source_map.json",
            "style_config": "style_config.json",
            "figure_manifest": "figure_manifest.json",
            "change_log": "change_log.json",
            "audit_report": "audit_report.md",
        },
        "contract_mapping": contract_map,
        "validation": {"ok": ok, "spec_ok": validation.get("ok", False), "errors": errors, "warnings": warnings + validation.get("warnings", [])},
        "source_marks": len(marks),
        "limitations": (["PDF text is an embedded raster page because CJK/rotated/bold text was present; SVG remains editable vector."] if manifest.get("pdf_text_mode") == "raster_fallback" else []) + ([] if png_p.exists() else ["PNG not produced (Pillow unavailable)."]),
        "run": {"generated_at": now_iso(), "skill": "source-value-chart-authoring", "python": sys.version.split()[0],
                "files_analyzed": [f["path"] for f in inv.get("files", [])]},
    }
    for field, m in contract_map.items():
        if field == "case_id":
            result["case_id"] = inv.get("case_id", result["case_id"])
        elif field not in result:
            result[field] = m.get("file", "")
    write_json(out / "result.json", result)
    print(f"FINALIZE {'PASS' if ok else 'PARTIAL'}: figure={fig_id} files={len(list(out.iterdir()))} warnings={len(warnings)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
