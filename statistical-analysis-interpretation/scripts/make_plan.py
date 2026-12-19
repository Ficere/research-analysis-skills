#!/usr/bin/env python3
"""make_plan.py — draft work/analysis_plan.json (the agent reviews/edits it before analyze.py).

Plan contents: dataset source, alpha, multiple-comparison correction, flags, descriptive variables
and a list of analyses (two_group / multi_group / correlation / association / paired / descriptive).
An explicit plan from case.json (analysis_plan / comparisons / tests / outcome+group+predictors) is
normalized first; otherwise a deterministic keyword+coverage auto-plan is drafted and labelled as such.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S


def q_mentions(question, name):
    q = (question or "").lower()
    n = (name or "").lower()
    return n in q or n.replace("_", " ") in q


def levels_of(colinfo):
    return [str(x["value"]) for x in (colinfo.get("levels") or [])]


def norm_entry(entry, cols, warnings, idx):
    """Normalize one explicit analysis entry into plan shape; returns None if unusable."""
    if isinstance(entry, str):
        entry = {"outcome": entry, "kind": "descriptive"}
    if not isinstance(entry, dict):
        return None

    def pick(*keys):
        for k in keys:
            if entry.get(k) not in (None, "", []):
                return entry[k]
        return None

    def colname(v):
        if isinstance(v, list):
            v = v[0] if v else None
        return str(v) if isinstance(v, (str, int)) and str(v) in cols else None

    outcome = colname(pick("outcome", "outcome_variable", "target", "response", "y", "variable", "column"))
    group = colname(pick("group", "group_column", "by", "grouping", "factor", "x"))
    x = colname(pick("x", "var_x", "predictor_x", "first"))
    y = colname(pick("y", "var_y", "outcome", "response"))
    before = colname(pick("before", "pre", "time1", "x1"))
    after = colname(pick("after", "post", "time2", "x2"))
    predictors = [colname(p) for p in S.as_list(pick("predictors", "predictor", "covariates", "features", "columns"))]
    predictors = [p for p in predictors if p]
    groups = pick("groups", "levels", "group_values", "compare")
    if isinstance(groups, str):
        groups = [groups]
    groups = [str(g) for g in groups] if isinstance(groups, list) else None
    kind = str(pick("kind", "type", "analysis_type", "method") or "").lower()
    test = pick("test", "test_type", "method")
    if isinstance(test, str):
        test = test.strip().lower()
    else:
        test = None
    if kind in ("", "auto"):
        if before and after:
            kind = "paired"
        elif x and y and outcome is None and not group:
            gx = cols.get(x, {})
            gy = cols.get(y, {})
            if gx.get("dtype") == "numeric" and gy.get("dtype") == "numeric":
                kind = "correlation"
            elif gx.get("dtype") == "categorical" and gy.get("dtype") == "categorical":
                kind = "association"
            else:
                kind = "two_group"
                group, outcome = x, y
        elif group and outcome:
            lv = levels_of(cols.get(group, {}))
            kind = "two_group" if (len(groups or lv) == 2) else "multi_group"
        elif outcome or predictors:
            kind = "descriptive"
        else:
            kind = "descriptive"
    if kind == "correlation":
        x = x or outcome
        y = y if y != x else (predictors[0] if predictors else None)
        if not (x and y and x in cols and y in cols):
            warnings.append("analysis %d correlation missing x/y columns — skipped" % idx)
            return None
        return {"analysis_id": "A%d" % idx, "kind": "correlation", "x": x, "y": y, "outcome": y,
                "test": test, "paired": False, "focus": True, "label": "%s vs %s" % (x, y),
                "reason": "explicit case plan", "question_match": []}
    if kind == "association":
        x = x or outcome
        y = y if y != x else (predictors[0] if predictors else None)
        if not (x and y and x in cols and y in cols):
            warnings.append("analysis %d association missing x/y columns — skipped" % idx)
            return None
        return {"analysis_id": "A%d" % idx, "kind": "association", "x": x, "y": y, "outcome": y,
                "test": test, "paired": False, "focus": True, "label": "%s x %s" % (x, y),
                "reason": "explicit case plan", "question_match": []}
    if kind == "paired":
        if before and after:
            x, y = before, after
        if not (x and y and x in cols and y in cols):
            warnings.append("analysis %d paired missing before/after columns — skipped" % idx)
            return None
        return {"analysis_id": "A%d" % idx, "kind": "paired", "x": x, "y": y, "outcome": y,
                "test": test, "paired": True, "focus": True, "label": "%s vs %s (paired)" % (x, y),
                "reason": "explicit case plan", "question_match": []}
    if kind in ("two_group", "multi_group", "group_compare", "group_comparison"):
        if not (group and outcome and group in cols and outcome in cols):
            warnings.append("analysis %d group comparison missing group/outcome — skipped" % idx)
            return None
        if kind == "group_compare":
            kind = "group_comparison"
        kind = "two_group" if (kind == "group_comparison" and len(groups or levels_of(cols[group])) == 2) else kind
        if kind == "group_comparison":
            kind = "multi_group"
        return {"analysis_id": "A%d" % idx, "kind": kind, "outcome": outcome, "group": group,
                "groups": groups, "test": test, "paired": False, "focus": True,
                "label": "%s by %s" % (outcome, group), "reason": "explicit case plan", "question_match": []}
    if kind == "descriptive":
        return {"analysis_id": "A%d" % idx, "kind": "descriptive", "outcome": outcome or (predictors[0] if predictors else None),
                "columns": [c for c in ([outcome] + predictors) if c], "test": None, "paired": False,
                "focus": True, "label": "descriptive: %s" % (outcome or ",".join(predictors) or "dataset"),
                "reason": "explicit case plan", "question_match": []}
    warnings.append("analysis %d has unknown kind '%s' — skipped" % (idx, kind))
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    summary = S.read_json(w / "case_summary.json") or {}
    dataset = S.read_json(w / "dataset.json") or {}
    if not dataset.get("rows"):
        print("PLAN_WARN no dataset rows; writing empty plan")
    cols = {c["name"]: c for c in (dataset.get("columns") or [])}
    hints = summary.get("analysis_hints") or {}
    question = summary.get("question") or ""
    alpha = 0.05
    for k in ("alpha", "significance_level"):
        if isinstance(hints.get(k), (int, float)):
            alpha = float(hints[k])
    correction = str(hints.get("correction") or hints.get("multiple_comparison") or "holm").lower()
    if correction not in ("holm", "bh", "none"):
        correction = "holm"
    seed = int(hints.get("seed") or S.SEED)
    dedup = hints.get("dedup", hints.get("drop_duplicates", True))
    exclude_outliers = bool(hints.get("exclude_outliers", False))
    warnings = []
    analyses = []
    explicit = summary.get("analysis_plan_hint") or hints.get("comparisons") or hints.get("tests") or hints.get("analyses")
    idx = 0
    if explicit:
        entries = explicit
        if isinstance(explicit, dict):
            for k in ("analyses", "comparisons", "tests", "items"):
                if isinstance(explicit.get(k), list):
                    entries = explicit[k]
                    break
            else:
                entries = [explicit]
        if not isinstance(entries, list):
            entries = [entries]
        for e in entries:
            idx += 1
            n = norm_entry(e, cols, warnings, idx)
            if n:
                analyses.append(n)
        # explicit outcome/group/predictors hints (not already covered)
        if not analyses:
            outcome = hints.get("outcome") or hints.get("outcome_variable") or hints.get("target")
            group = hints.get("group") or hints.get("group_column") or hints.get("grouping")
            if outcome and group:
                idx += 1
                n = norm_entry({"outcome": outcome, "group": group, "groups": hints.get("groups")}, cols, warnings, idx)
                if n:
                    analyses.append(n)
    if not analyses:
        # ---- auto plan
        num_cols = [c["name"] for c in dataset.get("columns", [])
                    if c["dtype"] == "numeric" and not c.get("excluded_from_analysis")]
        cat_cols = [c["name"] for c in dataset.get("columns", [])
                    if c["dtype"] == "categorical" and not c.get("excluded_from_analysis")
                    and 2 <= len(levels_of(c)) <= 8]
        q = question.lower()
        compare_cue = any(w in q for w in ("compare", "comparison", "difference", "differ", "between", "group",
                                           "across", "versus", " vs ", "影响", "差异", "比较", "组间", "不同"))
        corr_cue = any(w in q for w in ("correlation", "relationship", "associate", "association", "relate", "相关", "关系"))
        assoc_cue = any(w in q for w in ("association", "contingency", "proportion", "rate", "分布", "关联", "比例"))
        # scatter pair
        num_analysis = [c["name"] for c in dataset.get("columns", []) if c["dtype"] == "numeric"]
        pairs = []
        for i in range(len(num_analysis)):
            for j in range(i + 1, len(num_analysis)):
                x, y = num_analysis[i], num_analysis[j]
                score = 0.0
                nx, ny = q_mentions(question, x), q_mentions(question, y)
                if nx and ny:
                    score += 4
                elif nx or ny:
                    score += 1.5
                if corr_cue:
                    score += 0.5
                # rank by |pearson| quickly on complete pairs
                xv = [r.get(x) for r in dataset["rows"]]
                yv = [r.get(y) for r in dataset["rows"]]
                r = S.pearson(xv, yv)
                if r.get("valid"):
                    score += 1.5 * abs(r["r"])
                if score > 0:
                    pairs.append((score, x, y))
        pairs.sort(key=lambda t: (-t[0], t[1], t[2]))
        for score, x, y in pairs[:5]:
            idx += 1
            analyses.append({"analysis_id": "A%d" % idx, "kind": "correlation", "x": x, "y": y, "outcome": y,
                             "test": None, "paired": False, "focus": score >= 3.5, "label": "%s vs %s" % (x, y),
                             "reason": "auto: keyword + |r| ranking (score %.2f)" % score,
                             "question_match": [c for c in (x, y) if q_mentions(question, c)]})
        # group comparisons
        cands = []
        for cat in cat_cols:
            lv = levels_of(cols[cat])
            for num in num_analysis:
                if num == cat:
                    continue
                counts = [r.get(cat) for r in dataset["rows"] if r.get(cat) is not None]
                lv_counts = {l: counts.count(l) for l in lv}
                if sum(1 for v in lv_counts.values() if v >= 3) < 2:
                    continue
                score = 0.0
                if q_mentions(question, cat):
                    score += 2.0
                if q_mentions(question, num):
                    score += 2.0
                if compare_cue:
                    score += 0.75
                # between-group variance share of outcome
                groups = [[r.get(num) for r in dataset["rows"] if r.get(cat) == l and r.get(num) is not None] for l in lv]
                a_ = S.anova_f(groups)
                if a_.get("valid"):
                    score += 1.0 * (a_.get("eta_squared") or 0)
                if score > 0:
                    cands.append((score, cat, num, lv))
        cands.sort(key=lambda t: (-t[0], t[1], t[2]))
        for score, cat, num, lv in cands[:6]:
            idx += 1
            kind = "two_group" if len(lv) == 2 else "multi_group"
            analyses.append({"analysis_id": "A%d" % idx, "kind": kind, "outcome": num, "group": cat,
                             "groups": None, "test": None, "paired": False, "focus": score >= 3.0,
                             "label": "%s by %s" % (num, cat),
                             "reason": "auto: keyword + group coverage / eta2 ranking (score %.2f)" % score,
                             "question_match": [c for c in (cat, num) if q_mentions(question, c)]})
        # categorical associations
        acands = []
        for i in range(len(cat_cols)):
            for j in range(i + 1, len(cat_cols)):
                x, y = cat_cols[i], cat_cols[j]
                score = 0.0
                if q_mentions(question, x):
                    score += 2.0
                if q_mentions(question, y):
                    score += 2.0
                if assoc_cue or corr_cue:
                    score += 0.5
                if score > 0:
                    acands.append((score, x, y))
        acands.sort(key=lambda t: (-t[0], t[1], t[2]))
        for score, x, y in acands[:3]:
            idx += 1
            analyses.append({"analysis_id": "A%d" % idx, "kind": "association", "x": x, "y": y, "outcome": y,
                             "test": None, "paired": False, "focus": score >= 3.0, "label": "%s x %s" % (x, y),
                             "reason": "auto: keyword + categorical coverage (score %.2f)" % score,
                             "question_match": [c for c in (x, y) if q_mentions(question, c)]})
        # explicit outcome/group hints even if auto produced others
        outcome = hints.get("outcome") or hints.get("outcome_variable") or hints.get("target")
        group = hints.get("group") or hints.get("group_column") or hints.get("grouping")
        if outcome and group:
            idx += 1
            n = norm_entry({"outcome": outcome, "group": group, "groups": hints.get("groups")}, cols, warnings, idx)
            if n:
                analyses.insert(0, n)

    # descriptive columns
    num_all = [c["name"] for c in dataset.get("columns", []) if c["dtype"] == "numeric" and not c.get("excluded_from_analysis")]
    cat_all = [c["name"] for c in dataset.get("columns", []) if c["dtype"] == "categorical" and not c.get("excluded_from_analysis")]
    plan = {
        "schema": "statistical-analysis-plan/1.0", "case_id": summary.get("case_id") or "unknown",
        "question": question,
        "dataset_source": dataset.get("source") or {},
        "alpha": alpha, "correction": correction, "seed": seed,
        "flags": {"dedup": bool(dedup), "exclude_outliers": bool(exclude_outliers),
                  "missing_policy": "available-case per analysis (no imputation); dropped rows are counted and reported"},
        "descriptives": {"numeric": num_all, "categorical": cat_all},
        "analyses": analyses,
        "warnings": warnings,
        "notes": ["explicit analyses come from case.json analysis_plan/comparisons/tests/outcome+group hints; "
                  "auto analyses are keyword+coverage drafts and must be reviewed",
                  "edit this file (add/remove analyses, set test, groups, paired, flags) and rerun analyze.py",
                  "if no hypothesis/group is specified, descriptive statistics are still produced"],
    }
    S.write_json(w / "analysis_plan.json", plan)
    print("PLAN analyses=%d kinds=%s focus=%d alpha=%s correction=%s descriptives=%d numeric/%d categorical" % (
        len(analyses), ",".join(sorted({x["kind"] for x in analyses})) or "-",
        sum(1 for x in analyses if x.get("focus")), alpha, correction, len(num_all), len(cat_all)))
    for x in analyses:
        print("  %s [%s] %s (focus=%s)" % (x["analysis_id"], x["kind"], x.get("label", ""), x.get("focus")))
    if warnings:
        for wmsg in warnings[:5]:
            print("  PLAN_WARN " + wmsg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
