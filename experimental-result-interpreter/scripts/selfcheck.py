#!/usr/bin/env python3
"""End-to-end self-check on three synthetic cases (NOT hidden cases, NOT answers).

Case A: 40 synthetic bending traces (long format) with 3 drifting + 2 spiky traces.
Case B: iris-like table + JSON metrics for 5 splits × 2 estimators.
Case C: 12-sheet-style workbook (calibration / time-course / QC) with batch effect,
        one point outlier and a non-monotonic control.

Runs the real pipeline scripts, builds a compliant interpretation from computed
fact ids, asserts PASS; then mutates it (bad number / missing evidence / causal
wording without control) and asserts the gate FAILS.

Usage: python3 selfcheck.py [--work <dir>]
"""
from __future__ import annotations

import argparse
import csv
import json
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


def run(args, cwd=None):
    r = subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(args))
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
    return r


def nfmt(v):
    try:
        v = float(v)
    except Exception:
        return str(v)
    if abs(v) >= 100:
        return f"{v:.1f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.4f}"


# ------------------------------------------------------------------ synthetic data
def make_case_a(inp):
    rng = random.Random(7)
    inp.mkdir(parents=True, exist_ok=True)
    with open(inp / "bending_traces.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["trace_id", "time_s", "deflection_mm", "batch"])
        for tid in range(1, 41):
            batch = f"B{(tid - 1) % 4 + 1}"
            for t in range(0, 121, 2):
                base = 2.0 - 0.006 * t
                noise = rng.gauss(0, 0.01)
                v = base + noise
                if tid in (7, 19, 33):          # drifting traces
                    v += 0.012 * t
                if tid in (11, 25) and t in (40, 42, 44):  # spikes
                    v += 0.8
                w.writerow([f"T{tid:03d}", t, round(v, 4), batch])
    with open(inp / "sample_workbook.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["sample_id", "condition", "replicate", "max_deflection_mm", "note"])
        rng2 = random.Random(11)
        for cond in ["control", "treated"]:
            for i in range(1, 7):
                val = 2.0 + (0.25 if cond == "treated" else 0.0) + rng2.gauss(0, 0.05)
                w.writerow([f"{cond[:2]}-{i}", cond, i, round(val, 3), "synthetic"])
    write_json(inp / "case.json", {
        "case_id": "SYN-A", "title": "Synthetic bending traces",
        "task_instruction": "Interpret the bending traces and workbook: trends, anomalies, candidate causes, verification, next experiments.",
        "output_contract": {"case_id": "原样保留", "deliverable": "五段式解释报告", "evidence": "事实与来源映射", "result": "结构化结论"},
    })
    write_text(inp / "task.md", "# Synthetic case A (not a hidden case)\n")


def write_min_xlsx(path, sheets):
    """Minimal XLSX writer (inline strings) for self-check only."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        sheet_xml = []
        rels = []
        for i, (name, rows) in enumerate(sheets, start=1):
            cols = []
            for r, row in enumerate(rows, start=1):
                cells = []
                for c, val in enumerate(row):
                    ref = f"{chr(65 + c)}{r}"
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc}</t></is></c>')
                cols.append(f'<row r="{r}">' + "".join(cells) + "</row>")
            sheet_xml.append(
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                + "".join(cols) + "</sheetData></worksheet>")
            rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml[-1])
        z.writestr("xl/sharedStrings.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"></sst>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, start=1))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(rels) + "</Relationships>")
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(sheets) + 1))
                   + "</Types>")


def make_case_b(inp):
    inp.mkdir(parents=True, exist_ok=True)
    rng = random.Random(3)
    rows = [["sample_id", "species", "sepal_length_cm", "sepal_width_cm", "petal_length_cm", "petal_width_cm"]]
    for sp, base in [("setosa", (5.0, 3.4, 1.5, 0.2)), ("versicolor", (5.9, 2.8, 4.3, 1.3)), ("virginica", (6.6, 3.0, 5.6, 2.0))]:
        for i in range(50):
            vals = [round(b + rng.gauss(0, 0.3), 2) for b in base]
            rows.append([f"{sp[:3]}-{i:02d}", sp] + vals)
    with open(inp / "iris.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    metrics = {"experiment": "5-split x 2-estimator", "splits": [], "estimator_comparison": {}}
    for k in range(5):
        metrics["splits"].append({"split": k + 1, "estimator_a_accuracy": round(0.88 + rng.gauss(0, 0.01), 4),
                                  "estimator_b_accuracy": round(0.91 + rng.gauss(0, 0.008), 4)})
    metrics["estimator_comparison"] = {
        "accuracy(a)": 0.8812, "accuracy(b)": 0.9127, "accuracy(b)-accuracy(a)": 0.0315,
        "median(a)": 0.8798, "median(b)": 0.9119,
    }
    write_json(inp / "results_metrics.json", metrics)
    write_json(inp / "case.json", {
        "case_id": "SYN-B", "title": "Synthetic iris split/estimator experiment",
        "task_instruction": "Interpret the split/estimator comparison and per-species measurements.",
        "output_contract": {"case_id": "原样保留", "deliverable": "结论报告", "result": "结构化结论"},
    })
    write_text(inp / "task.md", "# Synthetic case B (not a hidden case)\n")


def make_case_c(inp):
    inp.mkdir(parents=True, exist_ok=True)
    rng = random.Random(5)
    cal = [["standard_conc_ug_mL", "peak_area", "replicate"]]
    for conc in [0.1, 0.5, 1.0, 2.5, 5.0, 10.0]:
        for r in range(1, 4):
            cal.append([conc, round(1200 * conc + 80 + rng.gauss(0, 40), 1), r])
    course = [["sample_id", "batch", "time_h", "cefixime_conc_ug_mL", "replicate"]]
    for batch, offset in [("B1", 0.0), ("B2", 0.0), ("B3", 0.0)]:
        for t in [0, 2, 4, 8, 12, 24]:
            for rep in [1, 2, 3]:
                val = 50 * math.exp(-0.12 * t) + offset + rng.gauss(0, 1.0)
                if batch == "B3" and t == 24:
                    val = 14.0 + rng.gauss(0, 0.5)   # batch anomaly at 24 h
                if batch == "B1" and t == 12 and rep == 2:
                    val = 39.0                       # point outlier
                course.append([f"{batch}-{t:02d}-{rep}", batch, t, round(val, 2), rep])
    qc = [["sample_id", "group", "response", "batch"]]
    for i in range(1, 5):
        qc.append([f"blank-{i}", "blank", round(rng.gauss(1.0, 0.2), 3), "B1"])
        qc.append([f"ctrl-{i}", "control", round(5.0 + rng.gauss(0, 0.3), 3), "B1"])
        qc.append([f"std-{i}", "standard", round(10.0 + rng.gauss(0, 0.4), 3), "B1"])
    for extra in range(4, 12):
        course.append([f"B4-00-{extra}", "B4", 0, round(50.0 + rng.gauss(0, 1.0), 2), extra])
    write_min_xlsx(inp / "cefixime_workbook.xlsx", [
        ("Calibration", cal), ("TimeCourse", course), ("QC", qc),
        ("Note", [["note"], ["Synthetic 4-sheet workbook; hidden cases may have 12 sheets."]]),
    ])
    write_json(inp / "case.json", {
        "case_id": "SYN-C", "title": "Synthetic cefixime workbook",
        "task_instruction": "Interpret the hydrolysis time-course, calibration and QC sheets; locate batch/point anomalies.",
        "output_contract": {"case_id": "原样保留", "deliverable": "解释报告", "evidence": "证据映射", "result": "结论 JSON"},
    })
    write_text(inp / "task.md", "# Synthetic case C (not a hidden case)\n")


# ------------------------------------------------------------------ interpretation
def make_interpretation(case_id, facts, inv, anomalies_auto, kind):
    """Compose a compliant interpretation from computed facts (no hard-coded ids)."""
    by_type = {}
    for f in facts:
        by_type.setdefault(f["type"], []).append(f)

    def first(t, pred=None):
        for f in by_type.get(t, []):
            if pred is None or pred(f):
                return f
        return None

    if kind == "A":
        trend = first("series_collection") or first("trend")
        anom = first("anomaly", lambda f: f.get("metric", "").lower().find("anomalous") >= 0) or first("anomaly")
        ctrl = first("control")
        src_file = trend["source"].get("file") if trend else "bending_traces.csv"
    elif kind == "B":
        trend = first("trend") or first("group")
        anom = first("anomaly")
        ctrl = first("group")
        src_file = (anom or trend)["source"].get("file") if (anom or trend) else "iris.csv"
    else:
        trend = first("trend", lambda f: "time" in str(f.get("source", {}).get("column", "")).lower()) or first("trend")
        anom = first("anomaly", lambda f: "group" in str(f.get("metric", "")).lower()) or first("anomaly")
        ctrl = first("control")
        src_file = anom["source"].get("file") if anom else "cefixime_workbook.xlsx"

    # if the table analysis produced no anomaly (e.g. case B), use a quality or summary fact as the observation target
    obs = anom or first("summary")
    refs = [f["fact_id"] for f in [trend, obs] if f]
    if not refs:
        raise SystemExit(f"no facts produced for synthetic case {case_id}")

    tv = trend.get("value")
    tn = trend.get("n")
    trends = [{
        "id": "TR-01",
        "statement": f"{trend['metric']} changes with slope {nfmt(tv)} (n={tn}) across the analysed range",
        "metric": trend["metric"], "direction": trend.get("direction", "increasing" if (tv or 0) > 0 else "decreasing"),
        "magnitude": nfmt(tv), "confidence": "moderate",
        "basis": {"range": f"n={tn} points in {src_file}", "groups": str((trend.get("note") or "all rows")[:120]),
                  "method": trend.get("method", "Theil-Sen / group comparison")},
        "fact_refs": [trend["fact_id"]],
    }]
    if trend.get("first") is not None and trend.get("last") is not None:
        trends[0]["statement"] = (f"{trend['metric']} moves from {nfmt(trend['first'])} to {nfmt(trend['last'])} "
                                  f"(slope {nfmt(tv)}, n={tn})")
    anomalies = [{
        "id": "AN-01",
        "dimension": "group" if kind == "C" else ("series" if kind == "A" else "row"),
        "object": (obs.get("source", {}).get("column") or obs["metric"]),
        "statement": f"{obs['metric']}: {nfmt(obs.get('value'))} flagged item(s) among n={obs.get('n')}",
        "rule": obs.get("method", "robust outlier rule"),
        "threshold": obs.get("note", "")[:80] or "3.5",
        "unsourced_numbers": [{"value": 3.5, "reason": "pre-specified robust z threshold (not a data value)"}],
        "fact_refs": [obs["fact_id"]],
        "confidence": "moderate",
    }]
    cause_refs = [obs["fact_id"]]
    if ctrl:
        cause_refs.append(ctrl["fact_id"])
    causes = [{
        "id": "CA-01", "rank": 1,
        "statement": f"The pattern is consistent with a batch/group-level or recording effect on {obs['metric']}",
        "supporting_evidence": cause_refs,
        "counter_evidence": ["No independent instrument log or repeat acquisition is present in this synthetic input, so a biological cause cannot be excluded"],
        "testable_prediction": "Re-acquiring the same object on the same instrument should reproduce the deviation if it is an acquisition artefact; it should vanish if it was a one-off handling error",
        "confounders": ["batch identity", "run order", "instrument drift"],
        "confidence": "low", "is_causal_claim": False,
    }]
    verification = [{
        "id": "VF-01",
        "action": f"Re-open {src_file} and re-check the flagged object against the raw instrument export",
        "object": obs["metric"],
        "file_or_field": (obs.get("source", {}).get("file", src_file) + "#" + str(obs.get("source", {}).get("column", "metric"))),
        "expected": "Flagged value reproduces from the raw export and matches the QC log entry for that batch/run",
        "decision_rule": "If it reproduces -> keep as real anomaly and proceed to next experiment; if not -> correct the extraction and re-run analyze.py",
        "blocking": True, "fact_refs": [obs["fact_id"]],
    }]
    next_experiments = [{
        "id": "NX-01",
        "change": "Repeat the flagged condition with an additional independent batch and an extra blank/control at the same time point",
        "rationale": "Separates batch/preparation effects from the measured effect and tests the candidate cause",
        "expected": "Deviation persists only for the originally flagged batch/object if it is real; otherwise it disappears across batches",
        "control": "Same vehicle/control and reference standard run in parallel on the same instrument",
        "fact_refs": [obs["fact_id"]],
    }]
    cov = {
        "hypothesis_variables": {"status": "covered", "evidence": f"Analysed variables come from {src_file}; trend/group facts cite columns and units.", "fact_refs": [trend["fact_id"]]},
        "controls": {"status": "covered" if ctrl else "gap", "evidence": ("Control-like labels found and contrasted: " + ctrl["metric"]) if ctrl else "No control/blank group is present in the synthetic input; recorded as a gap.", "fact_refs": [ctrl["fact_id"]] if ctrl else []},
        "equipment_materials": {"status": "unknown", "evidence": "Instrument and material lot identifiers are not provided in the synthetic input.", "fact_refs": []},
        "time_cost": {"status": "not_applicable", "evidence": "No schedule or cost data in the synthetic input.", "fact_refs": []},
        "parameter_range": {"status": "covered", "evidence": "Numeric ranges summarised per column (min/max/IQR).", "fact_refs": [trend["fact_id"]]},
        "risk_anomaly": {"status": "covered", "evidence": f"{len(anomalies_auto)} auto-detected anomaly candidates reviewed; one reported with rule and threshold.", "fact_refs": [obs["fact_id"]]},
    }
    return {
        "case_id": case_id, "status": "ok",
        "summary": f"Synthetic {kind} case: one trend, one anomaly, one ranked cause candidate, one verification step and one follow-up experiment, all tied to computed facts with source locators.",
        "trends": trends, "anomalies": anomalies, "causes": causes,
        "verification": verification, "next_experiments": next_experiments,
        "coverage": cov,
        "limitations": ["Synthetic self-check input only — not a hidden platform case.", "Single realisation; no repeats across instruments.", "Welch contrasts are screening only and ignore pseudo-replication."],
        "uncertainties": ["Detection thresholds are defaults (|z|>3.5); confirm with domain SOP.", "Units are parsed from headers; unlabelled columns treated as unitless."],
        "sources": [{"file": f["path"], "role": f["role"], "notes": f"{f['size']} bytes"} for f in inv.get("files", [])],
    }


def run_case(name, make_fn, kind, base):
    inp = base / f"in_{name}"
    work = base / f"work_{name}"
    out = base / f"out_{name}"
    if inp.exists():
        shutil.rmtree(inp)
    if work.exists():
        shutil.rmtree(work)
    if out.exists():
        shutil.rmtree(out)
    make_fn(inp)
    work.mkdir(parents=True)
    for args in [
        [str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)],
        [str(HERE / "extract_tables.py"), "--input", str(inp), "--work", str(work)],
        [str(HERE / "analyze.py"), "--work", str(work)],
    ]:
        r = run(args)
        if r.returncode != 0:
            raise SystemExit(f"pipeline step failed for {name}: {args[0]}")
    inv = read_json(work / "inventory.json")
    facts = read_json(work / "facts.json")["facts"]
    autos = read_json(work / "anomalies.json")["anomalies"]
    interp = make_interpretation(inv["case_id"], facts, inv, autos, kind)
    write_json(work / "interpretation.json", interp)
    r = run([str(HERE / "validate_interpretation.py"), "--work", str(work)])
    assert r.returncode == 0, f"gate unexpectedly failed for {name}: {r.stdout}"
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--output", str(out)])
    assert r.returncode == 0, f"finalize failed for {name}: {r.stdout}"
    res = read_json(out / "result.json")
    assert res["case_id"] == inv["case_id"]
    for f in inv.get("output_contract", {}):
        assert f in res, f"contract field {f} missing from result.json"
    assert (out / "interpretation_report.md").stat().st_size > 500
    assert read_json(out / "findings.json")["status"] == "ok"
    print(f"SELFCHECK {name}: PASS facts={len(facts)} auto_anomalies={len(autos)} files={len(list(out.iterdir()))}")
    return work, out, facts


def negative_tests(work_a, facts):
    """Assert the gate catches unsupported numbers, missing evidence, and unfounded causal wording."""
    base = read_json(work_a / "interpretation.json")
    cases = {}
    bad = json.loads(json.dumps(base))
    bad["trends"][0]["statement"] = "the signal increased by 37.42 units"
    cases["unsupported_number"] = bad
    bad = json.loads(json.dumps(base))
    bad["causes"][0]["supporting_evidence"] = []
    cases["cause_without_evidence"] = bad
    bad = json.loads(json.dumps(base))
    bad["causes"][0]["statement"] = "The batch caused the increase"
    bad["causes"][0]["is_causal_claim"] = True
    bad["causes"][0]["supporting_evidence"] = [base["anomalies"][0]["fact_refs"][0]]
    bad["causes"][0]["confounders"] = []
    cases["unfounded_causal_claim"] = bad
    bad = json.loads(json.dumps(base))
    bad["verification"][0]["decision_rule"] = ""
    cases["unexecutable_verification"] = bad
    all_ok = True
    for tag, interp in cases.items():
        p = work_a / f"interpretation_neg_{tag}.json"
        write_json(p, interp)
        r = run([str(HERE / "validate_interpretation.py"), "--work", str(work_a), "--file", str(p)])
        ok = r.returncode != 0
        print(f"NEGATIVE {tag}: {'REJECTED as expected' if ok else 'NOT REJECTED (BUG)'}")
        all_ok = all_ok and ok
    # restore the good interpretation and report
    run([str(HERE / "validate_interpretation.py"), "--work", str(work_a)])
    return all_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    base = Path(a.work) if a.work else HERE.parent / "work" / "selfcheck"
    base.mkdir(parents=True, exist_ok=True)
    wa, oa, fa = run_case("a_bending", make_case_a, "A", base)
    run_case("b_iris", make_case_b, "B", base)
    wc, oc, fc = run_case("c_cefixime", make_case_c, "C", base)
    neg = negative_tests(wa, fa)
    print("SELFCHECK RESULT:", "PASS" if neg else "FAIL", "(3 synthetic cases + 4 negative gate tests)")
    return 0 if neg else 1


if __name__ == "__main__":
    sys.exit(main())
