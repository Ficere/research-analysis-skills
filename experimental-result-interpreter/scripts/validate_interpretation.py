#!/usr/bin/env python3
"""Gate for interpretation.json: five-section completeness + numeric grounding.

Checks (hard failures unless marked warning):
  * case_id matches the discovered case; status in ok/partial/failed
  * five sections present and non-empty; six-element coverage present
  * every fact_ref exists in work/facts.json
  * every numeric token in a statement is grounded in a referenced fact value,
    a fact n, or an explicit `unsourced_numbers` entry with a reason
  * anomalies carry object / dimension / rule / threshold / fact_refs
  * causes are ranked, have supporting + counter evidence and a testable
    prediction; causal claims require controlled-contrast evidence
  * verification steps are executable (concrete file/field + decision rule)
  * next experiments have change / rationale / expected / control
  * limitations and sources are present

Usage: python3 validate_interpretation.py [--work /app/work] [--file <interpretation.json>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, to_number, write_json  # noqa: E402

SECTIONS = ["trends", "anomalies", "causes", "verification", "next_experiments"]
COVERAGE_KEYS = ["hypothesis_variables", "controls", "equipment_materials", "time_cost", "parameter_range", "risk_anomaly"]
DIRECTIONS = {"increasing", "decreasing", "flat", "no monotonic trend", "mixed", "plateau"}
CONF = {"high", "moderate", "low"}
STATUSES = {"ok", "partial", "failed"}
COV_STATUS = {"covered", "gap", "unknown", "not_applicable"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9_\-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
FACT_ID_RE = re.compile(r"\bF-\d{4,}\b")
CAUSAL_RE = re.compile(r"\b(causes?|caused|due to|because of|leads? to|results? in|drives?|induced|attributable to)\b", re.I)


def numeric_tokens(text):
    out = []
    for m in NUM_RE.finditer(str(text)):
        tok = m.group(0)
        # skip fact ids / dates / citation years are handled by caller
        out.append(tok)
    return out


def number_matches(tok, values):
    s = tok.lstrip("+")
    try:
        n = float(s)
    except ValueError:
        return False
    dec = len(s.split(".")[1]) if "." in s else 0
    if "e" in s.lower():
        dec = None
    for v in values:
        if isinstance(v, bool) or v is None:
            continue
        try:
            v = float(v)
        except Exception:
            continue
        if dec is None:
            if abs(v - n) <= 1e-9 * max(1.0, abs(n)):
                return True
        else:
            if abs(round(v, dec) - n) <= 10 ** (-dec) * 1e-6 + 1e-12:
                return True
            # percentage form: fact stored as fraction, statement uses percent
            if abs(round(v * 100, dec) - n) <= 10 ** (-dec) * 1e-6 + 1e-12:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--file", default="")
    a = ap.parse_args()
    work = Path(a.work)
    inv = read_json(work / "inventory.json", default={})
    facts_doc = read_json(work / "facts.json", default={"facts": []})
    facts = facts_doc.get("facts", [])
    by_id = {f["fact_id"]: f for f in facts}
    all_values = []
    for f in facts:
        if f.get("value") is not None:
            all_values.append(f["value"])
        if f.get("n") is not None:
            all_values.append(f["n"])
        for key in ("change_pct", "spearman_rho", "ols_r2", "intercept", "r2", "resid_sd", "lod", "median_slope", "slope_sd", "first", "last", "before", "after", "delta", "d"):
            if f.get(key) is not None:
                all_values.append(f[key])
        for g in f.get("groups", []) or []:
            for k in ("mean", "sd", "median", "cv", "min", "max", "n"):
                if g.get(k) is not None:
                    all_values.append(g[k])
    path = Path(a.file) if a.file else work / "interpretation.json"
    interp = read_json(path, default=None)
    errors, warnings = [], []
    if interp is None:
        errors.append(f"missing or invalid interpretation file: {path}")
        report = {"ok": False, "errors": errors, "warnings": warnings}
        write_json(work / "validation.json", report)
        print("VALIDATION FAIL:", len(errors), "errors")
        for e in errors[:20]:
            print(" -", e)
        return 1

    case_id = str(interp.get("case_id", ""))
    if not case_id:
        errors.append("interpretation.case_id missing")
    elif inv.get("case_id") and case_id != inv["case_id"]:
        errors.append(f"case_id mismatch: interpretation={case_id} inventory={inv['case_id']}")
    status = interp.get("status")
    if status not in STATUSES:
        errors.append(f"status must be one of {sorted(STATUSES)}, got {status!r}")
    if not str(interp.get("summary", "")).strip():
        errors.append("summary is empty")

    def check_numbers(text, refs, where, unsourced=None, extra_text=""):
        allowed_unsourced = {}
        for u in unsourced or []:
            if isinstance(u, dict) and u.get("value") is not None and str(u.get("reason", "")).strip():
                allowed_unsourced[str(u["value"])] = u["reason"]
            else:
                errors.append(f"{where}: unsourced_numbers entry needs value + reason")
        vals = []
        for r in refs or []:
            f = by_id.get(r)
            if not f:
                errors.append(f"{where}: unknown fact_ref {r}")
                continue
            if f.get("value") is not None:
                vals.append(f["value"])
            if f.get("n") is not None:
                vals.append(f["n"])
            for key in ("change_pct", "spearman_rho", "ols_r2", "intercept", "r2", "resid_sd", "lod", "median_slope", "slope_sd", "first", "last", "before", "after", "delta", "d"):
                if f.get(key) is not None:
                    vals.append(f[key])
            for g in f.get("groups", []) or []:
                for k in ("mean", "sd", "median", "n"):
                    if g.get(k) is not None:
                        vals.append(g[k])
        # remove fact ids from text before scanning numbers
        cleaned = FACT_ID_RE.sub(" ", str(text))
        extra_vals = []
        for tok in numeric_tokens(extra_text):
            try:
                extra_vals.append(float(tok))
            except ValueError:
                pass
        vals = vals + extra_vals
        for tok in numeric_tokens(cleaned):
            if tok in allowed_unsourced:
                continue
            if number_matches(tok, vals):
                continue
            if number_matches(tok, all_values):
                warnings.append(f"{where}: number {tok} matches a fact value but not the referenced facts — cite the fact id")
                continue
            errors.append(f"{where}: number {tok} is not grounded in referenced facts and has no unsourced_numbers reason")

    # ---- sections
    for sec in SECTIONS:
        items = interp.get(sec)
        if not isinstance(items, list) or not items:
            errors.append(f"section '{sec}' missing or empty")
            continue
        if status == "failed":
            continue
        seen_ids = set()
        for i, it in enumerate(items):
            where = f"{sec}[{i}]"
            if not isinstance(it, dict):
                errors.append(f"{where}: must be an object")
                continue
            sid = it.get("id") or it.get(f"{sec[:-1]}_id") or it.get("step_id")
            if sid:
                if sid in seen_ids:
                    errors.append(f"{where}: duplicate id {sid}")
                seen_ids.add(sid)
            stmt = it.get("statement") or it.get("action") or it.get("change") or ""
            if not str(stmt).strip():
                errors.append(f"{where}: empty statement/action/change")
            refs = it.get("fact_refs") or it.get("supporting_evidence") or []
            refs = [r for r in refs if isinstance(r, str)]
            if sec == "causes":
                if not refs:
                    errors.append(f"{where}: supporting_evidence must cite fact ids")
            elif sec in ("trends", "anomalies", "verification", "next_experiments"):
                if not refs and status == "ok":
                    errors.append(f"{where}: fact_refs empty — every entry must point at computed facts")
            extra_text = ""
            if sec == "anomalies":
                extra_text = " ".join(str(it.get(k, "")) for k in ("threshold", "observed", "deviation", "rule"))
            elif sec == "trends" and isinstance(it.get("basis"), dict):
                extra_text = str(it["basis"].get("range", ""))
            elif sec == "verification":
                extra_text = " ".join(str(it.get(k, "")) for k in ("expected", "decision_rule"))
            check_numbers(it.get("statement", ""), refs, where, it.get("unsourced_numbers"), extra_text)
            if sec == "trends":
                if it.get("direction") and it["direction"] not in DIRECTIONS:
                    errors.append(f"{where}: direction {it['direction']!r} not in {sorted(DIRECTIONS)}")
                if not isinstance(it.get("basis"), dict) or not str(it["basis"].get("method", "")).strip() or not str(it["basis"].get("range", "")).strip():
                    errors.append(f"{where}: basis.range and basis.method are required")
                if it.get("confidence") and it["confidence"] not in CONF:
                    errors.append(f"{where}: confidence must be in {sorted(CONF)}")
            if sec == "anomalies":
                if not str(it.get("object", "")).strip():
                    errors.append(f"{where}: object (which sample/batch/channel/row) is required")
                if it.get("dimension") not in {"row", "point", "series", "group", "batch", "channel", "sample", "well", "plate", "timepoint", "trace"}:
                    errors.append(f"{where}: dimension must name the axis of the anomaly (row/point/series/group/batch/channel/sample/well/plate/timepoint/trace)")
                if not str(it.get("rule", "")).strip() or not str(it.get("threshold", "")).strip():
                    errors.append(f"{where}: rule and threshold are required")
                if it.get("confidence") and it["confidence"] not in CONF:
                    errors.append(f"{where}: confidence must be in {sorted(CONF)}")
            if sec == "causes":
                if not isinstance(it.get("rank"), int):
                    errors.append(f"{where}: rank (integer, 1 = strongest) is required")
                ce = it.get("counter_evidence")
                if not isinstance(ce, list) or not ce:
                    errors.append(f"{where}: counter_evidence (list, at least one exclusion/limitation) is required")
                if not str(it.get("testable_prediction", "")).strip():
                    errors.append(f"{where}: testable_prediction is required")
                if it.get("confidence") not in CONF:
                    errors.append(f"{where}: confidence must be in {sorted(CONF)}")
                claim = str(it.get("statement", ""))
                causal = bool(CAUSAL_RE.search(claim)) or bool(it.get("is_causal_claim"))
                if causal:
                    has_control = any(by_id.get(r, {}).get("type") in ("control", "calibration", "change_point") for r in refs)
                    if not has_control:
                        errors.append(f"{where}: causal wording requires controlled-contrast or calibration/change-point evidence; rephrase as association or add control evidence")
                    if not str(it.get("confounders", "")).strip() and not (isinstance(it.get("confounders"), list) and it.get("confounders")):
                        errors.append(f"{where}: causal wording requires confounders")
            if sec == "verification":
                if not str(it.get("file_or_field", "")).strip():
                    errors.append(f"{where}: file_or_field (concrete file / sheet / field / log) is required")
                if not str(it.get("expected", "")).strip():
                    errors.append(f"{where}: expected result/observation is required")
                if not str(it.get("decision_rule", "")).strip():
                    errors.append(f"{where}: decision_rule (what passes/fails and next action) is required")
            if sec == "next_experiments":
                for k in ("change", "rationale", "expected", "control"):
                    if not str(it.get(k, "")).strip():
                        errors.append(f"{where}: '{k}' is required (change / rationale / expected / control)")
                if it.get("confidence") and it["confidence"] not in CONF:
                    errors.append(f"{where}: confidence must be in {sorted(CONF)}")

    # ---- six-element coverage
    cov = interp.get("coverage")
    if not isinstance(cov, dict):
        errors.append("coverage (six elements) missing")
    else:
        for k in COVERAGE_KEYS:
            v = cov.get(k)
            if isinstance(v, str):
                if not v.strip():
                    errors.append(f"coverage.{k} is empty")
                continue
            if not isinstance(v, dict):
                errors.append(f"coverage.{k} missing (string or {{status, evidence, fact_refs}})")
                continue
            if v.get("status") not in COV_STATUS:
                errors.append(f"coverage.{k}.status must be in {sorted(COV_STATUS)}")
            if not str(v.get("evidence", "")).strip():
                errors.append(f"coverage.{k}.evidence is required")
            for r in v.get("fact_refs", []) or []:
                if r not in by_id:
                    errors.append(f"coverage.{k}: unknown fact_ref {r}")
        # core scientific elements should not silently be 'unknown'
        for k in ("hypothesis_variables", "controls", "risk_anomaly"):
            v = cov.get(k)
            if isinstance(v, dict) and v.get("status") == "unknown":
                warnings.append(f"coverage.{k} is 'unknown' — say explicitly what is missing in the input")

    # ---- honesty
    lims = interp.get("limitations")
    if not isinstance(lims, list) or not lims:
        errors.append("limitations must be a non-empty list")
    srcs = interp.get("sources")
    if not isinstance(srcs, list) or not srcs:
        errors.append("sources must be a non-empty list")

    # ---- contradiction hints
    if any(f.get("type") == "error" for f in facts):
        warnings.append("some tables failed to parse — limitations must state which inputs were not analysed")

    report = {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": {s: len(interp.get(s) or []) if isinstance(interp.get(s), list) else 0 for s in SECTIONS},
        "facts_available": len(facts),
        "case_id": case_id,
    }
    write_json(work / "validation.json", report)
    print(f"VALIDATION {'PASS' if not errors else 'FAIL'}: {len(errors)} errors, {len(warnings)} warnings; sections={report['counts']}")
    for e in errors[:25]:
        print(" -", e)
    for w in warnings[:10]:
        print(" ~", w)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
