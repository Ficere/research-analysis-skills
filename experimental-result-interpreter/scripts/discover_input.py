#!/usr/bin/env python3
"""Discover the case layout: /input/case.json, task.md, materials, output_contract.

Writes:
  <work>/inventory.json   machine-readable inventory (files, roles, contract fields)
  <work>/inventory.md     human-readable summary for the Agent

Usage: python3 discover_input.py [--input /input] [--work /app/work]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, rel, walk_files, write_json, write_text  # noqa: E402

DATA_EXT = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".jsonl", ".mat", ".dat"}
DOC_EXT = {".pdf", ".docx", ".doc", ".md", ".tex"}
FIG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".eps", ".webp"}
CODE_EXT = {".m", ".py", ".r", ".ipynb", ".do", ".jl", ".sql"}
TABULAR = {".csv", ".tsv", ".xlsx", ".xls"}


def guess_role(p: Path):
    s = p.suffix.lower()
    if s in TABULAR:
        return "table"
    if s == ".mat":
        return "mat"
    if s in {".json", ".jsonl"}:
        return "json"
    if s in FIG_EXT:
        return "figure"
    if s in {".pdf", ".docx", ".doc"}:
        return "document"
    if s in CODE_EXT:
        return "code"
    if s in {".md", ".tex", ".txt", ".log"}:
        return "text"
    return "other"


def find_contract(case):
    """Extract output_contract mapping from case.json (several common shapes)."""
    if not isinstance(case, dict):
        return {}
    for key in ("output_contract", "outputContract", "contract", "outputs"):
        v = case.get(key)
        if isinstance(v, dict) and v:
            return v
    # nested under task / delivery
    for key in ("task", "delivery", "requirements"):
        v = case.get(key)
        if isinstance(v, dict):
            got = find_contract(v)
            if got:
                return got
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--case-id", default="")
    a = ap.parse_args()
    inp = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json"
    case = read_json(case_path, default={}) if case_path.exists() else {}
    task_path = inp / "task.md"
    task_md = task_path.read_text(encoding="utf-8", errors="replace") if task_path.exists() else ""
    contract = find_contract(case)

    files = []
    for p in walk_files(inp):
        r = rel(p, inp)
        if r in {"case.json", "task.md"}:
            continue
        files.append({
            "path": r,
            "size": p.stat().st_size,
            "suffix": p.suffix.lower(),
            "role": guess_role(p),
        })

    case_id = str(
        a.case_id
        or case.get("case_id")
        or case.get("caseId")
        or case.get("id")
        or os.environ.get("CASE_ID", "")
        or "unknown-case"
    )
    title = case.get("title") or case.get("name") or ""
    instruction = str(case.get("task_instruction") or case.get("instruction") or case.get("prompt") or "")
    if not instruction and task_md:
        instruction = task_md.strip().split("\n\n")[0][:1500]

    inv = {
        "case_id": case_id,
        "title": title,
        "input": str(inp),
        "task_md_present": task_path.exists(),
        "task_excerpt": instruction[:2000],
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract": contract,
        "output_contract_fields": list(contract.keys()),
        "files": files,
        "counts": {},
        "case_json_meta": {k: v for k, v in (case.items() if isinstance(case, dict) else []) if k not in {"task_instruction", "output_contract", "content"} and not isinstance(v, (list, dict))},
    }
    for f in files:
        inv["counts"][f["role"]] = inv["counts"].get(f["role"], 0) + 1
    write_json(work / "inventory.json", inv)

    lines = [
        f"# Case inventory — {case_id}",
        "",
        f"- input: `{inp}`",
        f"- task.md: {'present' if task_path.exists() else 'MISSING'}",
        f"- files: {len(files)} ({', '.join(f'{k}={v}' for k, v in sorted(inv['counts'].items()))})",
        f"- output_contract fields: {', '.join(inv['output_contract_fields']) or '(none found — use result.json default)'}",
        "",
        "## Task excerpt",
        "",
        instruction[:1200] or "(empty)",
        "",
        "## Files",
        "",
        "| path | role | bytes |",
        "|---|---|---:|",
    ]
    for f in files[:200]:
        lines.append(f"| `{f['path']}` | {f['role']} | {f['size']} |")
    if len(files) > 200:
        lines.append(f"| … {len(files) - 200} more | | |")
    lines.append("")
    write_text(work / "inventory.md", "\n".join(lines))
    print(f"DISCOVER case_id={case_id} files={len(files)} roles={inv['counts']} contract={inv['output_contract_fields']}")


if __name__ == "__main__":
    main()
