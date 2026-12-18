#!/usr/bin/env python3
"""End-to-end self-check on three synthetic writing cases (NOT hidden cases).

A: CSV group yields + stats.json + references.json + SVG figure; fill figure readings;
   draft Results + Discussion grounded in facts with inline fact tags; finalize PASS.
B: 3-sheet XLSX time course + numbered reference list (.md) + PNG figure; bracket citations.
C: data only (no references, no figure); Discussion with limitations; warning only.
Negative: invented number, causal Results, causal Discussion without design, significance
without test fact, unknown citation, missing limitations -> all rejected.

Usage: python3 selfcheck.py [--work <dir>]
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import random
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from commonlib import read_json, write_json, write_text  # noqa: E402


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    if r.returncode != 0:
        print("CMD FAILED:", " ".join(args))
        print(r.stdout[-2500:])
        print(r.stderr[-2500:])
    return r


def nfmt(v):
    try:
        v = float(v)
    except Exception:
        return str(v)
    if abs(v) >= 100:
        return f"{v:.1f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.4f}"


def make_xlsx(path, sheets):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        rels = []
        for i, (name, rows) in enumerate(sheets, start=1):
            xr = []
            for r, row in enumerate(rows, start=1):
                cells = []
                for c, val in enumerate(row):
                    ref = f"{chr(65 + c)}{r}"
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc}</t></is></c>')
                xr.append(f'<row r="{r}">' + "".join(cells) + "</row>")
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + "".join(xr) + "</sheetData></worksheet>")
            rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, start=1))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", '<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"></sst>')
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(sheets) + 1)) + "</Types>")


def make_svg(path, title, labels, values):
    from figlib import Canvas
    cv = Canvas(360, 240)
    cv.text(20, 28, title, size=14, weight="bold")
    cv.line(50, 200, 340, 200, stroke="#333333", sw=1)
    cv.line(50, 60, 50, 200, stroke="#333333", sw=1)
    mx = max(values) * 1.15
    for i, (lab, v) in enumerate(zip(labels, values)):
        x = 70 + i * 80
        h = 140 * v / mx
        cv.rect(x, 200 - h, 40, h, fill="#0072B2", stroke="#FFFFFF", sw=0.5, data={"source": f"figure1.png#{lab}", "value": nfmt(v)}, role="data-bar")
        cv.text(x + 20, 214, lab, size=10, anchor="middle")
        cv.text(x + 20, 200 - h - 5, nfmt(v), size=9, anchor="middle", role="value-label")
    Path(path).write_text(cv.to_svg(title=title, desc="synthetic self-check figure"), encoding="utf-8")


def find_fact(facts, metric_sub, ftype=None, nth=0):
    hits = [f for f in facts if metric_sub.lower() in f["metric"].lower() and (ftype is None or f["type"] == ftype)]
    if not hits:
        raise SystemExit(f"fact not found: {metric_sub} / {ftype}")
    return hits[nth]


def facts_for(facts, metric_sub, ftype=None):
    return [f for f in facts if metric_sub.lower() in f["metric"].lower() and (ftype is None or f["type"] == ftype)]


def prep(base, name, make_inputs):
    inp, work, out = base / f"in_{name}", base / f"work_{name}", base / f"out_{name}"
    for d in (inp, work, out):
        if d.exists():
            shutil.rmtree(d)
    inp.mkdir(parents=True)
    work.mkdir()
    make_inputs(inp)
    for script in ("discover_input.py", "read_sources.py", "figure_readings.py"):
        args = [str(HERE / script), "--work", str(work)]
        if script in ("discover_input.py", "read_sources.py"):
            args = [str(HERE / script), "--input", str(inp), "--work", str(work)]
        else:
            args.append("init")
        r = run(args)
        if r.returncode != 0:
            raise SystemExit(f"{script} failed for {name}")
    return inp, work, out


def case_a(base):
    def make(inp):
        rng = random.Random(4)
        with open(inp / "yield.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["group", "replicate", "yield_pct"])
            for g, mu in [("Control", 41.2), ("Low dose", 47.5), ("High dose", 55.8)]:
                for rep in range(1, 7):
                    w.writerow([g, rep, round(mu + rng.gauss(0, 2.0), 2)])
        write_json(inp / "stats.json", {"n_per_group": 6, "anova_p": 0.012, "high_vs_control_p": 0.004,
                                        "effect_size_d": 0.9, "model": "one-way ANOVA + Welch post-hoc (synthetic)"})
        write_json(inp / "references.json", {"references": [
            {"authors": "Smith, J., & Lee, K.", "year": 2020, "title": "Dose-dependent yield gains in microbial culture", "journal": "J. Synth. Biol.", "doi": "10.0000/syn.2020.1"},
            {"authors": "Jones, A.", "year": 2021, "title": "No yield effect of the same additive in a different strain", "journal": "J. Synth. Biol.", "doi": "10.0000/syn.2021.2"},
            {"authors": "Patel, R., & Chen, M.", "year": 2019, "title": "Batch-to-batch variability in shake-flask yield assays", "journal": "Synth. Methods", "doi": "10.0000/syn.2019.3"},
        ]})
        make_svg(inp / "figure1.svg", "Yield by group (synthetic)", ["Control", "Low dose", "High dose"], [41.2, 47.5, 55.8])
        write_json(inp / "case.json", {"case_id": "SYN-W-A", "title": "Writing 10: Results and Discussion from a yield experiment",
                                       "task_instruction": "Write Results and Discussion from yield.csv, stats.json, references.json and figure1. Keep numbers traceable; compare with provided references; state limitations.",
                                       "output_contract": {"case_id": "原样保留", "deliverable": "结果与讨论章节", "evidence_map": "事实/引用映射", "change_log": "修改记录"}})
        write_text(inp / "task.md", "# Synthetic writing case A (not a hidden case)\n")
    inp, work, out = prep(base, "a", make)
    # fill figure readings
    fr = read_json(work / "figure_readings.json")
    fr["readings"] = [{"figure": "figure1.svg", "panel": "A", "description": "Bar chart of yield (%) for Control, Low dose and High dose groups",
                       "axes": {"x": "Group", "y": "Yield", "unit": "%"}, "n": 6, "error_bar": "SD",
                       "value_readings": [{"label": "Control", "value": 41.2, "unit": "%", "where": "panel A, bar 1"},
                                          {"label": "Low dose", "value": 47.5, "unit": "%", "where": "panel A, bar 2"},
                                          {"label": "High dose", "value": 55.8, "unit": "%", "where": "panel A, bar 3"}],
                       "stats": "no significance marks drawn", "source_tool": "read_image", "figures_panels": ["A"], "confidence": "high", "notes": ""}]
    fr["readings"][0]["figures_panels"] = ["A"]
    write_json(work / "figure_readings.json", fr)
    assert run([str(HERE / "figure_readings.py"), "validate", "--work", str(work)]).returncode == 0
    assert run([str(HERE / "extract_facts.py"), "--work", str(work)]).returncode == 0
    facts = read_json(work / "facts.json")["facts"]
    ctrl_mean = find_fact(facts, "yield_pct group=Control mean")
    ctrl_sd = find_fact(facts, "yield_pct group=Control SD")
    ctrl_n = find_fact(facts, "yield_pct group=Control n")
    low_mean = find_fact(facts, "yield_pct group=Low dose mean")
    high_mean = find_fact(facts, "yield_pct group=High dose mean")
    high_sd = find_fact(facts, "yield_pct group=High dose SD")
    high_n = find_fact(facts, "yield_pct group=High dose n")
    pct = find_fact(facts, "yield_pct percent change High dose vs Control")
    p_high = find_fact(facts, "Welch p (High dose vs Control)")
    stats = read_json(inp / "stats.json")
    draft = f"""## Results

