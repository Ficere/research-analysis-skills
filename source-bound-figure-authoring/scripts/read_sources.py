#!/usr/bin/env python3
"""Extract every input source into verifiable blocks and every data file into cell-addressable tables.

Writes <work>/sources.json, <work>/data_tables.json, <work>/sources.txt, <work>/tables.txt.
Table locators: table_id T01, rows numbered 1..n (data rows after header), columns by header name.
Each cell keeps its raw string exactly as written so figure values can be checked verbatim.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402


def build_tables(path: Path, tid: str):
    suf = path.suffix.lower()
    raw = path.read_text(encoding="utf-8", errors="replace")
    if suf in (".csv", ".tsv"):
        delim = "\t" if suf == ".tsv" else ","
        rows = list(csv.reader(io.StringIO(raw), delimiter=delim))
        if not rows:
            return None
        header = [h.strip() for h in rows[0]]
        data = []
        for i, r in enumerate(rows[1:], start=1):
            if not any(x.strip() for x in r):
                continue
            cells = {}
            for k, v in zip(header, r):
                cells[k] = v
            data.append({"row": i, "cells": cells})
        return {"table_id": tid, "path": path.name, "kind": "table", "columns": header, "rows": data}
    if suf == ".json":
        obj = L.read_json(path)
        if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
            cols = []
            for x in obj:
                for k in x.keys():
                    if k not in cols:
                        cols.append(k)
            rows = []
            for i, x in enumerate(obj, start=1):
                rows.append({"row": i, "cells": {c: ("" if x.get(c) is None else str(x.get(c))) for c in cols}})
            return {"table_id": tid, "path": path.name, "kind": "records", "columns": cols, "rows": rows}
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case_info = L.read_json(work / "case_info.json", {}) or {}
    files = L.read_json(work / "input_manifest.json", {}) or {}
    files = files.get("files") or []
    skip = {"task.md", "case.json", "input.json"}
    tables = []
    table_paths = set()
    for i, f in enumerate([x for x in files if x["ext"] in (".csv", ".tsv", ".json") and x["path"] not in ("case.json", "input.json")], start=1):
        t = build_tables(inp / f["path"], f"T{i:02d}")
        if t:
            tables.append(t)
            if f["ext"] in (".csv", ".tsv") or t.get("kind") == "records":
                table_paths.add(f["path"])
    sources = []
    n = 0
    for f in files:
        if f["path"] in skip or f["path"] in table_paths or f["ext"] in (".svg", ".png"):
            continue
        p = inp / f["path"]
        n += 1
        sid = f"S{n:02d}"
        text, method, status = L.extract_text(p)
        blocks = L.blocks_from_text(text, sid) if text.strip() else []
        sources.append({"source_id": sid, "path": f["path"], "kind": f["ext"].lstrip(".") or "none",
                        "bytes": f["bytes"], "sha256": f["sha256"], "method": method,
                        "status": status, "n_blocks": len(blocks), "blocks": blocks,
                        "title": (text.strip().splitlines()[0][:160] if text.strip() else p.stem)})
    L.write_json(work / "sources.json", {"input": str(inp), "sources": sources,
                                         "counts": {"sources": len(sources), "blocks": sum(s["n_blocks"] for s in sources),
                                                    "tables": len(tables),
                                                    "rows": sum(len(t["rows"]) for t in tables)}})
    L.write_json(work / "data_tables.json", {"tables": tables})
    lines = []
    for s in sources:
        lines.append(f"\n{'=' * 78}\n[{s['source_id']}] {s['path']} ({s['kind']}, method={s['method']}, status={s['status']})\n{'=' * 78}")
        for b in s["blocks"]:
            lines.append(f"\n<{b['block_id']}> [{b['locator']}]\n{b['text']}")
    L.write_text(work / "sources.txt", "\n".join(lines) + "\n")
    tl = ["# Data tables (cell-addressable)", ""]
    for t in tables:
        tl.append(f"\n## {t['table_id']} — {t['path']} ({t['kind']}); columns: {', '.join(t['columns'])}")
        tl.append("| row | " + " | ".join(t["columns"]) + " |")
        tl.append("|---|" + "---|" * len(t["columns"]))
        for r in t["rows"]:
            tl.append(f"| {r['row']} | " + " | ".join(str(r["cells"].get(c, "")) for c in t["columns"]) + " |")
    L.write_text(work / "tables.txt", "\n".join(tl) + "\n")
    print(f"sources={len(sources)} blocks={sum(s['n_blocks'] for s in sources)} tables={len(tables)} rows={sum(len(t['rows']) for t in tables)}")
    for s in sources:
        print(f"  {s['source_id']} {s['path']} kind={s['kind']} method={s['method']} status={s['status']} blocks={s['n_blocks']}")
    for t in tables:
        print(f"  {t['table_id']} {t['path']} columns={t['columns']} rows={len(t['rows'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
