#!/usr/bin/env python3
"""Normalize data tables, figure inventory and reference lists.

Tables: CSV/TSV, XLSX (all sheets), JSON list-of-records / dict-of-lists.
Figures: SVG (text inventory), PNG/PDF (file metadata).
References: JSON lists/dicts with year (+authors/title), .bib entries, or
numbered / author-year reference lists in .md/.txt.

Writes <work>/tables.json + <work>/tables/<id>.json, <work>/figures.json,
<work>/references.json, <work>/sources.md.

Usage: python3 read_sources.py [--input /input] [--work /app/work]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import (  # noqa: E402
    read_csv_rows, read_json, read_text_any, read_xlsx, slugify, to_number, walk_files, write_json, write_text,
)
from svgio import inventory as svg_inventory  # noqa: E402

MAX_TABLES = 100
JSON_EXT = {".json", ".jsonl"}
FIG_EXT = {".svg", ".png", ".jpg", ".jpeg", ".pdf", ".eps", ".tif", ".tiff"}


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
        if min(counts) >= 1 and max(counts) - min(counts) <= 2:
            return True
    return False


def add_table(index, tid, file, sheet, header, rows, work):
    width = len(header)
    cols = []
    for j, h in enumerate(header):
        vals = [(r["values"][j] if j < len(r["values"]) else "") for r in rows]
        nums = [to_number(v) for v in vals]
        cols.append({"name": h or f"col{j+1}", "index": j,
                     "numeric_ratio": round(sum(1 for x in nums if x is not None) / max(1, len(vals)), 3),
                     "n_missing": sum(1 for v in vals if str(v).strip() == "")})
    rec = {"id": tid, "file": file, "sheet": sheet, "header": [h or f"col{j+1}" for j, h in enumerate(header)],
           "n_rows": len(rows), "n_cols": width, "columns": cols, "rows": rows}
    write_json(work / "tables" / f"{tid}.json", rec)
    index.append({"id": tid, "file": file, "sheet": sheet, "n_rows": len(rows), "n_cols": width,
                  "header": rec["header"], "numeric_cols": [c["name"] for c in cols if c["numeric_ratio"] >= 0.6],
                  "text_cols": [c["name"] for c in cols if c["numeric_ratio"] < 0.6]})


def json_to_tables(obj, prefix=""):
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        keys = []
        for x in obj[:50]:
            for k in x.keys():
                if k not in keys:
                    keys.append(k)
        rows = [{"__row__": i + 2, "values": [str(x.get(k, "")) for k in keys]} for i, x in enumerate(obj)]
        yield (prefix or "records"), keys, rows
    elif isinstance(obj, dict):
        if obj and all(isinstance(v, list) for v in obj.values()) and all(isinstance(x, (int, float)) for v in obj.values() for x in v[:20]):
            keys = list(obj.keys())
            n = max((len(v) for v in obj.values()), default=0)
            rows = [{"__row__": i + 2, "values": [str(obj[k][i]) if i < len(obj[k]) else "" for k in keys]} for i in range(n)]
            yield (prefix or "series"), keys, rows
        for k, v in obj.items():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                yield from json_to_tables(v, prefix + "/" + str(k))


def looks_like_ref(x):
    if not isinstance(x, dict):
        return False
    keys = {k.lower() for k in x.keys()}
    return bool({"year", "title", "authors", "author", "journal", "doi"} & keys) and bool({"year", "title"} & keys)


def extract_refs_from_json(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list):
                for item in v:
                    if looks_like_ref(item):
                        out.append(item)
                    elif isinstance(item, (dict, list)):
                        extract_refs_from_json(item, out)
    elif isinstance(obj, list):
        for item in obj:
            if looks_like_ref(item):
                out.append(item)


def parse_ref_lines(text):
    refs = []
    for line in text.splitlines():
        s = line.strip()
        if not s or len(s) < 12:
            continue
        m = re.match(r"^\[(\d+)\]\s+(.+)$", s)
        if m:
            refs.append({"ref_id": m.group(1), "raw": m.group(2)})
            continue
        m = re.match(r"^(\d+)[.)]\s+(.+)$", s)
        if m:
            refs.append({"ref_id": m.group(1), "raw": m.group(2)})
            continue
        if re.search(r"\(\d{4}[a-z]?\)|,\s*19\d{2}|,\s*20\d{2}", s) and len(s) > 40:
            refs.append({"ref_id": "", "raw": s})
    return refs


def normalize_refs(refs):
    out = []
    for i, r in enumerate(refs, start=1):
        if isinstance(r, dict):
            raw = r.get("raw") or r.get("citation") or r.get("text") or ""
            authors = r.get("authors") or r.get("author") or ""
            if isinstance(authors, list):
                authors = ", ".join(str(a) for a in authors)
            year = r.get("year") or ""
            title = r.get("title") or ""
            rid = str(r.get("ref_id") or r.get("id") or i)
            if not raw:
                raw = f"{authors} ({year}). {title}."
            out.append({"ref_id": rid, "authors": str(authors), "year": str(year), "title": str(title),
                        "raw": raw, "doi": r.get("doi") or "", "journal": r.get("journal") or ""})
        else:
            raw = str(r)
            ym = re.search(r"(19|20)\d{2}", raw)
            out.append({"ref_id": str(i), "authors": "", "year": ym.group(0) if ym else "", "title": "", "raw": raw, "doi": "", "journal": ""})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    index, figures, docs, refs = [], [], [], []
    for p in walk_files(inp):
        if p.name in {"case.json", "task.md"}:
            continue
        relp = str(p.relative_to(inp))
        suf = p.suffix.lower()
        try:
            if suf in {".csv", ".tsv", ".dat"} or (suf == ".txt" and looks_tabular_text(p) and "ref" not in p.name.lower()):
                header, rows = read_csv_rows(p)
                if not header:
                    continue
                rr = [{"__row__": i + 2, "values": r} for i, r in enumerate(rows)]
                tid = ("T" + slugify(relp).replace(".", "_"))[:60]
                add_table(index, tid, relp, "", header, rr, work)
            elif suf in {".xlsx", ".xls"}:
                if suf == ".xls" and p.read_bytes()[:2] != b"PK":
                    docs.append({"file": relp, "kind": "legacy_xls", "note": "convert or read with spreadsheet tool"})
                    continue
                for sname, header, rows in read_xlsx(p):
                    tid = ("T" + slugify(relp + "-" + sname).replace(".", "_"))[:70]
                    add_table(index, tid, relp, sname, header, rows, work)
            elif suf in JSON_EXT and p.name != "case.json":
                obj = read_json(p, default=None)
                if obj is None:
                    continue
                for sname, header, rows in json_to_tables(obj):
                    if not header:
                        continue
                    tid = ("T" + slugify(relp + "-" + sname).replace(".", "_").replace("/", "_"))[:70]
                    add_table(index, tid, relp, sname, header, rows, work)
                extract_refs_from_json(obj, refs)
            elif suf == ".bib":
                for chunk in re.split(r"\n(?=@)", p.read_text(encoding="utf-8", errors="replace")):
                    if not chunk.strip().startswith("@"):
                        continue
                    title = re.search(r"title\s*=\s*[{\"]([^}\"]+)", chunk, re.I)
                    year = re.search(r"year\s*=\s*[{\"]?(\d{4})", chunk, re.I)
                    author = re.search(r"author\s*=\s*[{\"]([^}\"]+)", chunk, re.I)
                    key = re.search(r"@\w+\{([^,]+),", chunk)
                    refs.append({"ref_id": key.group(1) if key else "", "year": year.group(1) if year else "",
                                 "authors": author.group(1) if author else "", "title": title.group(1) if title else "",
                                 "raw": " ".join(chunk.split())[:400]})
            elif suf in {".md", ".txt"} and re.search(r"ref|biblio|citation|literature", p.name, re.I):
                refs += parse_ref_lines(p.read_text(encoding="utf-8", errors="replace"))
            elif suf in FIG_EXT:
                rec = {"file": relp, "bytes": p.stat().st_size, "suffix": suf}
                if suf == ".svg":
                    try:
                        rec["svg"] = svg_inventory(p)
                    except Exception as e:
                        rec["svg_error"] = f"{type(e).__name__}: {e}"
                figures.append(rec)
            elif suf in {".md", ".txt", ".docx", ".doc", ".tex", ".py", ".r", ".ipynb", ".yaml", ".yml"}:
                docs.append({"file": relp, "kind": "doc_or_code", "bytes": p.stat().st_size})
            if len(index) >= MAX_TABLES:
                break
        except Exception as e:
            docs.append({"file": relp, "kind": "extract_error", "note": f"{type(e).__name__}: {e}"})
    normalized = normalize_refs(refs)
    # de-duplicate references by raw text
    seen, uniq = set(), []
    for r in normalized:
        k = r["raw"][:160]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    write_json(work / "tables.json", {"tables": index})
    write_json(work / "figures.json", {"figures": figures, "other": docs})
    write_json(work / "references.json", {"references": uniq, "n": len(uniq)})
    lines = ["# Sources", "", f"- tables: {len(index)}", f"- figures: {len(figures)}", f"- references: {len(uniq)}", f"- docs/code/other: {len(docs)}", "", "## Tables", ""]
    for t in index:
        lines.append(f"- `{t['id']}` = {t['file']}#{t['sheet']} — rows={t['n_rows']} cols={t['n_cols']} numeric={t['numeric_cols'][:6]}")
    lines += ["", "## Figures", ""]
    for f in figures:
        s = f.get("svg") or {}
        lines.append(f"- `{f['file']}` — {f['bytes']}B" + (f"; svg texts={len(s.get('texts', []))}" if s else ""))
    lines += ["", "## References (first 30)", ""]
    for r in uniq[:30]:
        lines.append(f"- [{r['ref_id']}] {r['authors']} ({r['year']}) {r['title']} — {r['raw'][:100]}")
    lines += ["", "## Other", ""]
    for d in docs:
        lines.append(f"- `{d['file']}` — {d.get('kind')} {d.get('note', '')}")
    write_text(work / "sources.md", "\n".join(lines))
    print(f"SOURCES tables={len(index)} figures={len(figures)} refs={len(uniq)} other={len(docs)}")
    for t in index[:25]:
        print(f"  {t['id']}: {t['file']}#{t['sheet']} rows={t['n_rows']} numeric={t['numeric_cols'][:5]}")


if __name__ == "__main__":
    main()
