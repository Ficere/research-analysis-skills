#!/usr/bin/env python3
"""validate_output.py — gate the statistical deliverables before submission.

Checks: contract fields and referenced files; input snapshot sha256; cleaning counts (raw, duplicates,
analysed rows, missing per column) against clean_data.csv; descriptive n/n_missing; every test has a
method, statistic, p, effect size, CI, assumptions and interpretation (or an honest not_testable
reason); Holm/BH p-values recomputed from the stored raw p-values; significance flags consistent;
effect-size table matching the tests; figure SVG text files present; report numbers and required
sections; honest status.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

REQUIRED_FILES = ["result.json", "analysis_plan.json", "data_snapshot.json", "cleaning_log.json",
                  "descriptives.json", "assumptions.json", "inferential_tests.json", "effect_sizes.json",
                  "analysis_results.json", "reproducibility.json", "descriptive_table.csv",
                  "tests_table.csv", "clean_data.csv", "figure_manifest.json", "statistics_report.md"]


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})

    for f in REQUIRED_FILES:
        check("file_exists:" + f, (out / f).exists(), str(out / f))

    result = S.read_json(out / "result.json") or {}
    plan = S.read_json(out / "analysis_plan.json") or {}
    snapshot = S.read_json(out / "data_snapshot.json") or {}
    cleaning = S.read_json(out / "cleaning_log.json") or {}
    desc = S.read_json(out / "descriptives.json") or {}
    assumptions = S.read_json(out / "assumptions.json") or {}
    tests_doc = S.read_json(out / "inferential_tests.json") or {}
    effects = S.read_json(out / "effect_sizes.json") or {}
    results_doc = S.read_json(out / "analysis_results.json") or {}
    repro = S.read_json(out / "reproducibility.json") or {}
    figs = S.read_json(out / "figure_manifest.json") or {}
    case_summary = S.read_json(work / "case_summary.json") or {}
    report = (out / "statistics_report.md").read_text(encoding="utf-8", errors="replace") if (out / "statistics_report.md").exists() else ""

    status = result.get("status")
    is_failed = status == "failed"
    tests = tests_doc.get("tests") or []
    ok_tests = [t for t in tests if t.get("status") == "ok"]
    bad_tests = [t for t in tests if t.get("status") != "ok"]

    check("result.case_id", bool(result.get("case_id")), result.get("case_id"))
    check("result.status_enum", status in ("ok", "partial", "failed"), status)
    check("case_id_consistent", snapshot.get("case_id") == result.get("case_id") and
          results_doc.get("case_id") == result.get("case_id") and
          tests_doc.get("case_id") == result.get("case_id"), "snapshot=%s results=%s tests=%s" % (
              snapshot.get("case_id"), results_doc.get("case_id"), tests_doc.get("case_id")))
    contract = case_summary.get("output_contract") or {}
    missing_contract = [k for k in contract if k not in result]
    check("result.output_contract_fields", not missing_contract, "missing=" + ",".join(missing_contract))
    bad_contract = [k for k in contract if k in result and not (out / str(result[k])).exists()]
    check("result.output_contract_files_exist", not bad_contract, "missing=" + ",".join(bad_contract))
    missing_files = [f for f in result.get("files", []) if not (out / f).exists()]
    check("result.listed_files_exist", not missing_files, "missing=" + ",".join(missing_files[:5]))

    # data snapshot
    src = snapshot.get("source") or {}
    check("snapshot.columns_present", bool(snapshot.get("columns")))
    if src.get("file"):
        srcp = inp / src["file"]
        check("snapshot.source_file_exists", srcp.exists(), str(srcp))
        if srcp.exists():
            check("snapshot.sha256_matches_input", S.sha256_file(srcp) == src.get("sha256"),
                  "%s vs %s" % (S.sha256_file(srcp)[:12], str(src.get("sha256"))[:12]))
    else:
        check("snapshot.source_file_exists", False, "no source file")
    check("snapshot.n_rows", snapshot.get("n_rows_raw") == cleaning.get("n_rows_raw"),
          "%s vs %s" % (snapshot.get("n_rows_raw"), cleaning.get("n_rows_raw")))

    # cleaning
    ed = cleaning.get("exact_duplicates") or {}
    n_raw = cleaning.get("n_rows_raw") or 0
    n_after = cleaning.get("n_rows_after_exact_dedup") or 0
    n_analysis = cleaning.get("n_rows_analysis") or 0
    n_dup = ed.get("count_rows") or 0
    removed = "removed" in str(ed.get("action", "")).lower()
    check("cleaning.exact_dup_count", n_after == (n_raw - n_dup if removed else n_raw),
          "raw=%d dup=%d after=%d removed=%s" % (n_raw, n_dup, n_after, removed))
    rows_list = ed.get("rows") or []
    check("cleaning.exact_dup_rows_len", len(rows_list) == n_dup, "%d vs %d" % (len(rows_list), n_dup))
    ar = cleaning.get("analysis_rows") or []
    check("cleaning.analysis_rows_len", len(ar) == n_analysis, "%d vs %d" % (len(ar), n_analysis))
    check("cleaning.analysis_rows_unique_in_range", len(set(ar)) == len(ar) and all(0 <= x < n_raw for x in ar),
          "n=%d" % len(ar))
    miss = cleaning.get("missing") or {}
    per_col = miss.get("per_column") or {}
    check("cleaning.missing_per_column_valid", all(0 <= v.get("missing", 0) <= n_after for v in per_col.values()),
          "n_cols=%d" % len(per_col))
    check("cleaning.complete_plus_incomplete", (miss.get("complete_rows", 0) + miss.get("rows_with_missing", 0)) == n_after,
          "%s+%s vs %s" % (miss.get("complete_rows"), miss.get("rows_with_missing"), n_after))
    check("cleaning.missing_cells_consistent",
          miss.get("missing_cells") == sum(v.get("missing", 0) for c, v in per_col.items()
                                            if v.get("role") not in ("id", "empty")),
          "%s vs %s" % (miss.get("missing_cells"), sum(v.get("missing", 0) for c, v in per_col.items()
                                                        if v.get("role") not in ("id", "empty"))))

    # CSV checks
    try:
        with (out / "clean_data.csv").open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            clean_rows = list(reader)
            clean_cols = reader.fieldnames or []
        check("clean_csv.row_count", len(clean_rows) == n_analysis, "%d vs %d" % (len(clean_rows), n_analysis))
        snap_cols = [c["name"] for c in snapshot.get("columns", [])]
        check("clean_csv.columns_match_snapshot", clean_cols == snap_cols, "%d vs %d" % (len(clean_cols), len(snap_cols)))
    except Exception as ex:  # noqa: BLE001
        check("clean_csv.readable", False, str(ex))
    try:
        with (out / "tests_table.csv").open(encoding="utf-8") as f:
            trows = list(csv.DictReader(f))
        check("tests_csv.row_count", len(trows) == len(tests), "%d vs %d" % (len(trows), len(tests)))
    except Exception as ex:  # noqa: BLE001
        check("tests_csv.readable", False, str(ex))
    try:
        with (out / "descriptive_table.csv").open(encoding="utf-8") as f:
            drows = list(csv.DictReader(f))
        check("desc_csv.row_count", len(drows) == len(desc.get("numeric") or {}) + len(desc.get("categorical") or {}),
              "%d vs %d" % (len(drows), len(desc.get("numeric") or {}) + len(desc.get("categorical") or {})))
    except Exception as ex:  # noqa: BLE001
        check("desc_csv.readable", False, str(ex))

    # descriptives consistency
    bad_desc = []
    for col, st in (desc.get("numeric") or {}).items():
        if st.get("n_total") != n_analysis:
            bad_desc.append((col, "n_total %s != %s" % (st.get("n_total"), n_analysis)))
        if st.get("n", 0) + st.get("n_missing", 0) != st.get("n_total"):
            bad_desc.append((col, "n+missing != n_total"))
        if st.get("n", 0) > 0:
            for k in ("mean", "sd", "median", "q1", "q3"):
                if st.get(k) is None:
                    bad_desc.append((col, "missing " + k))
            if None not in (st.get("min"), st.get("max"), st.get("mean")):
                if not (st["min"] <= st["mean"] <= st["max"]):
                    bad_desc.append((col, "mean outside min/max"))
    for col, st in (desc.get("categorical") or {}).items():
        if st.get("n_total") != n_analysis:
            bad_desc.append((col, "n_total %s != %s" % (st.get("n_total"), n_analysis)))
        if st.get("n", 0) + st.get("n_missing", 0) != st.get("n_total"):
            bad_desc.append((col, "n+missing != n_total"))
        if sum(c.get("n", 0) for c in (st.get("counts") or [])) != st.get("n"):
            bad_desc.append((col, "counts sum != n"))
    check("descriptives.consistent_with_clean_rows", not bad_desc, str(bad_desc[:4]))

    # tests
    ids = [t.get("analysis_id") for t in tests]
    check("tests.unique_ids", len(ids) == len(set(ids)) and all(ids), "n=%d unique=%d" % (len(ids), len(set(ids))))
    check("tests.plan_matches", len(tests) == sum(1 for an in plan.get("analyses", []) if an.get("kind") != "descriptive"),
          "tests=%d plan=%d" % (len(tests), sum(1 for an in plan.get("analyses", []) if an.get("kind") != "descriptive")))
    alpha = tests_doc.get("alpha") if tests_doc.get("alpha") is not None else 0.05
    bad_ok = []
    bad_bad = []
    for t in ok_tests:
        for k in ("method", "method_selection", "statistic", "p_value", "effect_size", "estimate",
                  "assumptions", "interpretation", "n"):
            if t.get(k) in (None, "", {}):
                bad_ok.append((t.get("analysis_id"), "missing " + k))
        if not (isinstance(t.get("p_value"), (int, float)) and 0.0 <= t["p_value"] <= 1.0):
            bad_ok.append((t.get("analysis_id"), "p out of range"))
        es = t.get("effect_size") or {}
        if not (es.get("name") and _num(es.get("value"))):
            bad_ok.append((t.get("analysis_id"), "effect size missing"))
        if es.get("ci_low") is not None and es.get("ci_high") is not None and es["ci_low"] > es["ci_high"]:
            bad_ok.append((t.get("analysis_id"), "effect CI inverted"))
        est = t.get("estimate") or {}
        if est.get("ci_low") is not None and est.get("ci_high") is not None:
            if est["ci_low"] > est["ci_high"]:
                bad_ok.append((t.get("analysis_id"), "estimate CI inverted"))
            if est.get("type") == "mean_difference" and not (est["ci_low"] <= est["value"] <= est["ci_high"]):
                bad_ok.append((t.get("analysis_id"), "mean difference outside its CI"))
        if t.get("significant") != (t["p_value"] < alpha):
            bad_ok.append((t.get("analysis_id"), "significant flag != p<alpha"))
        if t.get("p_adj_holm") is not None and t.get("significant_adj_holm") != (t["p_adj_holm"] < alpha):
            bad_ok.append((t.get("analysis_id"), "significant_adj flag inconsistent"))
        if not t.get("interpretation"):
            bad_ok.append((t.get("analysis_id"), "empty interpretation"))
    for t in bad_tests:
        if not t.get("reason"):
            bad_bad.append((t.get("analysis_id"), "not_testable without reason"))
        if t.get("p_value") is not None or t.get("effect_size"):
            bad_bad.append((t.get("analysis_id"), "not_testable reports statistics"))
        if not t.get("interpretation"):
            bad_bad.append((t.get("analysis_id"), "empty interpretation"))
    check("tests.ok_tests_complete", not bad_ok, str(bad_ok[:4]))
    check("tests.not_testable_honest", not bad_bad, str(bad_bad[:4]))

    # recompute multiplicity
    if ok_tests:
        pvals = [t["p_value"] for t in ok_tests]
        holm = S.adjust_pvalues(pvals, "holm")
        bh = S.adjust_pvalues(pvals, "bh")
        bad_adj = []
        for t, ph, pb in zip(ok_tests, holm, bh):
            if t.get("p_adj_holm") is None or abs(t["p_adj_holm"] - ph) > 1e-9:
                bad_adj.append((t.get("analysis_id"), "holm %s vs %s" % (t.get("p_adj_holm"), ph)))
            if t.get("p_adj_bh") is None or abs(t["p_adj_bh"] - pb) > 1e-9:
                bad_adj.append((t.get("analysis_id"), "bh %s vs %s" % (t.get("p_adj_bh"), pb)))
        check("tests.p_adj_recomputed", not bad_adj, str(bad_adj[:3]))
    else:
        check("tests.p_adj_recomputed", True, "no ok tests")

    # assumptions & effects
    asm = assumptions.get("tests") or []
    asm_ids = [x.get("analysis_id") for x in asm]
    check("assumptions.cover_all_tests", set(asm_ids) == set(ids), "n_asm=%d n_tests=%d" % (len(asm_ids), len(ids)))
    bad_asm = [x.get("analysis_id") for x in asm if x.get("alpha") != alpha or not isinstance(x.get("normality"), list)]
    check("assumptions.fields_present", not bad_asm, str(bad_asm[:4]))
    es_list = effects.get("effect_sizes") or []
    es_by_id = {e.get("analysis_id"): e for e in es_list}
    bad_eff = []
    for t in ok_tests:
        e = es_by_id.get(t.get("analysis_id"))
        if not e:
            bad_eff.append((t.get("analysis_id"), "missing effect entry"))
            continue
        tv = (t.get("effect_size") or {}).get("value")
        if e.get("value") != tv:
            bad_eff.append((t.get("analysis_id"), "effect value mismatch"))
        if not e.get("name") and not e.get("effect_size"):
            bad_eff.append((t.get("analysis_id"), "effect name missing"))
    check("effects.match_tests", not bad_eff, str(bad_eff[:4]))
    check("effects.count", effects.get("n_effect_sizes") == len(es_list), "%s vs %d" % (effects.get("n_effect_sizes"), len(es_list)))
    check("effects.ci_bounds", all((e.get("ci_low") is None or e.get("ci_high") is None or e["ci_low"] <= e["ci_high"]) for e in es_list))

    # figures
    fl = figs.get("figures") or []
    check("figures.count", figs.get("n_figures") == len(fl), "%s vs %d" % (figs.get("n_figures"), len(fl)))
    bad_fig = []
    for f in fl:
        fp = out / f.get("file", "")
        if not fp.exists():
            bad_fig.append((f.get("file"), "missing"))
            continue
        head = fp.read_text(encoding="utf-8", errors="replace")[:200]
        if not (head.lstrip().startswith("<?xml") or head.lstrip().startswith("<svg")):
            bad_fig.append((f.get("file"), "not svg text"))
        if f.get("analysis_id") not in ids:
            bad_fig.append((f.get("file"), "unknown analysis"))
        if not f.get("caption"):
            bad_fig.append((f.get("file"), "no caption"))
    check("figures.valid_text_svgs", not bad_fig, str(bad_fig[:4]))
    check("figures.text_only", all((out / f.get("file", "")).suffix.lower() == ".svg" for f in fl))

    # reproducibility
    check("repro.sha_matches_snapshot", (repro.get("input") or {}).get("sha256") == src.get("sha256"),
          "%s vs %s" % ((repro.get("input") or {}).get("sha256", "")[:12], str(src.get("sha256"))[:12]))
    check("repro.seed_present", repro.get("seed") is not None and results_doc.get("seed") == repro.get("seed"))
    check("repro.scripts_hashed", bool(repro.get("scripts")) and all(len(s.get("sha256", "")) == 64 for s in repro.get("scripts", [])),
          "n=%d" % len(repro.get("scripts") or []))
    check("repro.no_network", repro.get("network_used") is False and bool(repro.get("python")))

    # report
    check("report.has_required_words", all(w in report for w in ("缺口", "限制", "效应量", "置信区间", "多重比较", "假设")) or is_failed,
          "missing words")
    check("report.count_line", ("分析 %d 个检验" % len(tests)) in report or is_failed, "tests=%d" % len(tests))
    check("report.case_id", str(result.get("case_id")) in report or is_failed)
    check("report.alpha", ("alpha=%s" % alpha) in report or is_failed, "alpha=%s" % alpha)
    check("summary.non_empty", bool(result.get("summary")))

    # status honesty
    if status == "ok":
        check("status.ok_requires_rows_and_no_failed_tests", n_analysis > 0 and len(bad_tests) == 0,
              "rows=%d not_testable=%d" % (n_analysis, len(bad_tests)))
        if plan.get("analyses"):
            check("status.ok_requires_tests_when_planned", len(tests) > 0, "tests=%d" % len(tests))
    if status == "partial":
        check("status.partial_explained", len(bad_tests) > 0 or (not tests and bool(plan.get("analyses"))),
              "not_testable=%d tests=%d" % (len(bad_tests), len(tests)))
    if is_failed:
        check("status.failed_requires_no_analysis_rows", n_analysis == 0, "rows=%d" % n_analysis)

    failed = [c for c in checks if not c["ok"]]
    S.write_json(work / "validation.json", {"ok": not failed, "n_checks": len(checks),
                                            "n_failed": len(failed), "checks": checks})
    for c in failed:
        print("FAIL %s :: %s" % (c["check"], c["detail"]))
    if failed:
        print("VALIDATE FAIL (%d/%d checks failed)" % (len(failed), len(checks)))
        return 1
    print("VALIDATE PASS (%d checks)" % len(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