Yield increased with dose across the three groups (Figure 1). In the Control group, yield was {nfmt(ctrl_mean['value'])} ± {nfmt(ctrl_sd['value'])}% (mean ± SD, n = {int(ctrl_n['n'])}) [[{ctrl_mean['fact_id']}]] [[{ctrl_sd['fact_id']}]]. The Low dose group reached {nfmt(low_mean['value'])}% [[{low_mean['fact_id']}]], and the High dose group reached {nfmt(high_mean['value'])} ± {nfmt(high_sd['value'])}% (n = {int(high_n['n'])}) [[{high_mean['fact_id']}]] [[{high_sd['fact_id']}]]. The High dose mean was {nfmt(pct['value'])}% higher than Control [[{pct['fact_id']}]], and the Welch test gave p = {nfmt(p_high['value'])} [[{p_high['fact_id']}]]. The reported one-way ANOVA p value was {nfmt(stats['anova_p'])} (stats.json; as reported).

## Discussion

The dose-dependent increase is consistent with Smith et al. (2020), who reported yield gains with the same additive in a related strain. In contrast, Jones et al. (2021) found no yield effect of this additive in a different strain, which may reflect strain or medium differences. Our observations are also compatible with the batch-variability caveat of Patel et al. (2019).

Whether the additive caused the yield increase cannot be concluded from this experiment: all groups were grown in a single batch without an independent perturbation or blinding (design: randomized controlled dose-response was not performed). The association may therefore reflect batch or handling effects, and the Welch p value shown above is screening only.

