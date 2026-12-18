#!/usr/bin/env python3
"""Discover case layout, output_contract, data sources and existing figures.

Writes <work>/inventory.json + <work>/inventory.md.
Usage: python3 discover_input.py [--input /input] [--work /app/work]
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, rel, walk_files, write_json, write_text  # noqa: E402

TABULAR = {".csv", ".tsv", ".xlsx", ".xls", ".json", ".jsonl"}
FIGURE = {".svg", ".png", ".jpg", ".jpeg", ".pdf", ".eps", ".tif", ".tiff", ".pptx"}
DOC = {".md", ".txt", ".docx", ".doc", ".tex", ".yaml", ".yml"}
CODE = {".py", ".r", ".m", ".ipynb"}


def guess_role(p):
    s = p.suffix.lower()
    if s in TABULAR:
        return "table_or_json"
    if s in FIGURE:
        return "figure" if s != ".pdf" else "figure_or_doc"
    if s in DOC:
        return "doc"
    if s in CODE:
        return "code"
    return "other"


def find_contract(case):
    if not isinstance(case, dict):
        return {}
    for k in ("output_contract", "outputContract", "contract", "outputs"):
        v = case.get(k)
        if isinstance(v, dict) and v:
            return v
    for k in ("task", "delivery", "requirements"):
        v = case.get(k)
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
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case_path = inp / "case.json"
    case = read_json(case_path, default={}) if case_path.exists() else {}
    task_md = (inp / "task.md").read_text(encoding="utf-8", errors="replace") if (inp / "task.md").exists() else ""
    contract = find_contract(case)
    files = []
    for p in walk_files(inp):
        r = rel(p, inp)
        if r in {"case.json", "task.md"}:
            continue
        files.append({"path": r, "size": p.stat().st_size, "suffix": p.suffix.lower(), "role": guess_role(p)})
    case_id = str(a.case_id or case.get("case_id") or case.get("caseId") or case.get("id") or os.environ.get("CASE_ID", "") or "unknown-case")
    instr = str(case.get("task_instruction") or case.get("instruction") or case.get("prompt") or case.get("task") or "")
    if not instr and task_md:
        instr = task_md.strip()[:1500]
    inv = {
        "case_id": case_id,
        "title": case.get("title") or case.get("name") or "",
        "input": str(inp),
        "task_md_present": (inp / "task.md").exists(),
        "task_excerpt": instr[:2500],
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract": contract,
        "output_contract_fields": list(contract.keys()),
        "files": files,
        "counts": {},
        "hints": {k: v for k, v in (case.items() if isinstance(case, dict) else []) if k in {"figure", "figure_id", "figureId", "style", "journal", "template", "figures", "edit", "workorder", "requirements", "source"}},
        "case_scalars": {k: v for k, v in (case.items() if isinstance(case, dict) else []) if k not in {"task_instruction", "output_contract", "content"} and not isinstance(v, (list, dict))},
    }
    for f in files:
        inv["counts"][f["role"]] = inv["counts"].get(f["role"], 0) + 1
    write_json(work / "inventory.json", inv)
    lines = [f"# Case inventory — {case_id}", "",
             f"- input: `{inp}`",
             f"- task.md: {'present' if inv['task_md_present'] else 'MISSING'}",
             f"- files: {len(files)} ({', '.join(f'{k}={v}' for k, v in sorted(inv['counts'].items()))})",
             f"- output_contract fields: {', '.join(inv['output_contract_fields']) or '(none — default mapping)'}",
             f"- hints: {', '.join(inv['hints'].keys()) or '(none)'}", "",
             "## Task excerpt", "", instr[:1500] or "(empty)", "", "## Files", "",
             "| path | role | bytes |", "|---|---|---:|"]
    for f in files[:250]:
        lines.append(f"| `{f['path']}` | {f['role']} | {f['size']} |")
    if len(files) > 250:
        lines.append(f"| … {len(files) - 250} more | | |")
    write_text(work / "inventory.md", "\n".join(lines))
    print(f"DISCOVER case_id={case_id} files={len(files)} roles={inv['counts']} contract={inv['output_contract_fields']}")


if __name__ == "__main__":
    main()
