#!/usr/bin/env python3
"""Initialize / validate the figure-reading sheet (figures must be read, not guessed).

The Agent inspects each figure with platform tools (read_image, pdf-render-tool,
ocr-tool, pdftotext) and fills work/figure_readings.json:

{
  "readings": [
    {"figure": "figure1.png", "panel": "A", "description": "Bar chart of yields per group",
     "axes": {"x": "Group", "y": "Yield", "unit": "%"}, "n": 6, "error_bar": "SD",
     "value_readings": [{"label": "Control", "value": 41.2, "unit": "%", "where": "panel A, bar 1"}],
     "stats": "no significant difference reported", "source_tool": "read_image",
     "figures_panels": ["A", "B"], "confidence": "high", "notes": ""}
  ],
  "skipped_figures": [{"figure": "schematic.svg", "reason": "not a data figure"}]
}

`init` writes a template with one entry per discovered figure; `validate` checks
every figure has at least one substantive reading (or an explicit skip reason).
Values in readings become facts (type=figure_reading) after extract_facts.py.

Usage: python3 figure_readings.py init|validate --work /app/work
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, to_number, write_json  # noqa: E402


def figures(work):
    return read_json(work / "figures.json", default={"figures": []}).get("figures", [])


def cmd_init(work):
    figs = figures(work)
    target = work / "figure_readings.json"
    if target.exists():
        print(f"figure_readings.json already exists ({target}) — not overwritten")
        return
    readings = []
    for f in figs:
        ent = {"figure": f["file"], "panel": "", "description": "", "axes": {"x": "", "y": "", "unit": ""},
               "n": None, "error_bar": "", "value_readings": [], "stats": "",
               "source_tool": "read_image", "figures_panels": [], "confidence": "moderate", "notes": ""}
        if f.get("svg"):
            texts = [t["text"] for t in (f["svg"].get("texts") or [])][:20]
            ent["notes"] = "SVG text labels auto-extracted (verify against image): " + " | ".join(texts)
        readings.append(ent)
    write_json(target, {"readings": readings, "skipped_figures": []})
    print(f"FIGURES init: {len(readings)} figure(s) -> {target} (fill description/axes/values/stats after inspecting)")


def cmd_validate(work):
    figs = {f["file"] for f in figures(work)}
    doc = read_json(work / "figure_readings.json", default={"readings": [], "skipped_figures": []})
    readings = doc.get("readings", []) or []
    skipped = {s.get("figure"): s.get("reason", "") for s in (doc.get("skipped_figures") or [])}
    errors, warnings = [], []
    covered = set()
    for i, r in enumerate(readings):
        w = f"readings[{i}]"
        fig = r.get("figure", "")
        if fig not in figs:
            warnings.append(f"{w}: figure {fig!r} not in figures.json")
        if not str(r.get("description", "")).strip():
            errors.append(f"{w}: description is empty — say what the figure shows")
        if not str(r.get("source_tool", "")).strip():
            errors.append(f"{w}: source_tool required (how you read it)")
        if r.get("confidence") not in {"high", "moderate", "low"}:
            warnings.append(f"{w}: confidence should be high/moderate/low")
        for j, v in enumerate(r.get("value_readings", []) or []):
            if to_number(v.get("value")) is None:
                errors.append(f"{w}.value_readings[{j}]: value must be numeric")
            if not str(v.get("where", "")).strip():
                warnings.append(f"{w}.value_readings[{j}]: where (panel/axis/bar) missing")
        if fig:
            covered.add(fig)
    for fig in sorted(figs - covered):
        if fig in skipped and str(skipped[fig]).strip():
            continue
        errors.append(f"figure {fig} has no reading and no skipped_figures reason — inspect it with read_image/pdf-render-tool/ocr-tool and fill figure_readings.json")
    for fig, why in skipped.items():
        if not str(why).strip():
            errors.append(f"skipped figure {fig} needs a reason")
    write_json(work / "figure_readings_validation.json", {"ok": not errors, "errors": errors, "warnings": warnings,
                                                          "figures": len(figs), "readings": len(readings)})
    print(f"FIGURES validate {'PASS' if not errors else 'FAIL'}: figures={len(figs)} readings={len(readings)} errors={len(errors)} warnings={len(warnings)}")
    for e in errors[:20]:
        print(" -", e)
    return 0 if not errors else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["init", "validate"])
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    if a.cmd == "init":
        cmd_init(work)
        return 0
    return cmd_validate(work)


if __name__ == "__main__":
    sys.exit(main())
