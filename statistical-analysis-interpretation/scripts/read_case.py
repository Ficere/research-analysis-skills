#!/usr/bin/env python3
"""read_case.py — read /input/case.json + task.md; write work/case_summary.json.

Reports case_id, research question, output_contract, data dictionary, dataset/table hints, analysis
hints (outcome/group/predictors/comparisons/alpha/correction) and an inventory of tabular inputs
(CSV/TSV/JSON/JSONL and SQLite tables with columns and row counts). Nothing is analysed here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

CASE_ID_KEYS = ("case_id", "caseId", "id", "task_id", "taskId")
QUESTION_KEYS = ("research_question", "researchQuestion", "question", "questions", "objective", "topic",
                 "analysis_question", "task_question")
CONTRACT_KEYS = ("output_contract", "outputContract", "contract", "required_outputs", "deliverables", "outputs")
DICT_KEYS = ("data_dictionary", "dataDictionary", "dictionary", "variables", "columns", "fields",
             "codebook", "variable_descriptions")
PLAN_KEYS = ("analysis_plan", "analysisPlan", "plan", "analyses", "comparisons", "tests", "analyses_spec",
             "analysis")
HINT_KEYS = ("dataset", "data_file", "datafile", "table", "sql", "query", "primary_dataset", "csv",
             "delimiter", "alpha", "significance_level", "correction", "multiple_comparison",
             "paired", "id_column", "key", "unit_column", "units", "dedup", "drop_duplicates",
             "exclude_outliers", "outcome", "outcome_variable", "target", "group", "group_column",
             "grouping", "predictor", "predictors", "covariates", "seed")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def find_by_keys(case, keys):
    if not isinstance(case, dict):
        return None
    for k in keys:
        if k in case and case[k] not in (None, "", [], {}):
            return case[k]
    for v in case.values():
        if isinstance(v, dict):
            for k in keys:
                if k in v and v[k] not in (None, "", [], {}):
                    return v[k]
    return None


def find_case_id(case) -> str:
    v = find_by_keys(case, CASE_ID_KEYS)
    return str(v).strip() if isinstance(v, (str, int)) and str(v).strip() else ""


def find_contract(case) -> dict:
    if not isinstance(case, dict):
        return {}
    for k in CONTRACT_KEYS:
        v = case.get(k)
        if isinstance(v, dict):
            return {str(a): (b if isinstance(b, str) else json.dumps(b, ensure_ascii=False))
                    for a, b in v.items() if isinstance(a, str)}
    for v in case.values():
        if isinstance(v, dict):
            for k in CONTRACT_KEYS:
                vv = v.get(k)
                if isinstance(vv, dict):
                    return {str(a): (b if isinstance(b, str) else "") for a, b in vv.items() if isinstance(a, str)}
    return {}


def find_dictionary(case):
    d = find_by_keys(case, DICT_KEYS)
    if isinstance(d, dict):
        # normalise to list of entries if it maps column -> description/unit
        if d and all(isinstance(v, (str, dict)) for v in d.values()):
            if all(isinstance(v, dict) for v in d.values()):
                return [{"name": k, **v} for k, v in d.items()]
            return [{"name": k, "description": str(v)} for k, v in d.items()]
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    S.ensure_dir(work)
    case = S.read_json(inp / "case.json") or {}
    task_md = ""
    for name in ("task.md", "TASK.md", "README.md"):
        p = inp / name
        if p.is_file():
            task_md = p.read_text(encoding="utf-8", errors="replace")
            break
    files = []
    tables = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = str(p.relative_to(inp))
        ext = p.suffix.lower()
        item = {"file": rel, "bytes": p.stat().st_size, "ext": ext}
        if p.stat().st_size <= 20 * 1024 * 1024:
            item["sha256"] = S.sha256_file(p)
        if ext in (".csv", ".tsv"):
            try:
                t = S.read_table(p)
                item["columns"] = t["columns"]
                item["n_rows"] = len(t["rows"])
                tables.append({"file": rel, "kind": "file", "name": p.stem, "columns": t["columns"],
                               "n_rows": len(t["rows"])})
            except Exception as ex:  # noqa: BLE001
                item["error"] = str(ex)[:200]
        elif ext == ".json":
            data = S.read_json(p)
            if isinstance(data, dict):
                item["top_keys"] = list(data.keys())[:25]
            elif isinstance(data, list):
                item["top_keys"] = ["list[%d]" % len(data)]
        elif ext in (".db", ".sqlite", ".sqlite3"):
            try:
                info = S.read_sqlite(p)
                item["sqlite_tables"] = {}
                for tname, t in info["tables"].items():
                    item["sqlite_tables"][tname] = {"columns": t["columns"], "n_rows": len(t["rows"])}
                    if t["columns"]:
                        tables.append({"file": rel, "kind": "sqlite", "name": tname, "columns": t["columns"],
                                       "n_rows": len(t["rows"])})
            except Exception as ex:  # noqa: BLE001
                item["error"] = str(ex)[:200]
        files.append(item)
    hints = {}
    if isinstance(case, dict):
        for k in HINT_KEYS:
            if k in case and case[k] not in (None, "", [], {}):
                hints[k] = case[k]
    question = ""
    q = find_by_keys(case, QUESTION_KEYS)
    if isinstance(q, str):
        question = q.strip()
    elif isinstance(q, list):
        question = " ".join(str(x) for x in q if isinstance(x, str)).strip()
    plan = find_by_keys(case, PLAN_KEYS)
    summary = {
        "case_id": find_case_id(case) or "unknown",
        "question": question,
        "output_contract": find_contract(case),
        "data_dictionary": find_dictionary(case),
        "analysis_hints": hints,
        "analysis_plan_hint": plan,
        "top_level_keys": list(case.keys())[:40] if isinstance(case, dict) else [],
        "files": files, "tables": tables,
        "task_md_chars": len(task_md), "task_md_head": task_md[:4000],
    }
    S.write_json(work / "case_summary.json", summary)
    print("READ_CASE case_id=%s question_chars=%d contract_keys=%s data_dict=%s files=%d tables=%d" % (
        summary["case_id"], len(question), ",".join(summary["output_contract"].keys()) or "-",
        "yes" if summary["data_dictionary"] else "no", len(files), len(tables)))
    for f in files:
        print("  file=%s bytes=%d %s" % (f["file"], f["bytes"],
                                         ("columns=" + ",".join(f.get("columns", [])[:12])) if f.get("columns")
                                         else ("sqlite_tables=" + ",".join(f.get("sqlite_tables", {}).keys())
                                               if f.get("sqlite_tables") else "")))
    for t in tables:
        print("  table=%s kind=%s rows=%d columns=%s" % (t["name"], t["kind"], t["n_rows"], ",".join(t["columns"][:15])))
    if hints:
        print("  hints=%s" % json.dumps(hints, ensure_ascii=False)[:300])
    if plan:
        print("  analysis_plan_hint=%s" % json.dumps(plan, ensure_ascii=False)[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
