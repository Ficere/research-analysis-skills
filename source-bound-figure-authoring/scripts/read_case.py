#!/usr/bin/env python3
"""Read /input/case.json + task.md + inventory; normalise output_contract and requirements.

Writes <work>/case_info.json and <work>/input_manifest.json. Recognises:
  output_contract (dict/list/str), workorder/figure_request, required entities
  (entities/required_entities/figure_entities/labels), edit requests
  (edit_requests/edit_instructions/source_preserving_edit/existing_figure),
  data files (csv/tsv/json) and source documents.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402

FILENAME_RE = re.compile(r"^[\w./\-]+\.(svg|png|pdf|json|md|csv|tsv|txt|html|xml|yaml|yml)$", re.I)


def looks_like_file(s):
    return isinstance(s, str) and bool(FILENAME_RE.match(s.strip()))


def walk_files(inp: Path):
    out = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or p.name in (".DS_Store",):
            continue
        rel = p.relative_to(inp).as_posix()
        st = p.stat()
        out.append({"path": rel, "bytes": st.st_size, "mtime": int(st.st_mtime),
                    "ext": p.suffix.lower(), "sha256": L.sha256_file(p)})
    return out


def add_contract(entries, field, spec):
    cands = []

    def scan(v):
        if isinstance(v, str) and looks_like_file(v):
            cands.append(v.strip().lstrip("./"))
        elif isinstance(v, list):
            for x in v:
                scan(x)
        elif isinstance(v, dict):
            for k in ("file", "filename", "path", "output", "name", "files", "required_files"):
                if k in v:
                    scan(v[k])

    scan(spec)
    if not field and cands:
        field = Path(cands[0]).stem
    entries.append({"field": field, "spec": spec, "candidate_files": sorted(set(cands))})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    files = walk_files(inp)
    case = {}
    task_md = instr = ""
    for p in sorted(inp.glob("*.json")):
        d = L.read_json(p)
        if isinstance(d, dict) and (p.name in ("case.json", "input.json") or any(
                k in d for k in ("case_id", "output_contract", "figure_request", "workorder", "required_entities"))):
            case = {**case, **d}
    if (inp / "task.md").is_file():
        task_md = (inp / "task.md").read_text(encoding="utf-8", errors="replace")
    for cand in ("instructions.md", "instruction.md", "workorder.md", "request.md", "edit_request.md"):
        if (inp / cand).is_file():
            instr = (inp / cand).read_text(encoding="utf-8", errors="replace")
            break
    case_id = str(case.get("case_id") or case.get("id") or "")
    if not case_id:
        cp = inp / "case.json"
        case_id = L.sha256_file(cp)[:12] if cp.is_file() else "unknown-case"
    contract = case.get("output_contract") or case.get("outputContract") or case.get("outputs") or {}
    entries = []
    if isinstance(contract, dict):
        for k, v in contract.items():
            add_contract(entries, str(k), v)
    elif isinstance(contract, list):
        for v in contract:
            add_contract(entries, (v if isinstance(v, str) and not looks_like_file(v) else ""), v)
    elif isinstance(contract, str):
        add_contract(entries, "", contract)
    if not entries:
        entries = [{"field": "figure_svg", "spec": "auto", "candidate_files": ["figure.svg"]},
                   {"field": "figure_png", "spec": "auto", "candidate_files": ["figure.png"]},
                   {"field": "figure_pdf", "spec": "auto", "candidate_files": ["figure.pdf"]},
                   {"field": "result", "spec": "auto", "candidate_files": ["result.json"]}]
    # required entities / labels
    required = []
    for k in ("required_entities", "entities", "figure_entities", "required_labels", "labels", "nodes"):
        v = case.get(k)
        if isinstance(v, list):
            for x in v:
                if isinstance(x, str):
                    required.append(x)
                elif isinstance(x, dict):
                    lab = x.get("label") or x.get("name") or x.get("text")
                    if lab:
                        required.append(str(lab))
    # edit requests / existing figure
    edit_requests = []
    for k in ("edit_requests", "edit_instructions", "edits", "requested_edits", "edits_requested"):
        v = case.get(k)
        if isinstance(v, list):
            edit_requests += v
        elif isinstance(v, (str, dict)):
            edit_requests.append(v)
    existing = ""
    for k in ("existing_figure", "input_svg", "source_svg", "figure_to_edit", "edit_figure"):
        if case.get(k):
            existing = str(case[k])
    edit_mode = bool(edit_requests or existing or str(case.get("mode", "")).lower().startswith("edit") or
                     any(k in (task_md + instr).lower() for k in ("preserve the source", "source-preserving", "保留源", "edit the existing", "修改现有")))
    data_files = [f["path"] for f in files if f["ext"] in (".csv", ".tsv")]
    for f in files:
        if f["ext"] == ".json" and f["path"] not in ("case.json", "input.json"):
            d = L.read_json(inp / f["path"])
            if isinstance(d, list) and d and isinstance(d[0], dict):
                data_files.append(f["path"])
    doc_files = [f["path"] for f in files if f["ext"] in (".pdf", ".docx", ".txt", ".md", ".html", ".htm")]
    svg_files = [f["path"] for f in files if f["ext"] == ".svg"]
    info = {
        "case_id": case_id,
        "case": case,
        "task_md": task_md[:20000],
        "instructions": instr[:20000],
        "workorder": case.get("workorder") or case.get("figure_request") or case.get("topic") or "",
        "contract_fields": entries,
        "output_contract": contract,
        "required_entities": required,
        "edit_mode": edit_mode,
        "edit_requests": edit_requests,
        "existing_figure": existing or (svg_files[0] if svg_files else ""),
        "data_files": data_files,
        "doc_files": doc_files,
        "svg_files": svg_files,
        "materials": [f["path"] for f in files if f["path"] not in ("task.md", "case.json")],
    }
    L.write_json(work / "case_info.json", info)
    L.write_json(work / "input_manifest.json", {"input": str(inp), "files": files})
    print("case_id    :", case_id)
    print("workorder  :", str(info["workorder"])[:120])
    print("edit_mode  :", edit_mode, "| existing:", info["existing_figure"] or "-")
    print("required   :", len(required), required[:8])
    print("contract   :", ", ".join(f"{e['field']}<-{e['candidate_files'] or 'auto'}" for e in entries))
    print("data files :", data_files)
    print("doc files  :", doc_files)
    print("svg files  :", svg_files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
