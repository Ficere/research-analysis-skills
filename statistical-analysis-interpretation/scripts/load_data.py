#!/usr/bin/env python3
"""load_data.py — load the primary tabular dataset from /input and write work/dataset.json.

Supports CSV/TSV/JSON/JSONL and SQLite databases (all user tables, or an explicit SQL query).
Chooses the primary dataset from case hints, question keywords, or the largest table. Every column
gets an inferred dtype/role, the data dictionary is merged (description, unit, missing codes,
allowed values, range), and every cell is typed; non-numeric values in numeric columns are counted
as coercion errors and treated as missing (never silently turned into 0).

Outputs: work/dataset.json, work/schema.json
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

ID_NAME_RE = re.compile(r"^(id|index|idx|no|row|rowid|record|record_id|sample_id|sample|uid|uuid|key)$", re.I)


def norm_dict(dictionary):
    out = {}
    if isinstance(dictionary, list):
        for it in dictionary:
            if isinstance(it, dict):
                name = it.get("name") or it.get("column") or it.get("variable") or it.get("field")
                if name:
                    out[str(name)] = {k: v for k, v in it.items() if k not in ("name", "column", "variable", "field")}
            elif isinstance(it, str):
                out[it] = {}
    elif isinstance(dictionary, dict):
        for k, v in dictionary.items():
            if isinstance(v, dict):
                out[str(k)] = v
            elif isinstance(v, str):
                out[str(k)] = {"description": v}
    return out


def dict_get(entry, keys, default=None):
    if not isinstance(entry, dict):
        return default
    for k in keys:
        if k in entry and entry[k] not in (None, ""):
            return entry[k]
    return default


def infer_role(name, dtype, values, n_rows):
    low = name.lower()
    if ID_NAME_RE.match(low) or low.endswith("_id") or low.endswith(" id") or low in ("unnamed: 0",):
        if dtype == "numeric":
            return "id"
    nonmissing = [v for v in values if v is not None]
    if dtype == "numeric" and n_rows > 20 and len(nonmissing) == len(set(nonmissing)):
        if all(float(v).is_integer() for v in nonmissing[:50]) and max(nonmissing) <= n_rows * 2:
            return "id"
    if dtype == "empty":
        return "empty"
    return "analysis"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    summary = S.read_json(work / "case_summary.json") or {}
    hints = summary.get("analysis_hints") or {}
    dictionary = norm_dict(summary.get("data_dictionary"))

    # ---- discover tables
    candidates = []
    sqlite_files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or any(part in (".git", "node_modules", "__pycache__") for part in p.parts):
            continue
        ext = p.suffix.lower()
        rel = str(p.relative_to(inp))
        if ext in (".csv", ".tsv"):
            try:
                t = S.read_table(p)
                candidates.append({"file": rel, "kind": "file", "table": None, "path": str(p),
                                   "columns": t["columns"], "rows": t["rows"], "n_rows": len(t["rows"])})
            except Exception as ex:  # noqa: BLE001
                print("LOAD_WARN could not read %s: %s" % (rel, str(ex)[:120]))
        elif ext in (".json",):
            try:
                t = S.read_table(p)
                if t["columns"] and t["rows"]:
                    candidates.append({"file": rel, "kind": "json", "table": None, "path": str(p),
                                       "columns": t["columns"], "rows": t["rows"], "n_rows": len(t["rows"])})
            except Exception:
                pass
        elif ext in (".db", ".sqlite", ".sqlite3"):
            sqlite_files.append({"file": rel, "path": str(p)})
            try:
                info = S.read_sqlite(p)
                for tname, t in info["tables"].items():
                    if t["columns"]:
                        candidates.append({"file": rel, "kind": "sqlite", "table": tname, "path": str(p),
                                           "columns": t["columns"], "rows": t["rows"], "n_rows": len(t["rows"])})
            except Exception as ex:  # noqa: BLE001
                print("LOAD_WARN could not read sqlite %s: %s" % (rel, str(ex)[:120]))

    primary = None
    source_sql = ""
    # 1) explicit SQL query on a sqlite file
    if hints.get("sql") and sqlite_files:
        dbf = None
        want = str(hints.get("data_file") or hints.get("dataset") or hints.get("table") or "")
        for sf in sqlite_files:
            if not want or want in sf["file"] or Path(sf["file"]).stem == want:
                dbf = sf
                break
        dbf = dbf or sqlite_files[0]
        try:
            con = sqlite3.connect("file:" + dbf["path"] + "?mode=ro", uri=True)
            cur = con.cursor()
            cur.execute(str(hints["sql"]))
            cols = [d[0] for d in cur.description or []]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            con.close()
            primary = {"file": dbf["file"], "kind": "sqlite", "table": "sql", "path": dbf["path"],
                       "columns": cols, "rows": rows, "n_rows": len(rows)}
            source_sql = str(hints["sql"])
        except Exception as ex:  # noqa: BLE001
            print("LOAD_WARN sql hint failed: %s" % str(ex)[:120])
    # 2) hint by name (table / dataset / data_file / csv)
    if primary is None:
        for key in ("table", "dataset", "data_file", "datafile", "csv", "primary_dataset"):
            want = hints.get(key)
            if not isinstance(want, str) or not want.strip():
                continue
            w = want.strip().lower()
            for c in candidates:
                names = [(c["table"] or "").lower(), Path(c["file"]).name.lower(), Path(c["file"]).stem.lower(),
                         c["file"].lower()]
                if w in names or any(w == x or w in x for x in names if x):
                    primary = c
                    break
            if primary is not None:
                break
    # 3) question keyword match on table/file names
    if primary is None:
        q = (summary.get("question") or "").lower()
        best = None
        for c in candidates:
            names = [(c["table"] or ""), Path(c["file"]).stem]
            score = sum(1 for n in names if n and n.lower() in q)
            if score and (best is None or score > best[0]):
                best = (score, c)
        if best:
            primary = best[1]
    # 4) the only / largest table
    if primary is None and candidates:
        primary = max(candidates, key=lambda c: c["n_rows"])
    if primary is None:
        S.write_json(work / "dataset.json", {"error": "no tabular data found in /input",
                                             "available_tables": [], "columns": [], "rows": [],
                                             "case_id": summary.get("case_id") or "unknown"})
        S.write_json(work / "schema.json", {"error": "no tabular data found", "columns": []})
        print("LOAD_ERROR no tabular data found in /input")
        return 0

    columns = primary["columns"]
    raw_rows = primary["rows"]
    n_rows = len(raw_rows)

    # ---- per-column inference
    col_info = []
    for ci, col in enumerate(columns):
        raw_vals = [r.get(col) for r in raw_rows]
        dtype = S.infer_dtype(raw_vals)
        d = dictionary.get(col, {}) if isinstance(dictionary, dict) else {}
        dict_dtype = str(dict_get(d, ("type", "dtype", "data_type", "kind"), "")).lower()
        if dict_dtype:
            if any(w in dict_dtype for w in ("num", "float", "int", "continuous", "real")):
                dtype = "numeric"
            elif any(w in dict_dtype for w in ("cat", "nominal", "ordinal", "factor", "string", "text")):
                dtype = "categorical"
            elif "date" in dict_dtype or "time" in dict_dtype:
                dtype = "date"
        role = infer_role(col, dtype, raw_vals, n_rows)
        missing_codes = dict_get(d, ("missing_codes", "missing", "na_codes"), [])
        if isinstance(missing_codes, (str, int)):
            missing_codes = [missing_codes]
        col_info.append({
            "name": col, "dtype": dtype, "role": role,
            "unit": dict_get(d, ("unit", "units", "measurement_unit"), "") or "",
            "description": dict_get(d, ("description", "desc", "label", "meaning", "definition"), "") or "",
            "missing_codes": list(missing_codes or []),
            "allowed_values": dict_get(d, ("allowed_values", "values", "levels", "categories"), None),
            "range": dict_get(d, ("range", "valid_range", "min_max", "bounds"), None),
        })

    # ---- type cells + coercion errors
    typed_rows = []
    errors = []
    unit_notes = []
    for ri, raw in enumerate(raw_rows):
        row = {"_row": ri}
        for info in col_info:
            col, dtype = info["name"], info["dtype"]
            v = raw.get(col)
            if isinstance(v, str) and v.strip().lower() in {str(m).strip().lower() for m in info["missing_codes"]}:
                v = None
            if dtype == "numeric":
                val, err = S.parse_value(v, "numeric")
                if err and err.startswith("stripped_unit"):
                    unit_notes.append({"row": ri, "column": col, "raw": str(v)[:60], "note": err})
                elif err:
                    errors.append({"row": ri, "column": col, "raw": str(v)[:60], "error": err})
                row[col] = val
            elif dtype == "categorical" or dtype == "date":
                if v is None:
                    row[col] = None
                else:
                    s = str(v).strip()
                    row[col] = s if s else None
            else:
                row[col] = v
        typed_rows.append(row)

    for info in col_info:
        col = info["name"]
        vals = [r[col] for r in typed_rows]
        nonmissing = [v for v in vals if v is not None]
        info["n_missing"] = len(vals) - len(nonmissing)
        info["missing_pct"] = round(100.0 * info["n_missing"] / max(1, len(vals)), 2)
        info["n_unique"] = len(set(nonmissing)) if info["dtype"] != "numeric" else len(set(nonmissing))
        info["excluded_from_analysis"] = info["role"] in ("id", "empty")
        if info["dtype"] == "categorical":
            counts = Counter(nonmissing)
            info["levels"] = [{"value": k, "n": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0])))[:20]]
            if not info["allowed_values"] and len(counts) <= 12:
                info["allowed_values"] = [k for k, _ in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0])))]
        if info["dtype"] == "numeric" and nonmissing:
            info["min"] = min(nonmissing)
            info["max"] = max(nonmissing)

    dataset = {
        "case_id": summary.get("case_id") or "unknown",
        "question": summary.get("question") or "",
        "source": {"file": primary["file"], "kind": primary["kind"], "table": primary["table"],
                   "sha256": S.sha256_file(primary["path"]) if primary.get("path") else "",
                   "sql": source_sql},
        "n_rows_raw": n_rows, "columns": col_info,
        "rows": typed_rows,
        "dictionary": {k: v for k, v in dictionary.items() if k in columns} if isinstance(dictionary, dict) else {},
        "dictionary_unmatched": [k for k in (dictionary or {}) if k not in columns],
        "coercion_errors": errors,
        "unit_notes": unit_notes[:100],
        "available_tables": [{"file": c["file"], "kind": c["kind"], "table": c["table"], "n_rows": c["n_rows"],
                              "columns": c["columns"][:30]} for c in candidates],
    }
    S.write_json(work / "dataset.json", dataset)
    S.write_json(work / "schema.json", {"case_id": dataset["case_id"], "source": dataset["source"],
                                        "n_rows_raw": n_rows, "columns": col_info,
                                        "coercion_errors": len(errors),
                                        "unit_notes": len(unit_notes),
                                        "available_tables": dataset["available_tables"]})
    n_num = sum(1 for c in col_info if c["dtype"] == "numeric" and not c["excluded_from_analysis"])
    n_cat = sum(1 for c in col_info if c["dtype"] == "categorical" and not c["excluded_from_analysis"])
    print("LOAD dataset=%s kind=%s table=%s rows=%d cols=%d numeric=%d categorical=%d coercion_errors=%d" % (
        primary["file"], primary["kind"], primary["table"] or "-", n_rows, len(col_info), n_num, n_cat, len(errors)))
    for c in col_info:
        print("  col=%s dtype=%s role=%s missing=%d%s" % (
            c["name"], c["dtype"], c["role"], c["n_missing"],
            (" unit=" + c["unit"]) if c["unit"] else ""))
    if n_rows == 0:
        print("LOAD_WARN dataset has zero rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
