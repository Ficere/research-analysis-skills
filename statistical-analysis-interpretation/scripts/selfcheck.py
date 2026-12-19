#!/usr/bin/env python3
"""selfcheck.py — end-to-end self-check on a synthetic statistical-analysis case (no hidden data).

Builds a synthetic /input (CSV with 3 groups, a missing-value pattern, an exact duplicate row, an
outlier, numeric-as-string units, an id column, a correlated covariate, a 2x2 categorical association;
explicit analysis plan + data dictionary + contract), runs the whole pipeline, asserts cleaning,
test selection, effect sizes/CIs, multiple-comparison adjustment, figures, contract mapping and
validator, then runs negative validation cases, an honest-failure empty case and a SQLite case.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent
sys.path.insert(0, str(SD))
import statlib as S  # noqa: E402

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:260]) if (detail and not ok) else ""))


def make_rows():
    rows = []
    for gi, g in enumerate(["A", "B", "C"]):
        for i in range(20):
            idx = gi * 20 + i + 1
            base = {"A": 10.0, "B": 13.0, "C": 16.0}[g]
            noise = ((i * 7 + gi * 3) % 11 - 5) * 0.25
            y = base + i * 0.08 + noise
            x1 = 0.8 * y + ((i * 5 + gi) % 7 - 3) * 0.3
            x2 = float((i * 13 + gi * 5) % 17 + 1)
            cat = "high" if i % 2 == 0 else "low"
            resp = "yes" if ((cat == "high" and i % 5 != 0) or (cat == "low" and i % 5 == 3)) else "no"
            row = {"id": idx, "group": g, "y": round(y, 3), "x1": round(x1, 3), "x2": x2, "cat": cat, "resp": resp}
            if g == "C" and i == 19:
                row["y"] = 50.0
                row["x1"] = 40.2
            if g == "A" and i == 0:
                row["y"] = None
            if g == "B" and i == 1:
                row["y"] = None
            if g == "C" and i == 2:
                row["x1"] = None
            rows.append(row)
    return rows


def write_csv(path: Path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in columns})


def build_case(input_dir: Path, rows):
    S.ensure_dir(input_dir)
    cols = ["id", "group", "y", "x1", "x2", "cat", "resp"]
    write_csv(input_dir / "data.csv", rows, cols)
    case = {
        "case_id": "SYN-STAT-01",
        "title": "Synthetic statistical-analysis selfcheck (not a real benchmark case)",
        "research_question": "Does outcome y differ between groups A and B, and across A/B/C? Is x1 correlated with y, "
                             "and is cat associated with resp?",
        "data_file": "data.csv",
        "alpha": 0.05, "correction": "holm", "seed": 20240101, "id_column": "id",
        "data_dictionary": {
            "id": {"description": "row identifier", "type": "id"},
            "group": {"description": "experimental group", "type": "categorical", "allowed_values": ["A", "B", "C"]},
            "y": {"description": "primary outcome score", "unit": "score", "type": "numeric", "range": [0, 100]},
            "x1": {"description": "correlated covariate", "unit": "units", "type": "numeric"},
            "x2": {"description": "unrelated covariate", "unit": "units", "type": "numeric"},
            "cat": {"description": "categorical factor", "type": "categorical", "allowed_values": ["low", "high"]},
            "resp": {"description": "binary response", "type": "categorical", "allowed_values": ["no", "yes"]},
        },
        "analysis_plan": [
            {"analysis_id": "A1", "kind": "two_group", "outcome": "y", "group": "group", "groups": ["A", "B"]},
            {"analysis_id": "A2", "kind": "multi_group", "outcome": "y", "group": "group"},
            {"analysis_id": "A3", "kind": "correlation", "x": "x1", "y": "y"},
            {"analysis_id": "A4", "kind": "association", "x": "cat", "y": "resp"},
        ],
        "output_contract": {
            "descriptives": "results/descriptives.json",
            "inferential_tests": "results/inferential_tests.json",
            "effect_sizes": "results/effect_sizes.json",
            "report": "results/report.md",
            "figures": "results/figure_manifest.json",
        },
    }
    S.write_json(input_dir / "case.json", case)
    S.write_text(input_dir / "task.md", "# Synthetic statistical-analysis selfcheck\nClean the data, check assumptions, run the planned tests, report effect sizes and CIs.\n")


def run(script, *args):
    return subprocess.run([sys.executable, str(SD / script)] + list(args), capture_output=True, text=True)


def pipeline(inp, wdir, odir):
    S.ensure_dir(wdir)
    S.ensure_dir(odir)
    steps = [("probe_env.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)]),
             ("read_case.py", ["--input", str(inp), "--work", str(wdir)]),
             ("load_data.py", ["--input", str(inp), "--work", str(wdir)]),
             ("make_plan.py", ["--input", str(inp), "--work", str(wdir)]),
             ("clean_data.py", ["--input", str(inp), "--work", str(wdir)]),
             ("analyze.py", ["--input", str(inp), "--work", str(wdir)]),
             ("make_figures.py", ["--work", str(wdir)]),
             ("assemble_outputs.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)]),
             ("validate_output.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)])]
    for script, extra in steps:
        r = run(script, *extra)
        line = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
        print("  [%s] %s" % (script, line))
        if r.returncode != 0 and script != "validate_output.py":
            print(r.stdout[-1800:])
            print(r.stderr[-1800:])
            return script, r
        if script == "validate_output.py":
            return script, r
    return "done", None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    base = Path(a.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    inp, wdir, odir = base / "input", base / "work", base / "output"
    rows = make_rows()
    rows.append(dict(rows[0]))  # exact duplicate row
    S.ensure_dir(inp)
    build_case(inp, rows)
    script, r = pipeline(inp, wdir, odir)
    if script != "validate_output.py" or r is None:
        check("pipeline_completed", False, "aborted at " + str(script))
        print("RESULT: FAIL (pipeline aborted)")
        return 1
    check("validator_pass", r.returncode == 0, r.stdout[-700:])

    plan = S.read_json(odir / "analysis_plan.json") or {}
    snapshot = S.read_json(odir / "data_snapshot.json") or {}
    cleaning = S.read_json(odir / "cleaning_log.json") or {}
    desc = S.read_json(odir / "descriptives.json") or {}
    tests_doc = S.read_json(odir / "inferential_tests.json") or {}
    effects = S.read_json(odir / "effect_sizes.json") or {}
    figs = S.read_json(odir / "figure_manifest.json") or {}
    repro = S.read_json(odir / "reproducibility.json") or {}
    res = S.read_json(odir / "result.json") or {}
    report = (odir / "statistics_report.md").read_text(encoding="utf-8")
    tests = {t["analysis_id"]: t for t in (tests_doc.get("tests") or [])}

    check("status_ok", res.get("status") == "ok", res.get("status"))
    check("snapshot_source", snapshot.get("source", {}).get("file") == "data.csv"
          and len(snapshot.get("source", {}).get("sha256", "")) == 64)
    check("cleaning_counts", cleaning.get("n_rows_raw") == 61 and cleaning.get("n_rows_analysis") == 60
          and cleaning.get("exact_duplicates", {}).get("count_rows") == 1, (
              cleaning.get("n_rows_raw"), cleaning.get("n_rows_analysis"), cleaning.get("exact_duplicates")))
    check("cleaning_missing", cleaning.get("missing", {}).get("per_column", {}).get("y", {}).get("missing") == 2
          and cleaning["missing"]["per_column"]["x1"]["missing"] == 1)
    check("cleaning_outlier_detected", cleaning.get("outliers", {}).get("y", {}).get("iqr", {}).get("n", 0) >= 1)
    check("dictionary_units", desc.get("numeric", {}).get("y", {}).get("unit") == "score"
          and "score" in (desc.get("numeric", {}).get("y", {}).get("description") or ""))
    check("descriptives_n", desc.get("numeric", {}).get("y", {}).get("n") == 58
          and desc.get("numeric", {}).get("y", {}).get("n_total") == 60,
          (desc.get("numeric", {}).get("y", {}).get("n"), desc.get("numeric", {}).get("y", {}).get("n_total")))

    a1, a2, a3, a4 = tests.get("A1", {}), tests.get("A2", {}), tests.get("A3", {}), tests.get("A4", {})
    check("A1_two_group_selected", a1.get("status") == "ok" and a1.get("method") in (
        "Student t-test", "Welch t-test", "Mann-Whitney U test (normal approximation, tie-corrected, continuity corrected)"),
        a1.get("method"))
    check("A1_significant_large", a1.get("significant") is True and (a1.get("effect_size") or {}).get("value") is not None
          and abs(a1["effect_size"]["value"]) > 0.8, a1.get("effect_size"))
    check("A1_ci_contains_estimate", a1.get("estimate", {}).get("ci_low", 1) <= a1.get("estimate", {}).get("value", 0)
          <= a1.get("estimate", {}).get("ci_high", -1), a1.get("estimate"))
    check("A2_nonparametric_due_to_outlier", a2.get("status") == "ok" and "Kruskal" in (a2.get("method") or ""),
          a2.get("method"))
    check("A2_posthoc_present", len(a2.get("posthoc") or []) == 3 and all(
        p.get("p_adj_holm") is not None for p in a2.get("posthoc", [])), a2.get("posthoc"))
    check("A2_effect_eta_or_epsilon", (a2.get("effect_size") or {}).get("name") == "epsilon_squared"
          and a2["effect_size"].get("value") is not None and a2["effect_size"].get("ci_low") is not None,
          a2.get("effect_size"))
    check("A3_correlation_rank_primary", a3.get("status") == "ok" and (a3.get("method") or "").startswith("Spearman")
          and abs((a3.get("effect_size") or {}).get("value") or 0) > 0.8 and a3.get("significant") is True,
          (a3.get("method"), a3.get("effect_size")))
    check("A3_reports_both_correlations", a3.get("pearson") is not None and a3.get("spearman") is not None)
    check("A4_association_significant", a4.get("status") == "ok" and a4.get("significant") is True
          and (a4.get("effect_size") or {}).get("value", 0) > 0.3, (a4.get("method"), a4.get("effect_size")))
    check("A4_expected_counts_recorded", isinstance(a4.get("chi_square"), dict)
          and a4["chi_square"].get("min_expected") is not None)
    check("multiplicity_a1_a4", a1.get("p_adj_holm") is not None and a2.get("p_adj_holm") is not None
          and a1.get("p_adj_holm") >= a1.get("p_value") and a2.get("p_adj_holm") >= a2.get("p_value"))
    check("effects_file_matches", effects.get("n_effect_sizes") == 4
          and {e["analysis_id"] for e in effects.get("effect_sizes", [])} == {"A1", "A2", "A3", "A4"})
    check("assumptions_present", all(k.get("assumptions", {}).get("normality") is not None for k in tests.values())
          and a2.get("assumptions", {}).get("normality"))
    check("figures_4_svgs", figs.get("n_figures") == 4 and all((odir / f["file"]).exists() for f in figs.get("figures", []))
          and all((odir / f["file"]).read_text(encoding="utf-8").lstrip().startswith("<?xml") for f in figs.get("figures", [])),
          [f["file"] for f in figs.get("figures", [])])
    check("repro_hashes", repro.get("seed") == 20240101 and len(repro.get("scripts") or []) >= 6
          and repro.get("input", {}).get("sha256") == snapshot.get("source", {}).get("sha256"))
    check("contract_mapped", res.get("descriptives") == "results/descriptives.json"
          and res.get("inferential_tests") == "results/inferential_tests.json"
          and res.get("effect_sizes") == "results/effect_sizes.json"
          and res.get("report") == "results/report.md"
          and res.get("figures") == "results/figure_manifest.json",
          {k: res.get(k) for k in ("descriptives", "inferential_tests", "effect_sizes", "report", "figures")})
    check("contract_files_exist", all((odir / p).exists() for p in
          ("results/descriptives.json", "results/inferential_tests.json", "results/effect_sizes.json",
           "results/report.md", "results/figure_manifest.json")))
    check("report_sections", all(w in report for w in ("缺口", "限制", "效应量", "置信区间", "多重比较", "假设",
                                                       "分析 4 个检验", "SYN-STAT-01")))
    check("interpreter_no_causal_claim", "correlation does not imply causation" in (a3.get("interpretation") or "").lower()
          or "相关不等于因果" in report)

    # determinism: rerun full pipeline in a second dir, compare tests + cleaning + effects
    inp2, w2, o2 = base / "input2", base / "work2", base / "out2"
    shutil.copytree(inp, inp2)
    _, r2 = pipeline(inp2, w2, o2)
    t2 = {t["analysis_id"]: t for t in (S.read_json(o2 / "inferential_tests.json") or {}).get("tests", [])}
    check("deterministic_tests", all(json.dumps(tests[k], sort_keys=True) == json.dumps(t2.get(k), sort_keys=True)
                                     for k in tests) and r2 is not None and r2.returncode == 0)

    # negative validation cases
    def mutate_and_validate(tag, mutator):
        d = base / ("neg_" + tag)
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(odir, d)
        mutator(d)
        rr = run("validate_output.py", "--input", str(inp), "--work", str(wdir), "--output", str(d))
        check("negative_" + tag, rr.returncode != 0, rr.stdout[-300:])

    def m_padj(d):
        t = S.read_json(d / "inferential_tests.json")
        t["tests"][0]["p_adj_holm"] = 0.2
        S.write_json(d / "inferential_tests.json", t)

    def m_effect(d):
        t = S.read_json(d / "inferential_tests.json")
        t["tests"][0]["effect_size"] = None
        S.write_json(d / "inferential_tests.json", t)

    def m_contract(d):
        r_ = S.read_json(d / "result.json")
        r_.pop("inferential_tests", None)
        S.write_json(d / "result.json", r_)

    def m_clean_csv(d):
        lines = (d / "clean_data.csv").read_text(encoding="utf-8").splitlines()
        (d / "clean_data.csv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")

    def m_report(d):
        txt = (d / "statistics_report.md").read_text(encoding="utf-8").replace("限制", "xx")
        (d / "statistics_report.md").write_text(txt, encoding="utf-8")

    def m_figure(d):
        (d / "figures" / "fig_a1.svg").unlink()

    def m_desc(d):
        dd = S.read_json(d / "descriptives.json")
        dd["numeric"]["y"]["n"] += 1
        S.write_json(d / "descriptives.json", dd)

    def m_not_testable(d):
        t = S.read_json(d / "inferential_tests.json")
        t["tests"][0]["status"] = "not_testable"
        t["tests"][0]["reason"] = "tampered"
        S.write_json(d / "inferential_tests.json", t)

    for tag, fn in (("p_adj_tampered", m_padj), ("effect_missing", m_effect), ("contract_field_missing", m_contract),
                    ("clean_csv_row_removed", m_clean_csv), ("report_word_missing", m_report),
                    ("figure_missing", m_figure), ("descriptive_n_tampered", m_desc),
                    ("not_testable_with_statistics", m_not_testable)):
        mutate_and_validate(tag, fn)

    # honest failure: empty dataset (header only)
    inpe, we, oe = base / "input_empty", base / "work_empty", base / "out_empty"
    S.ensure_dir(inpe)
    write_csv(inpe / "empty.csv", [], ["id", "group", "y"])
    S.write_json(inpe / "case.json", {"case_id": "SYN-STAT-EMPTY", "question": "Any difference in y by group?",
                                     "data_file": "empty.csv", "output_contract": {"report": "report.md"}})
    S.write_text(inpe / "task.md", "# empty dataset\nNo rows.\n")
    _, re_ = pipeline(inpe, we, oe)
    rese = S.read_json(oe / "result.json") or {}
    check("empty_case_status_failed", rese.get("status") == "failed", rese.get("status"))
    check("empty_case_still_validates", re_ is not None and re_.returncode == 0, re_.stdout[-400:] if re_ else "no run")

    # SQLite database case (auto plan)
    inpdb, wdb, odb = base / "input_db", base / "work_db", base / "out_db"
    S.ensure_dir(inpdb)
    dbp = inpdb / "measurements.sqlite"
    con = sqlite3.connect(str(dbp))
    cur = con.cursor()
    cur.execute("CREATE TABLE measurements (id INTEGER, grp TEXT, outcome REAL, cov1 REAL, cov2 REAL, factor TEXT, response TEXT)")
    for r in make_rows():
        cur.execute("INSERT INTO measurements VALUES (?,?,?,?,?,?,?)", (
            r["id"], r["group"], r["y"], r["x1"], r["x2"], r["cat"], r["resp"]))
    con.commit()
    con.close()
    S.write_json(inpdb / "case.json", {"case_id": "SYN-STAT-DB", "question": "Do outcome values differ by grp?",
                                      "data_file": "measurements.sqlite", "sql": "SELECT * FROM measurements",
                                      "output_contract": {"report": "report.md"}})
    S.write_text(inpdb / "task.md", "# SQLite selfcheck\nAnalyse the measurements table.\n")
    _, rdb = pipeline(inpdb, wdb, odb)
    snapdb = S.read_json(odb / "data_snapshot.json") or {}
    resdb = S.read_json(odb / "result.json") or {}
    check("sqlite_source_loaded", snapdb.get("source", {}).get("kind") == "sqlite"
          and snapdb.get("source", {}).get("table") == "sql" and snapdb.get("n_rows_raw") == 60,
          snapdb.get("source"))
    check("sqlite_validator_pass", rdb is not None and rdb.returncode == 0, rdb.stdout[-400:] if rdb else "no run")
    check("sqlite_status_ok_or_partial", resdb.get("status") in ("ok", "partial") and (resdb.get("counts") or {}).get("tests"),
          resdb.get("status"))

    print("RESULT: %s (%d/%d checks)" % ("PASS" if not FAIL else "FAIL", len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("FAILED: " + ", ".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
