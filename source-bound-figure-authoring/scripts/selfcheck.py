#!/usr/bin/env python3
"""Synthetic end-to-end self-check for the source-bound scientific figure skill.

Requires Pillow (for the PNG preview / PDF embedding). Run with an interpreter that
has PIL, e.g. the bundled DSH python. Usage:
  python3 scripts/selfcheck.py --work /tmp/fig-selfcheck

Builds a synthetic case (biology notes + evidence text + expression CSV + a draft SVG),
writes a grounded spec (entities/edges with verbatim quotes; chart cells bound to CSV
rows), renders SVG/PNG/PDF, validates, finalizes, and tests edit + negative gates.
No hidden/formal case is used.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def run(script, *args, check=False):
    r = subprocess.run([PY, str(HERE / script), *[str(a) for a in args]],
                       capture_output=True, text=True,
                       env={"PYTHONDONTWRITEBYTECODE": "1",
                            "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})
    if check and r.returncode != 0:
        raise SystemExit(f"{script} failed: {r.stdout[-1800:]}\n{r.stderr[-800:]}")
    return r


def wjson(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/fig-selfcheck")
    a = ap.parse_args()
    base = Path(a.work)
    if base.exists():
        shutil.rmtree(base)
    inp, work, out = base / "input", base / "work", base / "output"
    inp.mkdir(parents=True)
    checks = []

    def ok(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if (detail and not cond) else ""))

    try:
        import PIL  # noqa: F401
    except Exception:
        print("ERROR: Pillow is required for PNG/PDF in the self-check; run with a Python that has PIL")
        return 2

    # ------------------------------------------------------------ synthetic input
    (inp / "task.md").write_text(
        "# Synthetic figure task\n\nCreate figure03 as a scientific overview: a mechanism diagram from the "
        "primary biological notes and an expression chart from the source data. Deliver editable SVG, PNG "
        "and PDF, with a manifest mapping every entity/edge/value to its source.\n", encoding="utf-8")
    wjson(inp / "case.json", {
        "case_id": "SELF-FIG-01",
        "workorder": "scientific_overview",
        "required_entities": ["TF Alpha", "Gene Beta", "Protein Gamma", "Pathway Delta"],
        "output_contract": {"figure_svg": "figure03.svg", "figure_png": "figure03.png",
                            "figure_pdf": "figure03.pdf", "figure_manifest": "figure_manifest.json",
                            "audit_report": "audit_report.md", "change_log": "change_log.json",
                            "result": "result.json"},
    })
    (inp / "biology_notes.md").write_text(
        "# Primary biological notes\n\n"
        "In the synthetic pathway, TF Alpha activates Gene Beta by binding its promoter.\n\n"
        "Protein Gamma inhibits Pathway Delta through a feedback loop.\n\n"
        "All relationships were confirmed in the 2024 review.\n", encoding="utf-8")
    (inp / "evidence.txt").write_text(
        "Synthetic evidence note: Gene Beta and Protein Gamma were measured in 3 replicates per condition.\n", encoding="utf-8")
    (inp / "expression.csv").write_text(
        "condition,marker,expression_tpm,n\n"
        "Control,Gene Beta,12.5,3\n"
        "Treatment,Gene Beta,18.3,3\n"
        "Control,Protein Gamma,8.4,3\n"
        "Treatment,Protein Gamma,5.1,3\n", encoding="utf-8")
    (inp / "draft_figure.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400" viewBox="0 0 600 400">'
        '<g id="layer-background"><rect id="panel-a" x="0" y="0" width="600" height="400" fill="#EEEEEE"/></g>'
        '<g id="layer-labels"><text id="chart-title-C1" x="300" y="40" font-size="16" text-anchor="middle">Gene Beta expression</text>'
        '<text id="old-note" x="20" y="380" font-size="12">Draft</text></g></svg>\n', encoding="utf-8")

    r = run("svg_inventory.py", "--svg", inp / "draft_figure.svg", "--out", work / "draft_inventory.json")
    inv = json.loads((work / "draft_inventory.json").read_text()) if r.returncode == 0 else {}
    ok("svg_inventory lists editable texts", r.returncode == 0 and inv.get("n_text") == 2 and
       {t["id"] for t in inv.get("texts", [])} == {"chart-title-C1", "old-note"}, r.stdout[-300:])

    # --------------------------------------------------------------- pipeline
    r = run("read_case.py", "--input", inp, "--work", work)
    ok("read_case exits 0", r.returncode == 0, r.stderr[-400:])
    info = json.loads((work / "case_info.json").read_text())
    ok("case_id + workorder + required entities", info["case_id"] == "SELF-FIG-01" and
       info["workorder"] == "scientific_overview" and len(info["required_entities"]) == 4, str(info.get("required_entities")))
    ok("contract mapped", info["contract_fields"][0]["candidate_files"] == ["figure03.svg"], str(info["contract_fields"][:1]))
    r = run("read_sources.py", "--input", inp, "--work", work)
    ok("read_sources exits 0", r.returncode == 0, r.stdout[-500:] + r.stderr[-300:])
    sj = json.loads((work / "sources.json").read_text())
    tj = json.loads((work / "data_tables.json").read_text())
    smap = {s["path"]: s for s in sj["sources"]}
    ok("2 text sources + 1 table", len(smap) == 2 and len(tj["tables"]) == 1 and len(tj["tables"][0]["rows"]) == 4,
       f"{list(smap)} tables={len(tj['tables'])}")

    def block(path, needle):
        for b in smap[path]["blocks"]:
            if needle in b["text"]:
                return b
        raise SystemExit(f"needle not found in {path}: {needle}")

    b1 = block("biology_notes.md", "TF Alpha activates Gene Beta")
    b2 = block("biology_notes.md", "Protein Gamma inhibits Pathway Delta")
    b3 = block("evidence.txt", "3 replicates")
    tab = tj["tables"][0]
    rows = {r_["row"]: r_["cells"] for r_ in tab["rows"]}

    def datum(row):
        c = rows[row]
        return {"category": c["condition"], "value": float(c["expression_tpm"]), "label": c["expression_tpm"],
                "cell": {"file": tab["path"], "row": row, "category_column": "condition",
                         "value_column": "expression_tpm"}}

    spec = {
        "figure_id": "figure03",
        "title": "Synthetic pathway overview: TF Alpha, Gene Beta and Protein Gamma",
        "subtitle": "Mechanism (left) and expression (right); every element bound to a source",
        "canvas": {"width": 1400, "height": 820},
        "entities": [
            {"id": "E1", "label": "TF Alpha", "source_ref": {"source_id": smap["biology_notes.md"]["source_id"],
                                                             "block_id": b1["block_id"], "quote": "TF Alpha activates Gene Beta"}},
            {"id": "E2", "label": "Gene Beta", "source_ref": {"source_id": smap["biology_notes.md"]["source_id"],
                                                              "block_id": b1["block_id"], "quote": "TF Alpha activates Gene Beta by binding its promoter"}},
            {"id": "E3", "label": "Protein Gamma", "source_ref": {"source_id": smap["biology_notes.md"]["source_id"],
                                                                  "block_id": b2["block_id"], "quote": "Protein Gamma inhibits Pathway Delta"}},
            {"id": "E4", "label": "Pathway Delta", "source_ref": {"source_id": smap["biology_notes.md"]["source_id"],
                                                                  "block_id": b2["block_id"], "quote": "Protein Gamma inhibits Pathway Delta through a feedback loop"}},
        ],
        "edges": [
            {"id": "R1", "source": "E1", "target": "E2", "label": "activates", "style": "activate",
             "source_ref": {"source_id": smap["biology_notes.md"]["source_id"], "block_id": b1["block_id"],
                            "quote": "TF Alpha activates Gene Beta"}},
            {"id": "R2", "source": "E3", "target": "E4", "label": "inhibits", "style": "inhibit",
             "source_ref": {"source_id": smap["biology_notes.md"]["source_id"], "block_id": b2["block_id"],
                            "quote": "Protein Gamma inhibits Pathway Delta"}},
        ],
        "diagram_rows": [["E1", "E3"], ["E2", "E4"]],
        "diagram_box": [40, 96, 560, 520],
        "charts": [
            {"id": "C1", "title": "Expression of Gene Beta and Protein Gamma (TPM)", "type": "bar",
             "unit": "TPM", "y_label": "Expression (TPM)", "x_label": "Condition",
             "panel": [640, 96, 700, 520], "show_values": True,
             "series": [
                 {"name": "Gene Beta", "color": "#4C78A8", "cells": [datum(1), datum(2)]},
                 {"name": "Protein Gamma", "color": "#F58518", "cells": [datum(3), datum(4)]},
             ],
             "n_note": "n = 3 replicates per condition"},
        ],
        "panels": [{"id": "a", "label": "a", "rect": [30, 80, 580, 550], "title": "Mechanism"},
                   {"id": "b", "label": "b", "rect": [630, 80, 720, 550], "title": "Expression"}],
        "sources_note": ["Sources: S01 biology_notes.md [S01.B001]; S02 evidence.txt; Data: expression.csv rows 1-4"],
    }
    wjson(work / "spec.json", spec)
    r = run("validate_spec.py", "--work", work)
    ok("validate_spec passes", r.returncode == 0 and "RESULT: PASS" in r.stdout, r.stdout[-1200:])
    r = run("render_figure.py", "--work", work, "--output", out, "--scale", "1.5")
    ok("render_figure exits 0 (SVG+PNG+PDF)", r.returncode == 0 and "RESULT: PASS" in r.stdout,
       r.stdout[-1200:] + r.stderr[-400:])
    ok("contract files exist (svg/png/pdf)", all((out / f).is_file() and (out / f).stat().st_size > 1000
                                                 for f in ("figure03.svg", "figure03.png", "figure03.pdf")))
    svg_text = (out / "figure03.svg").read_text()
    ok("SVG editable text + layers", "<text" in svg_text and 'id="layer-chart-data"' in svg_text
       and 'id="layer-diagram-nodes"' in svg_text and 'id="layer-sources"' in svg_text)
    ok("SVG has no raster image", "<image" not in svg_text)
    ok("SVG entity labels present", all(x in svg_text for x in ("TF Alpha", "Gene Beta", "Protein Gamma", "Pathway Delta")))
    ok("SVG data marks bound to cells", 'data-value="12.5"' in svg_text and
       'data-source="expression.csv#row=1,column=expression_tpm"' in svg_text and
       'data-value="18.3"' in svg_text and 'data-source="expression.csv#row=4,column=expression_tpm"' in svg_text)
    ok("PNG real", (out / "figure03.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n")
    ok("PDF real", (out / "figure03.pdf").read_bytes()[:5] == b"%PDF-")
    prov = json.loads((out / "provenance.json").read_text())
    ok("provenance covers 4 entities + 2 edges + 4 data marks", prov["counts"] == {"entities": 4, "edges": 2, "data_marks": 4, "charts": 1},
       str(prov["counts"]))
    r = run("validate_figure.py", "--input", inp, "--work", work, "--output", out)
    ok("validate_figure passes before finalize (with manifest/result warnings)", r.returncode == 0 and
       "MANIFEST_NOT_YET" in r.stdout and "RESULT_NOT_YET" in r.stdout, r.stdout[-1200:])
    r = run("finalize.py", "--input", inp, "--work", work, "--output", out)
    ok("finalize exits 0", r.returncode == 0, r.stdout[-1000:] + r.stderr[-300:])
    res = json.loads((out / "result.json").read_text())
    ok("result case_id/status/contract fields", res["case_id"] == "SELF-FIG-01" and res["status"] == "ok"
       and res["figure_svg"] == "figure03.svg" and res["figure_png"] == "figure03.png"
       and res["figure_pdf"] == "figure03.pdf" and res["figure_manifest"] == "figure_manifest.json"
       and res["audit_report"] == "audit_report.md" and res["change_log"] == "change_log.json"
       and res["result"] == "result.json", json.dumps(res.get("outputs")))
    man = json.loads((out / "figure_manifest.json").read_text())
    ok("manifest lists svg/png/pdf with hashes + entities/edges/charts",
       man["files"]["svg"]["sha256"] and man["files"]["png"]["sha256"] and man["files"]["pdf"]["sha256"]
       and len(man["entities"]) == 4 and len(man["edges"]) == 2 and len(man["charts"]) == 1
       and man["exports_checks"]["svg_editable_text"] and man["exports_checks"]["svg_no_image"])
    ok("audit report has provenance + edit sections", (out / "audit_report.md").is_file() and
       "TF Alpha" in (out / "audit_report.md").read_text() and "来源" in (out / "audit_report.md").read_text())
    r = run("validate_figure.py", "--input", inp, "--work", work, "--output", out)
    ok("final validate_figure passes", r.returncode == 0 and "RESULT: PASS" in r.stdout, r.stdout[-1200:])

    # ---------------------------------------------------------------- edit mode
    ed_dir = base / "edit_test"
    ed_dir.mkdir()
    ed_work = base / "edit_work"
    shutil.copytree(work, ed_work)
    wjson(ed_dir / "edit_plan.json", {"edits": [
        {"op": "replace_text", "target": {"id": "chart-title-C1"}, "new": "Expression of Gene Beta and Protein Gamma (TPM)",
         "reason": "clarify marker names in chart title"},
        {"op": "set_attr", "target": {"id": "node-E1"}, "attr": "fill", "value": "#FFF3D6",
         "reason": "highlight the upstream transcription factor"},
        {"op": "add_text", "target": {"layer": "layer-labels"}, "x": 660, "y": 668,
         "text": "Values are group means over 3 replicates.", "id": "ann-1", "size": 11,
         "source_ref": {"source_id": smap["evidence.txt"]["source_id"], "block_id": b3["block_id"]},
         "reason": "add a sample-size note"},
    ]})
    r = run("edit_svg.py", "--input-svg", out / "figure03.svg", "--edit-plan", ed_dir / "edit_plan.json",
            "--output-svg", ed_dir / "edited.svg", "--log", ed_dir / "change_log.json", "--work", ed_work)
    ok("edit_svg exits 0 with preservation", r.returncode == 0 and "RESULT: PASS" in r.stdout,
       r.stdout[-1000:] + r.stderr[-300:])
    clog = json.loads((ed_dir / "change_log.json").read_text())
    rep = json.loads((ed_work / "edit_report.json").read_text())
    ok("change_log records 3 applied edits", len(clog["edits"]) == 3 and all(e["status"] == "applied" for e in clog["edits"]))
    ok("edit preservation report ok", rep["ok"] and rep["preserved_missing"] == [] and clog["preserved"]["ok"],
       json.dumps(rep)[:400])
    edited = (ed_dir / "edited.svg").read_text()
    ok("edited text applied; other text preserved", "Expression of Gene Beta and Protein Gamma (TPM)" in edited
       and "TF Alpha" in edited and "Pathway Delta" in edited and "Draft" not in edited and "ann-1" in edited)
    # negative edit: missing target
    wjson(ed_dir / "bad_plan.json", {"edits": [{"op": "replace_text", "target": {"text": "no such label at all"}, "new": "x"}]})
    r = run("edit_svg.py", "--input-svg", out / "figure03.svg", "--edit-plan", ed_dir / "bad_plan.json",
            "--output-svg", ed_dir / "bad.svg", "--log", ed_dir / "bad_log.json", "--work", ed_work)
    ok("negative: edit target missing rejected", r.returncode == 1 and "target not found" in r.stdout,
       r.stdout[-400:])

    # ---------------------------------------------------------------- negatives
    def neg_spec(name, mutate, expect_code):
        w2 = base / f"neg_{name}"
        if w2.exists():
            shutil.rmtree(w2)
        shutil.copytree(work, w2)
        mutate(w2)
        rr = run("validate_spec.py", "--work", w2)
        ok("negative spec:" + name, rr.returncode == 1 and expect_code in rr.stdout, rr.stdout[-700:])

    def m_required(w):
        sp = json.loads((w / "spec.json").read_text())
        sp["entities"] = [e for e in sp["entities"] if e["label"] != "Pathway Delta"]
        sp["edges"] = [e for e in sp["edges"] if e["target"] != "E4"]
        wjson(w / "spec.json", sp)

    neg_spec("missing_required_entity", m_required, "REQUIRED_ENTITIES")

    def m_quote(w):
        sp = json.loads((w / "spec.json").read_text())
        sp["entities"][0]["source_ref"]["quote"] = "TF Alpha activates Gene Zeta in 1999"
        wjson(w / "spec.json", sp)

    neg_spec("fabricated_quote", m_quote, "REF_QUOTE")

    def m_value(w):
        sp = json.loads((w / "spec.json").read_text())
        sp["charts"][0]["series"][0]["cells"][0]["value"] = 99.0
        wjson(w / "spec.json", sp)

    neg_spec("value_not_in_source", m_value, "CELL_VALUE_MATCH")

    def m_row(w):
        sp = json.loads((w / "spec.json").read_text())
        sp["charts"][0]["series"][0]["cells"][0]["cell"]["row"] = 99
        wjson(w / "spec.json", sp)

    neg_spec("cell_row_missing", m_row, "CELL_ROW")

    def m_dup(w):
        sp = json.loads((w / "spec.json").read_text())
        sp["entities"][1]["id"] = "E1"
        wjson(w / "spec.json", sp)

    neg_spec("duplicate_entity_id", m_dup, "ENTITY_ID_UNIQUE")

    def neg_fig(name, mutate, expect_code):
        o2 = base / f"neg_fig_{name}"
        if o2.exists():
            shutil.rmtree(o2)
        shutil.copytree(out, o2)
        mutate(o2)
        rr = run("validate_figure.py", "--input", inp, "--work", work, "--output", o2)
        ok("negative figure:" + name, rr.returncode == 1 and expect_code in rr.stdout, rr.stdout[-800:])

    neg_fig("missing_png", lambda o: (o / "figure03.png").unlink(), "PNG_REAL")

    def m_raster(o):
        (o / "figure03.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="820" viewBox="0 0 1400 820">'
            '<g id="layer-background"><image href="figure03.png" x="0" y="0" width="1400" height="820"/></g></svg>\n')

    neg_fig("raster_only_svg", m_raster, "SVG_NO_RASTER_IMAGE")

    def m_result(o):
        d = json.loads((o / "result.json").read_text())
        d.pop("figure_svg", None)
        wjson(o / "result.json", d)

    neg_fig("result_missing_contract_field", m_result, "RESULT_FIELD_figure_svg")

    def m_label(o):
        t = (o / "figure03.svg").read_text().replace("Pathway Delta", "Pathway Omega")
        (o / "figure03.svg").write_text(t)

    neg_fig("entity_label_lost", m_label, "SVG_ENTITY_LABEL_E4")

    print(f"\nRESULT: {'PASS' if all(c[1] for c in checks) else 'FAIL'} ({sum(1 for c in checks if c[1])}/{len(checks)} checks)")
    return 0 if all(c[1] for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