Several limitations should be noted. First, this single-batch experiment has a small sample size (n = {int(high_n['n'])} per group), so effects in individual groups are imprecise. Second, all conditions were prepared on one day and no independent batch replication was included. Third, the reported ANOVA p value was taken from the provided stats file rather than recomputed here. Further work should repeat the dose series in at least two independent batches with blinded measurement.
"""
    write_text(work / "draft.md", draft)
    write_json(work / "writing_notes.json", {"design": "single-batch, no randomization; dose-response observed",
                                             "error_bar_definition": "SD",
                                             "limitations": ["Single synthetic batch; results are illustrative."],
                                             "unsourced_numbers": [{"value": 0.05, "reason": "conventional significance threshold (not used numerically)"}]})
    r = run([str(HERE / "check_draft.py"), "--work", str(work)])
    assert r.returncode == 0, r.stdout
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out)])
    assert r.returncode == 0, r.stdout
    res = read_json(out / "result.json")
    assert res["status"] == "ok" and res["counts"]["claims"] >= 6
    ev = read_json(out / "evidence_map.json")
    assert ev["facts_used"], "no facts mapped"
    print(f"SELFCHECK case_a: PASS claims={res['counts']['claims']} facts_used={len(ev['facts_used'])} citations={ev['citations_all'][:2]}")
    return work, out, inp


def case_b(base):
    def make(inp):
        rng = random.Random(8)
        sheets = []
        tc = [["time_h", "batch", "remaining_mg_per_L"]]
        for b in ("B1", "B2"):
            for t in [0, 2, 4, 8, 12, 24]:
                tc.append([t, b, round(50 * math.exp(-0.11 * t) + rng.gauss(0, 0.5), 2)])
        summary = [["term", "estimate", "p_value"]]
        summary.append(["decay_rate_per_h", -0.11, 0.0004])
        summary.append(["half_life_h", 6.3, ""])
        make_xlsx(inp / "kinetics.xlsx", [("TimeCourse", tc), ("Summary", summary)])
        write_json(inp / "stats.json", {"n_timepoints": 6, "n_batches": 2, "half_life_h": 6.3, "rate_p": 0.0004})
        write_text(inp / "references.md", "# References\n\n[1] Adams, B. (2018). Hydrolysis kinetics of beta-lactam drugs in buffer. J. Synth. Chem. 12, 100-110.\n[2] Baker, C., & Diaz, E. (2022). Temperature effects on drug degradation in solution. J. Synth. Chem. 16, 45-58.\n[3] Carter, D. (2020). Reporting standards for kinetic half-life estimates. Synth. Rev. 4, 1-9.\n")
        make_svg(inp / "figure2.svg", "Remaining drug over time (synthetic)", ["0", "4", "8", "12", "24"], [50.0, 32.2, 20.8, 13.4, 3.5])
        write_json(inp / "case.json", {"case_id": "SYN-W-B", "title": "Writing 10: Results and Discussion from a kinetics workbook",
                                       "task_instruction": "Write Results and Discussion from kinetics.xlsx, stats.json, references.md and figure2.",
                                       "output_contract": {"case_id": "原样保留", "results_section": "结果段", "discussion_section": "讨论段", "references": "引用列表", "evidence": "证据映射"}})
        write_text(inp / "task.md", "# Synthetic writing case B (not a hidden case)\n")
    inp, work, out = prep(base, "b", make)
    fr = read_json(work / "figure_readings.json")
    fr["readings"] = [{"figure": "figure2.svg", "panel": "A", "description": "Line plot of remaining drug concentration over time (synthetic)",
                       "axes": {"x": "Time", "y": "Remaining drug", "unit": "h / mg per L"}, "n": 6, "error_bar": "none",
                       "value_readings": [{"label": "Batch B1 0h", "value": 50.0, "unit": "mg/L", "where": "panel A, first point"}],
                       "stats": "", "source_tool": "read_image", "figures_panels": ["A"], "confidence": "high", "notes": ""}]
    write_json(work / "figure_readings.json", fr)
    assert run([str(HERE / "figure_readings.py"), "validate", "--work", str(work)]).returncode == 0
    assert run([str(HERE / "extract_facts.py"), "--work", str(work)]).returncode == 0
    facts = read_json(work / "facts.json")["facts"]
    slope = find_fact(facts, "remaining_mg_per_L vs time_h slope")
    t0 = find_fact(facts, "remaining_mg_per_L first value at time_h=0")
    t24 = find_fact(facts, "remaining_mg_per_L last value at time_h=24")
    n_tp = find_fact(facts, "remaining_mg_per_L n", "summary")
    stats = read_json(inp / "stats.json")
    hl = find_fact(facts, "half_life_h")
    draft = f"""## Results

