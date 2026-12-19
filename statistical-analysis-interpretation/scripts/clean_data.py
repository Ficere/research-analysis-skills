#!/usr/bin/env python3
"""clean_data.py — data-quality checks and the analysis row set (no silent edits).

Checks: exact duplicate rows, key duplicates, missing values, type coercion errors, out-of-range or
disallowed categorical values, outliers (IQR and modified z/MAD), unit notes. Rules applied:
  * exact duplicate rows are removed by default (plan.flags.dedup=true) and logged; key duplicates are
    flagged but kept (the correct row cannot be chosen automatically);
  * missing values are NOT imputed and NOT filled with 0; analyses use available cases and report n;
  * outliers are flagged (not deleted) unless plan.flags.exclude_outliers=true, in which case rows that
    are IQR outliers in any analysis outcome are excluded and logged.
Writes work/cleaning.json.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    dataset = S.read_json(w / "dataset.json") or {}
    plan = S.read_json(w / "analysis_plan.json") or {}
    summary = S.read_json(w / "case_summary.json") or {}
    rows = sorted(dataset.get("rows") or [], key=lambda r: r.get("_row", 0))
    cols = dataset.get("columns") or []
    colnames = [c["name"] for c in cols]
    warnings = []
    if not rows:
        cleaning = {
            "schema": "statistical-cleaning-log/1.0", "case_id": dataset.get("case_id") or "",
            "n_rows_raw": 0, "n_rows_after_exact_dedup": 0, "n_rows_analysis": 0,
            "analysis_rows": [],
            "exact_duplicates": {"count_rows": 0, "rows": [], "action": "removed (kept first occurrence)",
                                 "columns_compared": colnames},
            "key_duplicates": {"key_column": None, "n_duplicate_rows": 0, "duplicate_values": []},
            "missing": {"per_column": {}, "complete_rows": 0, "rows_with_missing": 0, "total_cells": 0,
                        "missing_cells": 0},
            "high_missing_columns": [], "coercion_errors": {"total": 0, "per_column": {}},
            "out_of_range": [], "outliers": {}, "outlier_action": "no rows", "excluded_outlier_rows": [],
            "unit_notes": {"unit_note_count": 0, "examples": [], "units": {}},
            "rules_applied": ["no rows in dataset: cleaning skipped"],
            "flags": [], "warnings": ["dataset has no rows"],
            "gaps": ["dataset has no rows: no statistics can be computed"],
        }
        S.write_json(w / "cleaning.json", cleaning)
        print("CLEAN rows_raw=0 rows_analysis=0 warnings=no_rows")
        return 0

    # ---- exact duplicate rows (typed values)
    seen = {}
    exact_dup_rows = []
    for r in rows:
        key = tuple(str(r.get(c)) for c in colnames)
        if key in seen:
            exact_dup_rows.append(r["_row"])
        else:
            seen[key] = r["_row"]
    dedup = bool((plan.get("flags") or {}).get("dedup", True))
    removed = set(exact_dup_rows) if dedup else set()
    kept_rows = [r for r in rows if r["_row"] not in removed]

    # ---- key duplicates
    key_col = None
    hints = summary.get("analysis_hints") or {}
    for k in ("id_column", "key", "subject_id", "participant_id", "sample_id"):
        if isinstance(hints.get(k), str) and hints[k] in colnames:
            key_col = hints[k]
            break
    if key_col is None:
        for k in ("id_column", "key"):
            if isinstance(plan.get(k), str) and plan[k] in colnames:
                key_col = plan[k]
    key_dup = {"key_column": key_col, "n_duplicate_rows": 0, "duplicate_values": []}
    if key_col:
        vals = [r.get(key_col) for r in rows if r.get(key_col) is not None]
        cnt = Counter(vals)
        dups = {k: v for k, v in cnt.items() if v > 1}
        key_dup = {"key_column": key_col, "n_duplicate_rows": sum(dups.values()),
                   "duplicate_values": [{"value": str(k), "n": v} for k, v in sorted(dups.items(), key=lambda kv: str(kv[0]))[:20]]}
        if dups:
            warnings.append("key column %s has duplicate values (kept; manual review needed)" % key_col)
    else:
        # auto-detect an id-like column with duplicates
        for c in cols:
            if c.get("role") == "id" or c["name"].lower() in ("id", "record_id", "sample_id"):
                vals = [r.get(c["name"]) for r in rows if r.get(c["name"]) is not None]
                cnt = Counter(vals)
                dups = {k: v for k, v in cnt.items() if v > 1}
                if dups:
                    key_dup = {"key_column": c["name"], "n_duplicate_rows": sum(dups.values()),
                               "duplicate_values": [{"value": str(k), "n": v} for k, v in list(dups.items())[:20]]}
                    warnings.append("id-like column %s has duplicate values (kept; manual review needed)" % c["name"])
                    break

    # ---- missing values on kept rows
    missing = {"per_column": {}, "complete_rows": 0, "rows_with_missing": 0, "total_cells": 0,
               "missing_cells": 0}
    analysis_cols = [c["name"] for c in cols if c["dtype"] in ("numeric", "categorical", "date")
                     and not c.get("excluded_from_analysis")]
    for c in cols:
        col = c["name"]
        n_miss = sum(1 for r in kept_rows if r.get(col) is None)
        missing["per_column"][col] = {"missing": n_miss, "pct": round(100.0 * n_miss / len(kept_rows), 2),
                                      "dtype": c["dtype"], "role": c["role"]}
    for r in kept_rows:
        cells = [r.get(c) for c in analysis_cols]
        n_m = sum(1 for v in cells if v is None)
        missing["total_cells"] += len(cells)
        missing["missing_cells"] += n_m
        if n_m == 0:
            missing["complete_rows"] += 1
        else:
            missing["rows_with_missing"] += 1
    high_missing = [c for c, v in missing["per_column"].items() if v["pct"] > 50 and v["dtype"] != "empty"]
    if high_missing:
        warnings.append("columns with >50% missing: " + ", ".join(high_missing))

    # ---- coercion errors
    coercion = {}
    for e in dataset.get("coercion_errors") or []:
        coercion.setdefault(e["column"], {"count": 0, "examples": []})
        coercion[e["column"]]["count"] += 1
        if len(coercion[e["column"]]["examples"]) < 5:
            coercion[e["column"]]["examples"].append({"row": e["row"], "raw": e["raw"], "error": e["error"]})
    if coercion:
        warnings.append("numeric coercion errors in: " + ", ".join(coercion.keys()) + " (treated as missing)")

    # ---- out-of-range / disallowed values
    out_of_range = []
    for c in cols:
        col = c["name"]
        if c.get("excluded_from_analysis"):
            continue
        rng = c.get("range")
        if c["dtype"] == "numeric" and rng:
            lo = hi = None
            if isinstance(rng, (list, tuple)) and len(rng) == 2:
                lo, hi = rng
            elif isinstance(rng, dict):
                lo, hi = rng.get("min"), rng.get("max")
            elif isinstance(rng, str) and "-" in rng:
                parts = rng.split("-")
                try:
                    lo, hi = float(parts[0]), float(parts[1])
                except Exception:
                    lo = hi = None
            if lo is not None or hi is not None:
                bad = [r["_row"] for r in kept_rows if r.get(col) is not None and (
                    (lo is not None and r[col] < lo) or (hi is not None and r[col] > hi))]
                if bad:
                    out_of_range.append({"column": col, "rule": "range %s-%s" % (lo, hi), "n": len(bad),
                                         "rows": bad[:20]})
        allowed = c.get("allowed_values")
        if c["dtype"] == "categorical" and isinstance(allowed, list) and allowed:
            allowed_s = {str(x) for x in allowed}
            bad = [r["_row"] for r in kept_rows if r.get(col) is not None and str(r[col]) not in allowed_s]
            if bad:
                out_of_range.append({"column": col, "rule": "allowed_values", "n": len(bad), "rows": bad[:20],
                                     "values": [str(r.get(col)) for r in kept_rows if r["_row"] in bad][:10]})

    # ---- outliers (IQR + modified z)
    outliers = {}
    numeric_analysis = [c["name"] for c in cols if c["dtype"] == "numeric" and not c.get("excluded_from_analysis")]
    for col in numeric_analysis:
        vals = [(r["_row"], r[col]) for r in kept_rows if r.get(col) is not None]
        xs = [v for _, v in vals]
        iqr = S.outliers_iqr(xs)
        madres = S.outliers_mad(xs)
        outliers[col] = {
            "n": len(xs), "iqr": {"low": iqr["low"], "high": iqr["high"], "n": iqr["n"],
                                  "rows": [vals[i][0] for i in iqr["indices"]],
                                  "values": [vals[i][1] for i in iqr["indices"]]},
            "modified_z": {"n": madres["n"], "rows": [vals[i][0] for i in madres["indices"]],
                           "values": [vals[i][1] for i in madres["indices"]], "threshold": 3.5},
        }

    # ---- optional outlier exclusion (only analysis outcomes)
    analysis_rows = [r["_row"] for r in kept_rows]
    excluded_outlier_rows = []
    if (plan.get("flags") or {}).get("exclude_outliers"):
        outcome_cols = set()
        for an in plan.get("analyses") or []:
            for k in ("outcome", "y", "x"):
                if isinstance(an.get(k), str) and an[k] in outliers:
                    outcome_cols.add(an[k])
        bad = set()
        for col in outcome_cols:
            bad.update(outliers[col]["iqr"]["rows"])
        excluded_outlier_rows = sorted(bad)
        analysis_rows = [r for r in analysis_rows if r not in bad]

    # ---- unit notes
    unit_notes = dataset.get("unit_notes") or []
    units = {c["name"]: c.get("unit", "") for c in cols if c.get("unit")}
    if units:
        warnings.append("units from data dictionary: " + ", ".join("%s=%s" % kv for kv in units.items()))

    flags = []
    if exact_dup_rows:
        flags.append("exact_duplicates_" + ("removed" if dedup else "kept"))
    if key_dup.get("n_duplicate_rows"):
        flags.append("key_duplicates_kept")
    if high_missing:
        flags.append("high_missing_columns")
    if coercion:
        flags.append("coercion_errors_as_missing")
    if out_of_range:
        flags.append("out_of_range_values")
    if excluded_outlier_rows:
        flags.append("outliers_excluded_by_plan")
    elif any(v["iqr"]["n"] or v["modified_z"]["n"] for v in outliers.values()):
        flags.append("outliers_flagged_not_removed")

    cleaning = {
        "schema": "statistical-cleaning-log/1.0", "case_id": dataset.get("case_id") or "",
        "n_rows_raw": len(rows), "n_rows_after_exact_dedup": len(kept_rows),
        "n_rows_analysis": len(analysis_rows),
        "exact_duplicates": {"count_rows": len(exact_dup_rows), "rows": exact_dup_rows[:50],
                             "action": "removed (kept first occurrence)" if dedup else "kept (dedup disabled by plan)",
                             "columns_compared": colnames},
        "key_duplicates": key_dup,
        "missing": missing, "high_missing_columns": high_missing,
        "coercion_errors": {"total": sum(v["count"] for v in coercion.values()), "per_column": coercion,
                            "action": "treated as missing; no row silently edited"},
        "out_of_range": out_of_range,
        "outliers": outliers,
        "outlier_action": ("excluded rows in analysis outcomes per plan" if excluded_outlier_rows
                           else "flagged only (not removed); analyses use all kept rows"),
        "excluded_outlier_rows": excluded_outlier_rows[:50],
        "unit_notes": {"unit_note_count": len(unit_notes), "examples": unit_notes[:10], "units": units},
        "analysis_rows": analysis_rows,
        "rules_applied": [
            "exact duplicate rows " + ("removed (first occurrence kept)" if dedup else "kept (dedup disabled)"),
            "missing values are not imputed and never treated as zero; available-case analysis per test",
            "outliers detected with IQR (Q1-1.5*IQR, Q3+1.5*IQR) and modified z-score (MAD, |0.6745*(x-median)/MAD|>3.5)",
            "outliers are flagged, not removed, unless plan.flags.exclude_outliers=true",
            "numeric cells that fail parsing are coerced to missing and counted as coercion errors",
        ],
        "flags": flags, "warnings": warnings,
        "gaps": [
            "missingness mechanism (MCAR/MAR/MNAR) cannot be verified from the data alone",
            "duplicate rows are detected structurally; whether they are true repeats cannot be confirmed",
            "outliers are statistical flags, not verified data-entry errors",
        ],
    }
    S.write_json(w / "cleaning.json", cleaning)
    dup = cleaning["exact_duplicates"]["count_rows"]
    print("CLEAN rows_raw=%d exact_duplicates=%d rows_after_dedup=%d rows_analysis=%d missing_cells=%d "
          "coercion_errors=%d out_of_range=%d outlier_flags=%d warnings=%d" % (
              len(rows), dup, len(kept_rows), len(analysis_rows), missing["missing_cells"],
              cleaning["coercion_errors"]["total"], len(out_of_range),
              sum(v["iqr"]["n"] for v in outliers.values()), len(warnings)))
    for wmsg in warnings[:6]:
        print("  CLEAN_WARN " + wmsg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
