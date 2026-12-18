#!/usr/bin/env python3
"""Gate + assemble /app/output from interpretation.json and computed facts.

- Re-runs the interpretation gate (validate_interpretation logic via subprocess-free import).
- Builds interpretation_report.md, findings.json, fact_ledger.json, evidence_map.json,
  anomalies.json, trends.json, coverage.json, change_log.json, audit_report.md,
  result.json (case_id + every output_contract field).
- result.json is written LAST; exits 1 if the gate fails.

Usage: python3 finalize.py --work /app/work --output /app/output [--input /input]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import fmt, now_iso, read_json, write_json, write_text  # noqa: E402

COVERAGE_LABELS = {
    "hypothesis_variables": "假设与变量",
    "controls": "对照组",
    "equipment_materials": "设备与材料批次",
    "time_cost": "时间与成本",
    "parameter_range": "参数范围",
    "risk_anomaly": "风险与异常",
}
DEFAULT_CONTRACT = {
    "case_id": "原样保留",
    "deliverable": "interpretation_report.md",
    "evidence": "evidence_map.json",
    "result": "findings.json",
}


def cov_obj(v):
    if isinstance(v, str):
        return {"status": "covered", "evidence": v, "fact_refs": []}
    return v if isinstance(v, dict) else {"status": "unknown", "evidence": "", "fact_refs": []}


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(out)


def build_report(interp, facts, inv, notes):
    L = []
    L.append(f"# Experimental result interpretation — {interp.get('case_id', inv.get('case_id', ''))}")
    L.append("")
    L.append(f"- Status: **{interp.get('status')}**")
    L.append(f"- Generated: {now_iso()} by experimental-result-interpreter (deterministic facts + gated interpretation)")
    L.append(f"- Input files: {len(inv.get('files', []))}; facts computed: {len(facts)}")
    L.append("")
    L.append("## Summary")
    L.append("")
    L.append(str(interp.get("summary", "")))
    L.append("")

    L.append("## 1. Trends (结果趋势)")
    L.append("")
    rows = []
    for it in interp.get("trends", []):
        b = it.get("basis", {})
        rows.append([it.get("id", ""), it.get("statement", ""), it.get("direction", ""), it.get("magnitude", ""),
                     b.get("range", ""), b.get("groups", ""), b.get("method", ""), ", ".join(it.get("fact_refs", [])), it.get("confidence", "")])
    L.append(md_table(["id", "statement", "direction", "magnitude", "range", "groups", "method", "facts", "confidence"], rows))
    L.append("")

    L.append("## 2. Anomalies (异常点)")
    L.append("")
    rows = []
    for it in interp.get("anomalies", []):
        rows.append([it.get("id", ""), it.get("dimension", ""), it.get("object", ""), it.get("statement", ""),
                     it.get("rule", ""), it.get("threshold", ""), ", ".join(it.get("fact_refs", [])), it.get("confidence", "")])
    L.append(md_table(["id", "dimension", "object", "statement", "rule", "threshold", "facts", "confidence"], rows))
    L.append("")

    L.append("## 3. Candidate causes, ranked by evidence (可能原因)")
    L.append("")
    rows = []
    for it in sorted(interp.get("causes", []), key=lambda d: d.get("rank", 99)):
        sup = "; ".join(f"{r} ({facts_by_id.get(r, {}).get('metric', '?')})" for r in it.get("supporting_evidence", []))
        ce = "; ".join(it.get("counter_evidence", [])) if isinstance(it.get("counter_evidence"), list) else str(it.get("counter_evidence", ""))
        rows.append([it.get("rank", ""), it.get("statement", ""), sup, ce, it.get("testable_prediction", ""),
                     "; ".join(it.get("confounders", [])) if isinstance(it.get("confounders"), list) else str(it.get("confounders", "")),
                     it.get("confidence", "")])
    L.append(md_table(["rank", "candidate cause", "supporting evidence", "counter evidence / exclusions", "testable prediction", "confounders", "confidence"], rows))
    L.append("")
    L.append("> Cause candidates are hypotheses ranked by the evidence available in the input. Wording is association-level unless a controlled contrast supports causation.")
    L.append("")

    L.append("## 4. Verification steps for a second person (复核步骤)")
    L.append("")
    rows = []
    for it in interp.get("verification", []):
        rows.append([it.get("id", ""), it.get("action", ""), it.get("object", ""), it.get("file_or_field", ""),
                     it.get("expected", ""), it.get("decision_rule", ""), "yes" if it.get("blocking") else "no", ", ".join(it.get("fact_refs", []))])
    L.append(md_table(["id", "action", "object", "file / field / log", "expected", "decision rule", "blocking", "facts"], rows))
    L.append("")

    L.append("## 5. Next experiments (后续实验建议)")
    L.append("")
    rows = []
    for it in interp.get("next_experiments", []):
        rows.append([it.get("id", ""), it.get("change", ""), it.get("rationale", ""), it.get("expected", ""),
                     it.get("control", ""), ", ".join(it.get("fact_refs", []))])
    L.append(md_table(["id", "change", "rationale", "expected outcome", "control", "facts"], rows))
    L.append("")

    L.append("## Six-element coverage")
    L.append("")
    cov = interp.get("coverage", {})
    rows = []
    for k, label in COVERAGE_LABELS.items():
        c = cov_obj(cov.get(k))
        rows.append([label + f" (`{k}`)", c.get("status", ""), c.get("evidence", ""), ", ".join(c.get("fact_refs", []) or [])])
    L.append(md_table(["element", "status", "evidence / gap", "facts"], rows))
    L.append("")

    L.append("## Evidence ledger (referenced facts)")
    L.append("")
    refs = []
    for sec in ("trends", "anomalies", "causes", "verification", "next_experiments"):
        for it in interp.get(sec, []):
            refs += it.get("fact_refs", []) or it.get("supporting_evidence", [])
    seen = []
    for r in refs:
        if r not in seen and r in facts_by_id:
            seen.append(r)
    rows = []
    for r in seen:
        f = facts_by_id[r]
        s = f.get("source", {})
        loc = s.get("file", "")
        if s.get("sheet"):
            loc += f"#{s['sheet']}"
        if s.get("column"):
            loc += f"!{s['column']}"
        if s.get("json_path"):
            loc += "#" + s["json_path"]
        rows.append([r, f.get("type", ""), f.get("metric", ""), fmt(f.get("value")) if f.get("value") is not None else "",
                     f.get("unit", "") or "", loc, f.get("note", "")[:180]])
    L.append(md_table(["fact", "type", "metric", "value", "unit", "source locator", "method / note"], rows))
    L.append("")

    L.append("## Limitations, uncertainties and unresolved questions")
    L.append("")
    for x in interp.get("limitations", []):
        L.append(f"- {x}")
    if interp.get("uncertainties"):
        L.append("")
        L.append("### Uncertainties / thresholds needing confirmation")
        L.append("")
        for x in interp.get("uncertainties", []):
            L.append(f"- {x}")
    L.append("")

    L.append("## Sources")
    L.append("")
    for s in interp.get("sources", []):
        if isinstance(s, dict):
            L.append(f"- `{s.get('file', '')}` — {s.get('role', '')}. {s.get('notes', '')}".rstrip())
        else:
            L.append(f"- {s}")
    L.append("")

    if notes:
        L.append("## Run notes")
        L.append("")
        for n in notes:
            L.append(f"- {n}")
        L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("```bash")
    L.append("python3 $SKILL/scripts/discover_input.py --input /input --work /app/work")
    L.append("python3 $SKILL/scripts/extract_tables.py --input /input --work /app/work")
    L.append("python3 $SKILL/scripts/analyze.py --work /app/work")
    L.append("# Agent writes /app/work/interpretation.json from facts.json")
    L.append("python3 $SKILL/scripts/validate_interpretation.py --work /app/work")
    L.append("python3 $SKILL/scripts/finalize.py --work /app/work --output /app/output")
    L.append("```")
    L.append("")
    return "\n".join(L)


facts_by_id = {}


def map_contract(contract, files_available, case_id):
    """Map each output_contract field to a produced file (heuristic, documented in result.json)."""
    rules = [
        (r"case.?id|id", None),
        (r"deliver|report|interpret|conclusion|结论|报告|主结果", "interpretation_report.md"),
        (r"finding|result|analysis|main", "findings.json"),
        (r"evidence|source|ledger|来源|证据|映射", "evidence_map.json"),
        (r"anomal|异常", "anomalies.json"),
        (r"trend|趋势", "trends.json"),
        (r"coverage|checklist|six|六", "coverage.json"),
        (r"change|log|修改|记录", "change_log.json"),
        (r"audit|quality|check", "audit_report.md"),
        (r"run|status|meta", "run_meta.json"),
    ]
    mapping = {}
    for field, desc in (contract or {}).items():
        target = None
        if re.search(r"case.?id", field, re.I):
            mapping[field] = {"file": "result.json", "field": "case_id", "description": desc}
            continue
        for pat, f in rules:
            if f and re.search(pat, field, re.I) and f in files_available:
                target = f
                break
        if target is None:
            target = "findings.json" if "findings.json" in files_available else sorted(files_available)[0]
        mapping[field] = {"file": target, "description": desc}
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--skip-gate", action="store_true", help="assemble with status=partial even if gate fails (never hides errors)")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)

    # run the gate
    gate_rc = subprocess.call([sys.executable, str(Path(__file__).resolve().parent / "validate_interpretation.py"), "--work", str(work)])
    validation = read_json(work / "validation.json", default={"ok": False, "errors": ["validation.json missing"]})

    inv = read_json(work / "inventory.json", default={})
    facts_doc = read_json(work / "facts.json", default={"facts": []})
    facts = facts_doc.get("facts", [])
    global facts_by_id
    facts_by_id = {f["fact_id"]: f for f in facts}
    interp = read_json(work / "interpretation.json", default={"case_id": inv.get("case_id", ""), "status": "failed", "summary": "", "limitations": ["interpretation.json missing"]})
    anomalies = read_json(work / "anomalies.json", default={}).get("anomalies", [])
    trends = read_json(work / "trends.json", default={}).get("trends", [])
    causes_auto = read_json(work / "cause_candidates.json", default={}).get("candidates", [])
    tables = read_json(work / "tables.json", default={}).get("tables", [])

    ok = bool(validation.get("ok")) and gate_rc == 0
    status = interp.get("status", "partial")
    if not ok and not a.skip_gate:
        print("FINALIZE REFUSED: interpretation gate failed — fix errors then re-run (see work/validation.json)")
        for e in validation.get("errors", [])[:10]:
            print(" -", e)
        return 1
    if not ok:
        status = "partial"

    report_md = build_report(interp, facts, inv, [
        f"Gate: {'PASS' if ok else 'FAIL (assembled with status=partial)'}",
        f"Facts available: {len(facts)}; tables: {len(tables)}; auto anomaly candidates: {len(anomalies)}; auto trend candidates: {len(trends)}",
    ])
    write_text(out / "interpretation_report.md", report_md)

    findings = {
        "schema": "experimental-result-interpretation/v1",
        "case_id": interp.get("case_id", inv.get("case_id", "")),
        "status": status,
        "summary": interp.get("summary", ""),
        "trends": interp.get("trends", []),
        "anomalies": interp.get("anomalies", []),
        "causes": sorted(interp.get("causes", []), key=lambda d: d.get("rank", 99)),
        "verification": interp.get("verification", []),
        "next_experiments": interp.get("next_experiments", []),
        "coverage": interp.get("coverage", {}),
        "limitations": interp.get("limitations", []),
        "uncertainties": interp.get("uncertainties", []),
        "sources": interp.get("sources", []),
        "decision_summary": {
            "conclusion_strength": interp.get("conclusion_strength", ""),
            "causal_claims": [c.get("statement") for c in interp.get("causes", []) if c.get("is_causal_claim")],
            "unresolved": interp.get("uncertainties", []),
        },
    }
    write_json(out / "findings.json", findings)
    write_json(out / "fact_ledger.json", {"case_id": findings["case_id"], "n_facts": len(facts), "facts": facts})
    refs = []
    for sec in ("trends", "anomalies", "causes", "verification", "next_experiments"):
        for it in interp.get(sec, []):
            for r in (it.get("fact_refs") or it.get("supporting_evidence") or []):
                if r not in refs:
                    refs.append(r)
    write_json(out / "evidence_map.json", {
        "case_id": findings["case_id"],
        "referenced_facts": {r: {"source": facts_by_id.get(r, {}).get("source", {}), "metric": facts_by_id.get(r, {}).get("metric", ""),
                                 "value": facts_by_id.get(r, {}).get("value"), "method": facts_by_id.get(r, {}).get("method", "")} for r in refs},
        "all_fact_ids": [f["fact_id"] for f in facts],
        "note": "Every numeric statement in interpretation_report.md cites fact ids here; fact_ledger.json has all computed facts with source locators.",
    })
    write_json(out / "anomalies.json", {"case_id": findings["case_id"], "agent_anomalies": interp.get("anomalies", []), "auto_detected": anomalies})
    write_json(out / "trends.json", {"case_id": findings["case_id"], "agent_trends": interp.get("trends", []), "auto_detected": trends})
    write_json(out / "coverage.json", {"case_id": findings["case_id"], "six_elements": {k: cov_obj(interp.get("coverage", {}).get(k)) for k in COVERAGE_LABELS}})
    write_json(out / "change_log.json", {
        "case_id": findings["case_id"],
        "generated_at": now_iso(),
        "steps": [
            "discover_input.py: inventory + output_contract",
            "extract_tables.py: normalized tables with locators",
            "analyze.py: facts, robust anomalies, trends, group/control/calibration",
            "Agent: interpretation.json (five sections, cause ranking, coverage)",
            "validate_interpretation.py: gate",
            "finalize.py: report + structured outputs + contract mapping",
        ],
        "edits_after_selfcheck": [],
        "human_confirmation_required": interp.get("uncertainties", []),
        "unresolved": [e for e in validation.get("errors", [])] if not ok else [],
    })

    # run metadata without result.json yet
    run_meta = {
        "generated_at": now_iso(),
        "skill": "experimental-result-interpreter",
        "tool": "finalize.py",
        "validation": {"ok": ok, "errors": validation.get("errors", []), "warnings": validation.get("warnings", [])},
        "facts": len(facts),
        "tables": len(tables),
        "files_analyzed": [f["path"] for f in inv.get("files", [])],
        "python": sys.version.split()[0],
    }
    write_json(out / "run_meta.json", run_meta)

    # audit report
    aL = [f"# Audit report — {findings['case_id']}", "",
          f"- Gate: **{'PASS' if ok else 'FAIL'}** ({len(validation.get('errors', []))} errors, {len(validation.get('warnings', []))} warnings)",
          f"- Status: {status}",
          f"- Tables analysed: {len(tables)}; facts: {len(facts)}; trends auto: {len(trends)}; anomaly candidates auto: {len(anomalies)}",
          f"- Facts by type: {json.dumps(facts_doc.get('counts', {}), ensure_ascii=False)}", "",
          "## Checks performed", "",
          "- five sections non-empty; six-element coverage present",
          "- every fact_ref exists in fact_ledger.json",
          "- every numeric token in a statement matches a referenced fact value (or has an explicit unsourced_numbers reason)",
          "- anomaly object/dimension/rule/threshold; cause rank/support/counter-evidence/prediction; causal wording requires controlled contrast",
          "- verification has concrete file/field + expected + decision rule; next experiment has change/rationale/expected/control",
          "- limitations + sources + honest status", ""]
    if validation.get("errors"):
        aL += ["## Gate errors", ""] + [f"- {e}" for e in validation["errors"]] + [""]
    if validation.get("warnings"):
        aL += ["## Warnings", ""] + [f"- {w}" for w in validation["warnings"]] + [""]
    aL += ["## Method notes", "",
           "- Robust anomalies: modified z (|z|>3.5) with MAD, or IQR fence when MAD=0; flagged points are candidates, not verdicts.",
           "- Trends: Theil-Sen slope + Spearman rho + OLS R² on the discovered index/time column; row order only when no index exists (flagged).",
           "- Group/control contrasts: Welch t-test (screening only; pseudo-replication not corrected — stated in limitations).",
           "- Calibration: OLS with residual SD and LOD=3.3*s_resid/slope.",
           "- JSON scalar metrics are labelled as reported, not recomputed.", ""]
    write_text(out / "audit_report.md", "\n".join(aL))

    files_available = {p.name for p in out.iterdir() if p.is_file()} | {"result.json"}
    contract_map = map_contract(inv.get("output_contract", {}), files_available, findings["case_id"])
    result = {
        "case_id": findings["case_id"],
        "status": status,
        "summary": findings["summary"],
        "outputs": {p.name: p.name for p in sorted(out.iterdir()) if p.is_file()},
        "contract_mapping": contract_map,
        "deliverable": "interpretation_report.md",
        "evidence": "evidence_map.json",
        "findings": "findings.json",
        "fact_ledger": "fact_ledger.json",
        "validation": {"ok": ok, "errors": len(validation.get("errors", []))},
        "limitations": findings["limitations"],
        "uncertainties": findings["uncertainties"],
        "sources": findings["sources"],
        "run": run_meta,
    }
    # output_contract fields at top level, values = relative paths (or file ref for case_id)
    for field, m in contract_map.items():
        if field == "case_id":
            result["case_id"] = findings["case_id"]
        elif field not in result:
            result[field] = m.get("file", "")
    write_json(out / "result.json", result)
    print(f"FINALIZE {'PASS' if ok else 'PARTIAL'}: files={len(list(out.iterdir()))} -> {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