Remaining drug concentration declined over {int(round(n_tp['value']))} time points from 0 to 24 h (Figure 2). The first value at 0 h was {nfmt(t0['value'])} mg/L and the last value at 24 h was {nfmt(t24['value'])} mg/L [[{t0['fact_id']}]] [[{t24['fact_id']}]]. The linear slope across all observations was {nfmt(slope['value'])} mg/L per h [[{slope['fact_id']}]]. The reported half-life in stats.json was {nfmt(hl['value'])} h (as reported).

## Discussion

The gradual decline in remaining drug is consistent with the hydrolysis kinetics described by Adams (2018) and with the temperature-dependent degradation reported by Baker and Diaz (2022). The half-life reported here is in the range expected for beta-lactam hydrolysis at ambient temperature, although the comparison is indirect because our buffer composition differed from that of Adams (2018).

A causal role for temperature cannot be established from this dataset because only one temperature was tested; the observed decline may reflect hydrolysis, precipitation, or adsorption to the vessel. Carter (2020) recommends reporting the fitting window and the number of half-lives covered, which we follow by stating the measured interval.

This study has several limitations. First, only one temperature and one buffer condition were tested, so the temperature dependence cannot be estimated. Second, the measurements come from two batches without independent replicate runs at each time point. Third, the half-life value was taken from the supplied stats file rather than recomputed here. Future work should include at least three temperatures and independent replicates to test the temperature dependence directly.
"""
    write_text(work / "draft.md", draft)
    write_json(work / "writing_notes.json", {"design": "single temperature; no temperature manipulation",
                                             "error_bar_definition": "",
                                             "limitations": ["Synthetic workbook; no replicate runs per time point."]})
    r = run([str(HERE / "check_draft.py"), "--work", str(work)])
    assert r.returncode == 0, r.stdout
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out)])
    assert r.returncode == 0, r.stdout
    res = read_json(out / "result.json")
    assert res["status"] == "ok"
    assert res["results_section"] == "results.md" and res["discussion_section"] == "discussion.md"
    assert (out / "results.md").read_text(encoding="utf-8").startswith("## Results")
    print(f"SELFCHECK case_b: PASS claims={res['counts']['claims']} results_words={read_json(work / 'draft_check.json')['sections']['results']['words']}")
    return work, out, inp


def case_c(base):
    def make(inp):
        rng = random.Random(2)
        with open(inp / "growth.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["strain", "od600"])
            for g, mu in [("WT", 1.20), ("mutant", 0.95)]:
                for i in range(4):
                    w.writerow([g, round(mu + rng.gauss(0, 0.04), 3)])
        write_json(inp / "case.json", {"case_id": "SYN-W-C", "title": "Writing 10: minimal Results and Discussion",
                                       "task_instruction": "Write Results and Discussion from growth.csv; no references are provided.",
                                       "output_contract": {"case_id": "原样保留", "deliverable": "章节文稿", "evidence": "证据映射"}})
        write_text(inp / "task.md", "# Synthetic writing case C (not a hidden case)\n")
    inp, work, out = prep(base, "c", make)
    # no figures -> empty readings file is acceptable (0 figures)
    write_json(work / "figure_readings.json", {"readings": [], "skipped_figures": []})
    assert run([str(HERE / "figure_readings.py"), "validate", "--work", str(work)]).returncode == 0
    assert run([str(HERE / "extract_facts.py"), "--work", str(work)]).returncode == 0
    facts = read_json(work / "facts.json")["facts"]
    wt_m = find_fact(facts, "od600 strain=WT mean")
    wt_sd = find_fact(facts, "od600 strain=WT SD")
    wt_n = find_fact(facts, "od600 strain=WT n")
    mut_m = find_fact(facts, "od600 strain=mutant mean")
    mut_n = find_fact(facts, "od600 strain=mutant n")
    p = find_fact(facts, "Welch p (WT vs mutant)")
    draft = f"""## Results

