#!/usr/bin/env python3
"""Gate + assemble /app/output for the Results & Discussion writing skill.

Runs check_draft.py; on PASS writes the clean sections + evidence/claims ledger and
result.json (case_id + every output_contract field). Refuses to write result.json on FAIL
unless --skip-gate (then status=partial and errors are recorded).

Usage: python3 finalize.py --work /app/work --out /app/output
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import now_iso, read_json, write_json, write_text  # noqa: E402


def split_sections(clean):
    out = {"preamble": [], "results": [], "discussion": []}
    cur = "preamble"
    for line in clean.splitlines():
        m = re.match(r"^(#{1,6})\s*(.+?)\s*#*\s*$", line)
        if m:
            h = m.group(2)
            if re.search(r"(^|\b)(results?|findings?|结果)(\b|$)", h, re.I):
                cur = "results"
            elif re.search(r"(^|\b)(discussion|讨论)(\b|$)", h, re.I):
                cur = "discussion"
            elif re.search(r"(abstract|introduction|methods?|conclusion)", h, re.I):
                cur = "preamble"
            # keep the heading in the part
            out[cur].append(line)
            continue
        out[cur].append(line)
    return {k: "\n".join(v).strip() + ("\n" if v else "") for k, v in out.items()}


def map_contract(contract, files):
    rules = [
        (r"case.?id", None),
        (r"discussion|讨论", "discussion.md"),
        (r"results?|结果", "results.md"),
        (r"deliver|document|manuscript|draft|writing|section|章节|文稿|正文", "results_and_discussion.md"),
        (r"evidence|source|map|证据|来源|映射", "evidence_map.json"),
        (r"fact|ledger|事实", "fact_ledger.json"),
        (r"claim|论断", "claims.json"),
        (r"reference|citation|文献|引用", "references_used.json"),
        (r"figure|reading|图", "figure_readings.json"),
        (r"change|log|revision|修改|记录", "change_log.json"),
        (r"check|valid|audit|quality|检查", "audit_report.md"),
    ]
    mapping = {}
    for field, desc in (contract or {}).items():
        if re.search(r"case.?id", field, re.I):
            mapping[field] = {"file": "result.json", "field": "case_id"}
            continue
        target = None
        for pat, f in rules:
            if f and re.search(pat, field, re.I) and f in files:
                target = f
                break
        if target is None:
            target = "results_and_discussion.md" if "results_and_discussion.md" in files else sorted(files)[0]
        mapping[field] = {"file": target, "description": desc}
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--skip-gate", action="store_true")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_draft.py"), "--work", str(work)],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    report = read_json(work / "draft_check.json", default={"ok": False, "errors": ["draft check did not run"], "warnings": []})
    ok = bool(report.get("ok")) and r.returncode == 0
    if not ok and not a.skip_gate:
        print("FINALIZE REFUSED: draft gate failed — fix work/draft.md then re-run (see work/draft_check.json)")
        for e in report.get("errors", [])[:12]:
            print(" -", e)
        return 1
    inv = read_json(work / "inventory.json", default={})
    notes = read_json(work / "writing_notes.json", default={})
    clean = (work / "draft_clean.md").read_text(encoding="utf-8") if (work / "draft_clean.md").exists() else ""
    parts = split_sections(clean)
    write_text(out / "results_and_discussion.md", clean)
    write_text(out / "results.md", parts.get("results", "") or "## Results\n\n(missing)\n")
    write_text(out / "discussion.md", parts.get("discussion", "") or "## Discussion\n\n(missing)\n")
    facts_doc = read_json(work / "facts.json", default={"facts": []})
    write_json(out / "fact_ledger.json", {"case_id": inv.get("case_id", ""), "n_facts": len(facts_doc.get("facts", [])), "facts": facts_doc.get("facts", [])})
    ev = read_json(work / "evidence_map.json", default={})
    ev["case_id"] = inv.get("case_id", ev.get("case_id", ""))
    write_json(out / "evidence_map.json", ev)
    claims = read_json(work / "claims.json", default={})
    write_json(out / "claims.json", {"case_id": inv.get("case_id", ""), "n_claims": claims.get("n_claims", 0), "claims": claims.get("claims", [])})
    fr = read_json(work / "figure_readings.json", default={"readings": [], "skipped_figures": []})
    write_json(out / "figure_readings.json", {"case_id": inv.get("case_id", ""), "readings": fr.get("readings", []), "skipped_figures": fr.get("skipped_figures", [])})
    refs = read_json(work / "references.json", default={"references": []})
    cited = set(ev.get("references_cited", []))
    used = [x for x in refs.get("references", []) if x.get("raw") in cited or any(c in ev.get("citations_all", []) for c in [x.get("raw", "")[:10]])]
    write_json(out / "references_used.json", {"case_id": inv.get("case_id", ""), "all_references": refs.get("references", []),
                                              "citations_in_draft": ev.get("citations_all", []), "resolved_citations": ev.get("references_cited", [])})
    revs = notes.get("revisions") or []
    write_json(out / "change_log.json", {
        "case_id": inv.get("case_id", ""), "generated_at": now_iso(),
        "steps": ["discover_input.py: inventory + output_contract", "read_sources.py: tables, figures, references",
                  "figure_readings.py: figure inspection sheet (Agent-filled) + validation",
                  "extract_facts.py: fact ledger with locators",
                  "Agent: draft.md (Results + Discussion, numbers grounded in facts)",
                  "check_draft.py: number/role/citation/limitation gate",
                  "finalize.py: clean sections + evidence map + result.json"],
        "revisions": revs,
        "human_confirmation_required": notes.get("human_confirmation_required", []),
        "unsourced_numbers": ev.get("unsourced_numbers", []),
        "unresolved": report.get("errors", []) if not ok else [],
    })
    status = "ok" if ok else "partial"
    lims = list(notes.get("limitations", []) or [])
    if not refs.get("references"):
        lims.append("No reference list was found in the input; citations in the draft could not be verified against provided references.")
    if not ok:
        lims.append("Gate failed and --skip-gate was used; see audit_report.md for unresolved errors.")
    aL = [f"# Writing audit — {inv.get('case_id', '')}", "",
          f"- Gate: **{'PASS' if ok else 'FAIL'}** ({len(report.get('errors', []))} errors, {len(report.get('warnings', []))} warnings)",
          f"- Sections: {report.get('sections', {})}",
          f"- Claims: {report.get('claims', 0)}; facts: {report.get('facts', 0)}; references: {report.get('references', 0)}; limitation statements: {report.get('limitations_statements', 0)}; citations in Discussion: {report.get('citations_in_discussion', 0)}",
          f"- Design evidence provided: {report.get('has_design_evidence', False)}", "",
          "## Checks", "",
          "- both Results and Discussion present with substantive text",
          "- every numeric token rounded-matches a fact value/n (or is a figure/table/citation number, reference year, standard threshold, or declared unsourced)",
          "- Results: no causal/mechanistic wording; interpretation verbs flagged; no citations preferred",
          "- significance/null claims require a linked test fact or p/CI",
          "- Discussion: citations resolve to provided references; >=2 limitation statements; causal verbs require design evidence; strong proof wording rejected",
          "- '±' requires an error-bar definition; figures/tables referenced when present", ""]
    if report.get("errors"):
        aL += ["## Gate errors", ""] + [f"- {e}" for e in report["errors"]] + [""]
    if report.get("warnings"):
        aL += ["## Warnings", ""] + [f"- {w}" for w in report["warnings"]] + [""]
    write_text(out / "audit_report.md", "\n".join(aL))
    files = {p.name for p in out.iterdir() if p.is_file()} | {"result.json"}
    contract_map = map_contract(inv.get("output_contract", {}), files)
    result = {
        "case_id": inv.get("case_id", ""), "status": status,
        "deliverables": {"results_and_discussion": "results_and_discussion.md", "results": "results.md", "discussion": "discussion.md",
                         "fact_ledger": "fact_ledger.json", "evidence_map": "evidence_map.json", "claims": "claims.json",
                         "figure_readings": "figure_readings.json", "references_used": "references_used.json",
                         "change_log": "change_log.json", "audit_report": "audit_report.md"},
        "contract_mapping": contract_map,
        "validation": {"ok": ok, "errors": report.get("errors", []), "warnings": report.get("warnings", [])},
        "counts": {"claims": report.get("claims", 0), "facts": report.get("facts", 0), "references": report.get("references", 0),
                   "limitations_statements": report.get("limitations_statements", 0)},
        "limitations": lims, "uncertainties": notes.get("uncertainties", []),
        "run": {"generated_at": now_iso(), "skill": "results-discussion-evidence-writer", "python": sys.version.split()[0]},
    }
    for field, m in contract_map.items():
        if field == "case_id":
            continue
        if field not in result:
            result[field] = m.get("file", "")
    write_json(out / "result.json", result)
    print(f"FINALIZE {'PASS' if ok else 'PARTIAL'}: files={len(list(out.iterdir()))} -> {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
