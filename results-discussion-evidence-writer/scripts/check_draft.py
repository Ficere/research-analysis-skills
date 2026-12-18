#!/usr/bin/env python3
"""Gate for the Results & Discussion draft: number grounding, section roles, citations, limits.

Checks:
  * draft has both a Results and a Discussion section with substantive text
  * every numeric token is grounded in work/facts.json (cell/summary/group/test/metric/
    figure_reading value or n, rounded to the written precision) — or is a figure/table/
    section number, a citation, a reference year, a standard threshold (p<0.05, 95% CI),
    or declared in work/writing_notes.json unsourced_numbers with a reason
  * Results does not draw causal/mechanistic conclusions (error) and avoids interpretation
    verbs (warning); "significant/not significant" needs a linked test/stat fact
  * Discussion cites only provided references; reports >= 2 limitations; causal verbs need
    causal design evidence in writing_notes.design; strong proof wording is rejected
  * ± needs an error-bar definition (SD/SEM/CI/standard deviation/standard error)
  * optional inline fact tags [[F-0001]] link sentences to facts (stripped from output)

Writes work/draft_check.json, work/claims.json, work/evidence_map.json, work/draft_clean.md.
Usage: python3 check_draft.py --work /app/work [--draft work/draft.md]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import read_json, to_number, write_json, write_text  # noqa: E402

NUM_RE = re.compile(r"(?<![A-Za-z0-9_\-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
FACT_TAG_RE = re.compile(r"\[\[\s*(F-\d{4,})\s*\]\]")
FIGREF_RE = re.compile(r"\b(?:Supplementary\s+)?(?:Figure|Fig\.?|Table|Panel|Eq\.?|Equation|Section|Extended\s+Data\s+Fig\.?)\s*[A-Za-z]?\d+[A-Za-z]?", re.I)
CITATION_BRACKET_RE = re.compile(r"\[[0-9,\s;\u2013-]+\]")
CITATION_PAREN_RE = re.compile(r"\((?=[^()]*[A-Za-z])[^()]{0,120}?(?:19|20)\d{2}[a-z]?(?:\s*[;,][^()]{0,120})*\)")
CITATION_AUTHOR_RE = re.compile(r"[A-Z][A-Za-z'\-]+(?:\s+et\s+al\.)?(?:\s+and\s+[A-Z][A-Za-z'\-]+)?\s*,?\s*\((?:19|20)\d{2}[a-z]?\)")
CITATION_AUTHOR_YEAR_RE = re.compile(r"[A-Z][A-Za-z'\-]+(?:\s+et\s+al\.)?\s*,?\s+(?:19|20)\d{2}[a-z]?")
HEADING_RE = re.compile(r"^(#{1,6})\s*(.+?)\s*#*\s*$", re.M)
RESULT_CAUSAL_RE = re.compile(r"\b(because of|because|due to|caused by|causes?|leads? to|led to|results? from|drives?|driven by|mechanism|mechanistic|attributable to|explains?|accounts? for|reveals? (?:that|a mechanism))\b", re.I)
RESULT_INTERP_RE = re.compile(r"\b(suggest|suggests|suggested|indicat(?:e|es|ing|ed)|impl(?:y|ies|ied)|consistent with|may reflect|likely)\b", re.I)
DISC_CAUSAL_RE = re.compile(r"\b(caused by|caused|causes?|drives?|driven by|leads? to|led to|because of|due to|results? from|results? in|demonstrates? causality)\b", re.I)
STRONG_RE = re.compile(r"\b(proves?|proven|demonstrates? conclusively|establishes? (?:that|causality)|confirms? causality|unambiguously proves?)\b", re.I)
SIG_RE = re.compile(r"\b(significant|significantly|non-?significant|not significantly|no significant)\b", re.I)
NULL_RE = re.compile(r"\b(no (?:significant )?(?:difference|effect|change)|did not (?:differ|change)|unchanged|not significantly (?:different|changed))\b", re.I)
LIMIT_RE = re.compile(r"\b(limitation|limitations|limited by|caveat|not (?:be )?generaliz|small sample|single[ -](?:batch|experiment|site|center|cohort)|cannot (?:exclude|rule out|distinguish|be concluded|be determined|establish)|could not (?:exclude|rule out)|no independent (?:batch|biological|replicate|replication)|only one|preliminary|further work is needed|future (?:studies|work))\b", re.I)
ERROR_BAR_RE = re.compile(r"(SD|s\.d\.|SEM|s\.e\.m\.|standard deviation|standard error|95%\s*CI|confidence interval|±\s*(?:SD|SEM))", re.I)
DESIGN_KEYS = re.compile(r"(randomi[sz]ed|controlled|placebo|vehicle|sham|perturb|knockout|knock-out|knockdown|ablation|intervention|dose[- ]response|blinded|blinding|crossover|parallel[- ]group|inhibitor|rescue)", re.I)
STD_THRESHOLDS = {"0.05", "0.01", "0.001", "95", "0"}
SECTION_PATTERNS = {
    "results": re.compile(r"(^|\b)(results?|findings?|结果)(\b|$)", re.I),
    "discussion": re.compile(r"(^|\b)(discussion|讨论)(\b|$)", re.I),
}


def strip_inline(t):
    return re.sub(r"\[\[F-\d{4,}\]\]", "", t)


def numeric_tokens(text):
    out = []
    for m in NUM_RE.finditer(text):
        tok = m.group(0)
        start = m.start()
        prev = text[max(0, start - 12):start]
        nxt = text[m.end():m.end() + 3]
        out.append((tok, prev, nxt))
    return out


def matches(tok, values):
    s = tok.lstrip("+")
    try:
        n = float(s)
    except ValueError:
        return False
    dec = len(s.split(".")[1]) if "." in s else 0
    if "e" in s.lower():
        dec = None
    for v in values:
        try:
            v = float(v)
        except Exception:
            continue
        if dec is None:
            if abs(v - n) <= 1e-9 * max(1.0, abs(n)):
                return True
        else:
            if abs(round(v, dec) - n) <= 10 ** (-dec) * 1e-6 + 1e-12:
                return True
            if abs(round(v * 100, dec) - n) <= 10 ** (-dec) * 1e-6 + 1e-12:
                return True
    return False


def split_sections(text):
    """Return {'preamble':..., 'results':..., 'discussion':...} preserving paragraph text."""
    sections = {"preamble": [], "results": [], "discussion": []}
    cur = "preamble"
    for line in text.splitlines():
        m = HEADING_RE.match(line)
        if m:
            htxt = m.group(2)
            cur = "preamble"
            if SECTION_PATTERNS["results"].search(htxt):
                cur = "results"
            elif SECTION_PATTERNS["discussion"].search(htxt):
                cur = "discussion"
            continue
        sections[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def sentences(text):
    text = re.sub(r"\s+", " ", strip_inline(text)).strip()
    if not text:
        return []
    # protect common abbreviations so "et al. (2020)" is not split into two sentences
    for abbr in ("et al.", "e.g.", "i.e.", "vs.", "Fig.", "Figs.", "No.", "approx.", "cf."):
        text = text.replace(abbr, abbr.replace(".", "\u2024"))
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])", text)
    return [p.replace("\u2024", ".").strip() for p in parts if p.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--draft", default="")
    a = ap.parse_args()
    work = Path(a.work)
    draft_path = Path(a.draft) if a.draft else work / "draft.md"
    errors, warnings = [], []
    draft = draft_path.read_text(encoding="utf-8", errors="replace") if draft_path.exists() else ""
    if not draft.strip():
        errors.append(f"draft missing or empty: {draft_path}")
    facts_doc = read_json(work / "facts.json", default={"facts": []})
    facts = facts_doc.get("facts", [])
    by_id = {f["fact_id"]: f for f in facts}
    refs_doc = read_json(work / "references.json", default={"references": []})
    refs = refs_doc.get("references", [])
    inv = read_json(work / "inventory.json", default={})
    notes = read_json(work / "writing_notes.json", default={})
    figs = read_json(work / "figures.json", default={"figures": []}).get("figures", [])

    fact_values, fact_special = [], []
    for f in facts:
        if f.get("value") is not None:
            fact_values.append(f["value"])
            fact_special.append((f["fact_id"], f["value"], f["type"]))
        if f.get("n") is not None:
            fact_values.append(f["n"])
        for key in ("t", "df", "diff", "p", "first", "last", "slope", "sd"):
            if f.get(key) is not None and isinstance(f[key], (int, float)):
                fact_values.append(f[key])
    ref_years = {str(r.get("year", "")) for r in refs if r.get("year")}
    allow = {}
    for u in notes.get("unsourced_numbers", []) or []:
        if isinstance(u, dict) and u.get("value") is not None and str(u.get("reason", "")).strip():
            allow[str(u["value"])] = u["reason"]
        else:
            errors.append("writing_notes.unsourced_numbers entries need value + reason")
    design = str(notes.get("design", ""))
    has_design = bool(DESIGN_KEYS.search(design))

    sections = split_sections(draft)
    sec_text = {"results": sections["results"], "discussion": sections["discussion"]}
    word_count = {k: len(re.findall(r"[A-Za-z0-9]+", v)) for k, v in sec_text.items()}
    if word_count["results"] < 30:
        errors.append(f"Results section too short ({word_count['results']} words) — write the observed findings")
    if word_count["discussion"] < 40:
        errors.append(f"Discussion section too short ({word_count['discussion']} words) — interpret, compare, delimit")
    if not sections["results"] and not any("Results" in e for e in errors):
        errors.append("Results section not found (use a heading such as '## Results' or '## 3. Results')")
    if not sections["discussion"]:
        errors.append("Discussion section not found (use a heading such as '## Discussion' or '## 4. Discussion')")

    claims, unsourced_log = [], []
    stat_fact_ids = {f["fact_id"] for f in facts if f["type"] in ("test", "stat") or "p" in f.get("metric", "").lower() or f.get("p") is not None}
    cited_authors_years = []

    for sec in ("results", "discussion"):
        text = sec_text[sec]
        for si, sent in enumerate(sentences(text)):
            raw_sent = re.sub(r"\s+", " ", sent).strip()
            tags = FACT_TAG_RE.findall(raw_sent)
            for t in tags:
                if t not in by_id:
                    errors.append(f"{sec} sentence {si+1}: inline fact tag {t} not in facts.json")
            cleaned = strip_inline(raw_sent)
            # collect citations before removing
            cites = CITATION_BRACKET_RE.findall(cleaned) + CITATION_AUTHOR_RE.findall(cleaned) + CITATION_AUTHOR_YEAR_RE.findall(cleaned) + CITATION_PAREN_RE.findall(cleaned)
            # de-duplicate while keeping order; drop bracketed/paren fragments that are substrings of a fuller citation
            dedup = []
            for c in cites:
                if c in dedup:
                    continue
                if any(c != d and c in d for d in cites):
                    continue
                dedup.append(c)
            cites = dedup
            num_text = cleaned
            num_text = FIGREF_RE.sub(" ", num_text)
            num_text = CITATION_AUTHOR_RE.sub(" ", num_text)
            num_text = CITATION_AUTHOR_YEAR_RE.sub(" ", num_text)
            num_text = CITATION_PAREN_RE.sub(" ", num_text)
            num_text = CITATION_BRACKET_RE.sub(" ", num_text)
            toks = numeric_tokens(num_text)
            matched_fids = set(tags)
            grounded_nums = []
            for tok, prev, nxt in toks:
                tv = tok.lstrip("+")
                if matches(tok, fact_values):
                    # link facts whose value matches
                    for fid, val, ftype in fact_special:
                        if matches(tok, [val]):
                            matched_fids.add(fid)
                    grounded_nums.append(tv)
                    continue
                if tv in allow:
                    unsourced_log.append({"section": sec, "sentence": si + 1, "value": tv, "reason": allow[tv]})
                    continue
                if tv in ref_years and re.search(r"(19|20)\d{2}", tv):
                    continue
                if tv in STD_THRESHOLDS or (tv == "100" and "%" in nxt):
                    continue
                # section / list numbering at start of line, e.g. "1." or "3.2"
                if re.match(r"^\s*\d+(\.\d+)*[.)]?", raw_sent) and raw_sent.strip().startswith(tv):
                    continue
                errors.append(f"{sec} sentence {si+1}: number {tok} is not grounded in any fact; cite a real fact value or declare it in writing_notes.unsourced_numbers — context: {raw_sent[:140]!r}")
            # checks per section
            if sec == "results":
                m = RESULT_CAUSAL_RE.search(cleaned)
                if m:
                    errors.append(f"results sentence {si+1}: causal/mechanistic wording '{m.group(0)}' belongs in Discussion — state the observation only: {raw_sent[:120]!r}")
                m2 = RESULT_INTERP_RE.search(cleaned)
                if m2 and str(notes.get("results_interpretation_allowed", "")).lower() not in ("true", "1", "yes"):
                    warnings.append(f"results sentence {si+1}: interpretation verb '{m2.group(0)}' — Results should report observations; move interpretation to Discussion")
                if cites:
                    warnings.append(f"results sentence {si+1}: Results cite references {cites[:2]} — citations usually belong in Discussion")
            if sec == "discussion":
                if STRONG_RE.search(cleaned):
                    errors.append(f"discussion sentence {si+1}: over-strong proof wording '{STRONG_RE.search(cleaned).group(0)}' — use hedged language (may/consistent with)")
                m = DISC_CAUSAL_RE.search(cleaned)
                if m and not has_design:
                    errors.append(f"discussion sentence {si+1}: causal wording '{m.group(0)}' without design evidence — hedge it (may contribute to / was associated with) or add writing_notes.design (randomized/controlled/perturbation...)")
            if SIG_RE.search(cleaned) or NULL_RE.search(cleaned):
                linked = [fid for fid in matched_fids if fid in stat_fact_ids]
                if not linked and not re.search(r"\bp\s*[<>=]", cleaned, re.I) and not re.search(r"CI|confidence interval", cleaned, re.I):
                    errors.append(f"{sec} sentence {si+1}: significance/null claim without a linked test fact or p/CI value — cite the test fact or remove 'significant': {raw_sent[:140]!r}")
            claims.append({
                "claim_id": f"C-{len(claims)+1:04d}", "section": sec, "sentence_no": si + 1,
                "sentence": cleaned, "fact_ids": sorted(matched_fids), "numbers": grounded_nums,
                "citations": cites, "flags": {"significant": bool(SIG_RE.search(cleaned)), "null": bool(NULL_RE.search(cleaned)),
                                               "causal": bool((RESULT_CAUSAL_RE if sec == "results" else DISC_CAUSAL_RE).search(cleaned)),
                                               "limitation": bool(LIMIT_RE.search(cleaned))},
            })
            cited_authors_years += cites

    # citations vs provided references
    cited_resolved = []
    if refs:
        for c in cited_authors_years:
            ok = False
            for r in refs:
                raw = str(r.get("raw", "")) + " " + str(r.get("authors", ""))
                for m in re.findall(r"[A-Z][A-Za-z'\-]+", c):
                    if len(m) > 2 and m in raw and (str(r.get("year", "")) in c if r.get("year") else True):
                        ok = True
                        break
                if ok:
                    break
            # bracket numeric citations: check index within range or ref id
            nums = re.findall(r"\d+", c) if c.startswith("[") else []
            if nums:
                for n in nums:
                    if any(str(r.get("ref_id")) == n for r in refs) or (1 <= int(n) <= len(refs)):
                        ok = True
            if ok:
                cited_resolved.append(c)
            else:
                errors.append(f"citation {c!r} does not match any provided reference — use author-year or [n] from work/references.json")
        disc_claims = [c for c in claims if c["section"] == "discussion"]
        n_disc_cites = sum(len(c["citations"]) for c in disc_claims)
        if n_disc_cites == 0:
            errors.append("Discussion has no citation — compare your findings with the provided references (author-year or [n])")
    else:
        if any(c for c in claims if c["section"] == "discussion" and c["citations"]):
            warnings.append("Discussion cites references but no reference list was found in the input — cannot verify citations")

    # limitations
    n_lim = sum(1 for c in claims if c["section"] == "discussion" and c["flags"]["limitation"])
    if n_lim < 2:
        errors.append(f"Discussion reports {n_lim} limitation statement(s) — write at least two concrete limitations (design/sample/measurement/statistics)")
    # error-bar definition
    if "±" in draft and not ERROR_BAR_RE.search(draft):
        errors.append("draft uses '±' but never defines the error bar (SD / SEM / 95% CI) — define it in Results or the figure caption")
    # figures mentioned
    if figs:
        if not re.search(r"(Figure|Fig\.?|Table)", draft):
            warnings.append("input has figures/tables but the draft never refers to a Figure/Table — cite figure/table numbers")
    # unit sanity: units from facts that are used in claims should appear
    used_fids = {fid for c in claims for fid in c["fact_ids"]}
    missing_unit = []
    for fid in used_fids:
        f = by_id.get(fid)
        if f and f.get("unit") and f["unit"] not in ("%", "p") and f["unit"] not in draft and f["unit"].replace(" ", "") not in draft.replace(" ", ""):
            missing_unit.append(f"{fid}:{f['unit']}")
    if missing_unit:
        warnings.append(f"facts with units referenced by numbers but unit text not found in draft: {sorted(set(missing_unit))[:8]}")

    # cleanup and outputs
    clean = strip_inline(draft)
    write_text(work / "draft_clean.md", clean)
    claims_out = {"n_claims": len(claims), "claims": claims, "cs": {"errors": errors, "warnings": warnings}}
    write_json(work / "claims.json", claims_out)
    ev = {
        "case_id": inv.get("case_id", ""),
        "by_fact": {},
        "by_claim": {c["claim_id"]: c["fact_ids"] for c in claims},
        "references_cited": sorted(set(cited_resolved)),
        "citations_all": sorted(set(cited_authors_years)),
        "unsourced_numbers": unsourced_log,
        "figure_readings": read_json(work / "figure_readings.json", default={}).get("readings", []),
        "facts_used": sorted(used_fids),
    }
    for c in claims:
        for fid in c["fact_ids"]:
            ev["by_fact"].setdefault(fid, []).append(c["claim_id"])
    write_json(work / "evidence_map.json", ev)
    report = {
        "ok": not errors, "errors": errors, "warnings": warnings,
        "sections": {k: {"words": word_count[k], "chars": len(sec_text[k])} for k in sec_text},
        "claims": len(claims), "facts": len(facts), "references": len(refs),
        "limitations_statements": n_lim, "citations_in_discussion": sum(len(c["citations"]) for c in claims if c["section"] == "discussion"),
        "has_design_evidence": has_design, "draft": str(draft_path),
    }
    write_json(work / "draft_check.json", report)
    print(f"DRAFT CHECK {'PASS' if not errors else 'FAIL'}: claims={len(claims)} words={word_count} errors={len(errors)} warnings={len(warnings)}")
    for e in errors[:25]:
        print(" -", e)
    for w in warnings[:12]:
        print(" ~", w)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
