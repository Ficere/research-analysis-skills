#!/usr/bin/env python3
"""Extract every tabular dataset from the case into normalized JSON tables.

Sources: CSV/TSV/pipe-delimited text, XLSX (all sheets), MAT numeric matrices,
JSON list-of-records / dict-of-lists. Every table keeps original row numbers,
sheet name and header so a cell can be located as `<file>#<sheet>!<col><row>`.

Writes <work>/tables.json (index), <work>/tables/<id>.json, <work>/metrics.json
(scalar/label metrics found in JSON files, e.g. experiment result summaries).

Usage: python3 extract_tables.py [--input /input] [--work /app/work]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import (  # noqa: E402
    flatten_numbers, read_csv_rows, read_json, read_mat_numeric, read_text_any,
    read_xlsx, slugify, to_number, walk_files, write_json,
)

MAX_TABLES = 120
TABLE_EXT = {".csv", ".tsv", ".xlsx", ".xls", ".dat"}
JSON_EXT = {".json", ".jsonl"}


def looks_tabular_text(path):
    try:
        txt = read_text_any(path, 4000)
    except Exception:
        return False
    if not txt.strip():
        return False
    lines = [l for l in txt.splitlines() if l.strip()]
    if len(lines) < 2:
        return False
    for d in [",", "\t", ";", "|"]:
        counts = [l.count(d) for l in lines[:20]]
        if min(counts) >= 2 and max(counts) - min(counts) <= 2:
            return True
    return bool(re.match(r"^\s*\S+\s+\S+", lines[0]) and re.match(r"^\s*-?\d", lines[1]))


def add_table(index, tid, file, sheet, header, rows, work, row_numbers=None, notes=""):
    width = len(header)
    cols = []
    for j, h in enumerate(header):
        vals = []
        for r in rows:
            v = r["values"][j] if isinstance(r, dict) else (r[j] if j < len(r) else "")
            vals.append(v)
        nums = [to_number(v) for v in vals]
        n_num = sum(1 for x in nums if x is not None)
        cols.append({
            "name": h or f"col{j+1}",
            "index": j,
            "numeric_ratio": round(n_num / max(1, len(vals)), 3),
            "n_missing": sum(1 for v in vals if str(v).strip() == ""),
        })
    rec = {
        "id": tid,
        "file": file,
        "sheet": sheet,
        "header": [h or f"col{j+1}" for j, h in enumerate(header)],
        "n_rows": len(rows),
        "n_cols": width,
        "columns": cols,
        "notes": notes,
        "rows": rows,
    }
    write_json(work / "tables" / f"{tid}.json", rec)
    index.append({
        "id": tid, "file": file, "sheet": sheet, "n_rows": len(rows), "n_cols": width,
        "header": rec["header"], "numeric_cols": [c["name"] for c in cols if c["numeric_ratio"] >= 0.6],
        "notes": notes,
    })


def json_to_tables(obj, path_prefix=""):
    """Yield (sheet_name, header, rows) from common JSON table shapes."""
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        keys = []
        for x in obj[:50]:
            for k in x.keys():
                if k not in keys:
                    keys.append(k)
        rows = []
        for i, x in enumerate(obj):
            rows.append({"__row__": i + 2, "values": [str(x.get(k, "")) for k in keys]})
        yield (path_prefix or "records", keys, rows)
    elif isinstance(obj, dict):
        if obj and all(isinstance(v, list) for v in obj.values()) and all(isinstance(x, (int, float)) for v in obj.values() for x in v[:20]):
            keys = list(obj.keys())
            n = max((len(v) for v in obj.values()), default=0)
            rows = [{"__row__": i + 2, "values": [str(obj[k][i]) if i < len(obj[k]) else "" for k in keys]} for i in range(n)]
            yield (path_prefix or "series", keys, rows)
        for k, v in obj.items():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                yield from json_to_tables(v, path_prefix + "/" + str(k))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    index = []
    metrics = []

    for p in walk_files(inp):
        if p.name in {"case.json", "task.md"}:
            continue
        suf = p.suffix.lower()
        relp = str(p.relative_to(inp))
        try:
            if suf in {".csv", ".tsv", ".dat"} or (suf == ".txt" and looks_tabular_text(p)):
                header, rows = read_csv_rows(p)
                if not header or len(header) < 1:
                    continue
                rr = [{"__row__": i + 2, "values": r} for i, r in enumerate(rows)]
                tid = "T" + slugify(relp).replace(".", "_")[:60]
                add_table(index, tid, relp, "", header, rr, work)
            elif suf == ".xlsx":
                for sname, header, rows in read_xlsx(p):
                    tid = ("T" + slugify(relp + "-" + sname).replace(".", "_"))[:70]
                    add_table(index, tid, relp, sname, header, rows, work)
            elif suf == ".xls":
                # legacy .xls: try xlrd-style zip detection; otherwise record as unsupported
                if p.read_bytes()[:2] == b"PK":
                    for sname, header, rows in read_xlsx(p):
                        tid = ("T" + slugify(relp + "-" + sname).replace(".", "_"))[:70]
                        add_table(index, tid, relp, sname, header, rows, work)
                else:
                    metrics.append({"source": relp, "kind": "unsupported_xls", "note": "legacy .xls — convert or read with available tool"})
            elif suf == ".mat":
                mats = read_mat_numeric(p)
                for name, m in mats.items():
                    vals = m.get("values") or []
                    if not vals or not isinstance(vals[0], list):
                        continue
                    ncol = len(vals[0])
                    header = [f"col{j+1}" for j in range(ncol)]
                    rows = [{"__row__": i + 1, "values": [str(x) for x in row]} for i, row in enumerate(vals)]
                    tid = ("T" + slugify(relp + "-" + name).replace(".", "_"))[:70]
                    add_table(index, tid, relp, f"var:{name}", header, rows, work, notes=f"MAT variable {name}, shape={m.get('shape')}, class={m.get('class')}")
            elif suf in JSON_EXT and p.name != "case.json":
                obj = read_json(p, default=None)
                if obj is None:
                    continue
                added = False
                for sname, header, rows in json_to_tables(obj):
                    if not header:
                        continue
                    tid = ("T" + slugify(relp + "-" + sname).replace(".", "_").replace("/", "_"))[:70]
                    add_table(index, tid, relp, sname, header, rows, work)
                    added = True
                for path, val in flatten_numbers(obj):
                    metrics.append({"source": relp + "#" + path, "kind": "json_number", "value": val})
                if not added and isinstance(obj, dict):
                    pass
            if len(index) >= MAX_TABLES:
                break
        except Exception as e:  # keep going; record failures honestly
            metrics.append({"source": relp, "kind": "extract_error", "note": f"{type(e).__name__}: {e}"})

    # Exclude purely numeric JSON metric dumps from table index duplicates: dedupe by (file,sheet)
    seen = set()
    uniq = []
    for t in index:
        k = (t["file"], t["sheet"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(t)
    write_json(work / "tables.json", {"tables": uniq, "metrics": metrics})
    print(f"EXTRACT tables={len(uniq)} metrics={len(metrics)} -> {work / 'tables.json'}")
    for t in uniq[:40]:
        print(f"  {t['id']}: {t['file']}#{t['sheet']} rows={t['n_rows']} cols={t['n_cols']} numeric={t['numeric_cols'][:6]}")


if __name__ == "__main__":
    main()