Final OD600 differed between strains (n = {int(wt_n['n'])} per strain). WT cultures reached {nfmt(wt_m['value'])} ± {nfmt(wt_sd['value'])} (mean ± SD) [[{wt_m['fact_id']}]] [[{wt_sd['fact_id']}]], whereas mutant cultures reached {nfmt(mut_m['value'])} (n = {int(mut_n['n'])}) [[{mut_m['fact_id']}]]. The Welch test gave p = {nfmt(p['value'])} [[{p['fact_id']}]].

## Discussion

The lower final OD600 in the mutant is consistent with a growth defect, but this experiment cannot separate a growth-rate effect from a lower carrying capacity. Because only one medium and one plate were used, the difference may also reflect well-positioning or inoculum variation.

This study has two main limitations. First, the sample size is small (n = {int(wt_n['n'])} per strain), so the variance estimate is imprecise. Second, no independent biological replicate was performed, which limits generalization. Future work should repeat the growth assay in at least two independent batches with time-resolved OD600 measurements.
"""
    write_text(work / "draft.md", draft)
    write_json(work / "writing_notes.json", {"design": "single plate; no independent perturbation",
                                             "error_bar_definition": "SD",
                                             "limitations": ["No reference list was provided in this synthetic case."]})
    r = run([str(HERE / "check_draft.py"), "--work", str(work)])
    assert r.returncode == 0, r.stdout
    r = run([str(HERE / "finalize.py"), "--work", str(work), "--out", str(out)])
    assert r.returncode == 0, r.stdout
    res = read_json(out / "result.json")
    assert res["status"] == "ok"
    rep = read_json(work / "draft_check.json")
    assert rep["references"] == 0 and any("No reference list" in x for x in res["limitations"])
    print(f"SELFCHECK case_c: PASS claims={res['counts']['claims']} warnings={len(rep['warnings'])}")
    return work, out, inp


def negative_tests(base, work_a):
    base_draft = (work_a / "draft.md").read_text(encoding="utf-8")
    notes = read_json(work_a / "writing_notes.json")
    neg = base / "neg"
    if neg.exists():
        shutil.rmtree(neg)
    cases = {}
    cases["invented_number"] = (base_draft.replace("reached 47.", "reached 77."), notes)
    cases["causal_results"] = (base_draft.replace("Yield increased with dose across the three groups (Figure 1).",
                                                   "Yield increased with dose because the additive caused a 35% gain (Figure 1)."), notes)
    notes_no_design = copy.deepcopy(notes)
    notes_no_design["design"] = ""
    cases["causal_discussion_no_design"] = (base_draft.replace("The dose-dependent increase is consistent with",
                                                                "The additive caused the dose-dependent increase, consistent with"), notes_no_design)
    cases["significance_no_test"] = (base_draft.replace("The reported one-way ANOVA p value was",
                                                        "The difference was significant. The reported one-way ANOVA p value was"), notes)
    cases["unknown_citation"] = (base_draft.replace("Smith et al. (2020)", "Nobody et al. (1999)"), notes)
    cases["missing_limitations"] = (base_draft.split("Whether the additive caused")[0] +
                                    "\n\nFurther work should repeat the dose series in at least two batches.\n", notes)
    ok = True
    for tag, (draft, nts) in cases.items():
        w = neg / tag
        if w.exists():
            shutil.rmtree(w)
        shutil.copytree(work_a, w)
        write_text(w / "draft.md", draft)
        write_json(w / "writing_notes.json", nts)
        r = run([str(HERE / "check_draft.py"), "--work", str(w)])
        rejected = r.returncode != 0
        first_err = ""
        try:
            first_err = (read_json(w / "draft_check.json")["errors"] or [""])[0]
        except Exception:
            pass
        print(f"NEGATIVE {tag}: {'REJECTED as expected' if rejected else 'NOT REJECTED (BUG)'} — {first_err[:100]}")
        ok = ok and rejected
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    base = Path(a.work) if a.work else HERE.parent / "work" / "selfcheck"
    base.mkdir(parents=True, exist_ok=True)
    wa, oa, ia = case_a(base)
    wb, ob, ib = case_b(base)
    wc, oc, ic = case_c(base)
    neg = negative_tests(base, wa)
    print("SELFCHECK RESULT:", "PASS" if neg else "FAIL", "(3 synthetic writing cases + 6 negative gate tests)")
    return 0 if neg else 1


if __name__ == "__main__":
    sys.exit(main())
