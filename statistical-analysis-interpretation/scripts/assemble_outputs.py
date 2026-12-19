#!/usr/bin/env python3
"""assemble_outputs.py — write the final statistical deliverables to /app/output.

Always writes: analysis_plan.json, data_snapshot.json, cleaning_log.json, descriptives.json,
assumptions.json, inferential_tests.json, effect_sizes.json, analysis_results.json,
reproducibility.json, descriptive_table.csv, tests_table.csv, clean_data.csv, figure_manifest.json,
figures/*.svg, statistics_report.md, result.json. Every output_contract field is mapped to a file
and stored in result.json (value = relative path).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

DESC_COLS = ["variable", "type", "role", "unit", "n", "n_total", "n_missing", "n_unique", "mean", "sd",
             "median", "q1", "q3", "min", "max", "skewness", "kurtosis_excess", "mean_ci_low",
             "mean_ci_high", "outliers_iqr", "top_values"]
TEST_COLS = ["analysis_id", "kind", "label", "outcome", "group", "x", "y", "method", "n", "statistic_name",
             "statistic_value", "df", "df2", "p_value", "p_adj_holm", "p_adj_bh", "effect_name",
             "effect_value", "effect_ci_low", "effect_ci_high", "effect_magnitude", "significant",
             "status", "interpretation"]


def safe_rel(target: str) -> str:
    t = (target or "").replace("\\", "/").lstrip("/")
    parts = [p for p in t.split("/") if p not in ("", ".", "..")]
    return "/".join(parts) if parts else "artifact.json"


def map_contract(key: str, target: str) -> str:
    k = (key + " " + Path(target or "").name).lower()
    ext = Path(target or "").suffix.lower()
    if any(w in k for w in ("descript", "summary_stat", "stats_table", "description")):
        return "descriptives"
    if any(w in k for w in ("assumption", "normal", "levene", "diagnostic")):
        return "assumptions"
    if any(w in k for w in ("effect",)):
        return "effects"
    if any(w in k for w in ("clean", "quality", "wrangl", "missing", "dedup")):
        if ext == ".csv" or "clean_data" in k or "clean data" in k:
            return "clean_csv"
        return "cleaning"
    if any(w in k for w in ("figure", "chart", "plot", "svg")):
        return "manifest"
    if any(w in k for w in ("dictionary", "schema", "snapshot", "raw", "metadata")):
        return "data_snapshot"
    if any(w in k for w in ("repro", "version", "seed", "environment", "code")):
        return "repro"
    if any(w in k for w in ("plan", "protocol")):
        return "plan"
    if any(w in k for w in ("test", "infer", "significan", "hypothes")):
        if ext == ".csv":
            return "tests_csv"
        return "tests"
    if any(w in k for w in ("table",)) and ext == ".csv":
        return "desc_csv"
    if ext == ".md" or any(w in k for w in ("report", "narrative", "summary", "interpret")):
        return "report"
    if ext == ".csv":
        return "desc_csv"
    if any(w in k for w in ("result", "analysis", "all")):
        return "results"
    if any(w in k for w in ("data",)):
        return "data_snapshot"
    return "results"


def desc_csv(descriptives) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(DESC_COLS)
    for col, st in (descriptives.get("numeric") or {}).items():
        w.writerow([col, "numeric", st.get("role", ""), st.get("unit", ""), st.get("n", ""), st.get("n_total", ""),
                    st.get("n_missing", ""), "", S.fmt(st.get("mean")), S.fmt(st.get("sd")), S.fmt(st.get("median")),
                    S.fmt(st.get("q1")), S.fmt(st.get("q3")), S.fmt(st.get("min")), S.fmt(st.get("max")),
                    S.fmt(st.get("skewness")), S.fmt(st.get("kurtosis_excess")),
                    S.fmt((st.get("mean_ci95") or [None, None])[0]), S.fmt((st.get("mean_ci95") or [None, None])[1]),
                    st.get("outliers_iqr", ""), ""])
    for col, st in (descriptives.get("categorical") or {}).items():
        top = "; ".join("%s:%s" % (c["value"], c["n"]) for c in (st.get("counts") or [])[:6])
        w.writerow([col, "categorical", "analysis", st.get("unit", ""), st.get("n", ""), st.get("n_total", ""),
                    st.get("n_missing", ""), st.get("n_unique", ""), "", "", "", "", "", "", "", "", "", "", "",
                    "", top])
    return buf.getvalue()


def tests_csv(tests) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(TEST_COLS)
    for t in tests:
        st = t.get("statistic") or {}
        es = t.get("effect_size") or {}
        w.writerow([
            t.get("analysis_id", ""), t.get("kind", ""), t.get("label", ""), t.get("outcome") or "",
            t.get("group") or "", t.get("x") or "", t.get("y") or "", t.get("method") or "", t.get("n") or "",
            st.get("name") or "", S.fmt(st.get("value")) if st.get("value") is not None else "",
            st.get("df") if st.get("df") is not None else "", st.get("df2") if st.get("df2") is not None else "",
            S.fmt(t.get("p_value")) if t.get("p_value") is not None else "",
            S.fmt(t.get("p_adj_holm")) if t.get("p_adj_holm") is not None else "",
            S.fmt(t.get("p_adj_bh")) if t.get("p_adj_bh") is not None else "",
            es.get("name") or "", S.fmt(es.get("value")) if es.get("value") is not None else "",
            S.fmt(es.get("ci_low")) if es.get("ci_low") is not None else "",
            S.fmt(es.get("ci_high")) if es.get("ci_high") is not None else "",
            es.get("magnitude") or "",
            (str(t.get("significant")).lower() if t.get("significant") is not None else ""),
            t.get("status", ""), (t.get("interpretation") or "")[:500],
        ])
    return buf.getvalue()


def clean_csv(dataset, cleaning) -> str:
    keep = set(cleaning.get("analysis_rows") or [])
    cols = [c["name"] for c in (dataset.get("columns") or [])]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in dataset.get("rows") or []:
        if r.get("_row") not in keep:
            continue
        row = []
        for c in cols:
            v = r.get(c)
            if v is None:
                row.append("")
            elif isinstance(v, float):
                row.append(repr(v))
            else:
                row.append(str(v))
        w.writerow(row)
    return buf.getvalue()


def render_report(res, plan, cleaning, figures_manifest, repro) -> str:
    ds = res.get("dataset_source") or {}
    desc = res.get("descriptives") or {}
    tests = res.get("tests") or []
    alpha = res.get("alpha")
    out = []
    out.append("# 统计分析与结果解读报告")
    out.append("")
    out.append("- case_id: `%s`" % res.get("case_id", ""))
    out.append("- 研究问题: %s" % (res.get("question") or "（case.json 未给出；分析按计划文件执行）"))
    out.append("- 数据来源: `%s`（%s%s，sha256 `%s`），原始 %s 行 → 清洗后 %s 行用于分析" % (
        ds.get("file", ""), ds.get("kind", ""), ("/" + ds["table"]) if ds.get("table") else "",
        (ds.get("sha256") or "")[:16], res.get("n_rows_raw"), res.get("n_rows_analysis")))
    out.append("- 口径: alpha=%s；多重比较校正=%s；bootstrap 重抽样=%s 次（固定种子）；缺失值不插补、按可用样本分析" % (
        alpha, res.get("correction"), "1000"))
    out.append("- 结果概览: 分析 %d 个检验（可检验 %d / 不可检验 %d；显著 %d，Holm 校正后显著 %d）；数值变量 %d 个，分类变量 %d 个；图 %d 张" % (
        len(tests), sum(1 for t in tests if t.get("status") == "ok"),
        sum(1 for t in tests if t.get("status") != "ok"), sum(1 for t in tests if t.get("significant")),
        sum(1 for t in tests if t.get("significant_adj_holm")), len(desc.get("numeric") or {}),
        len(desc.get("categorical") or {}), figures_manifest.get("n_figures", 0)))
    out.append("")

    out.append("## 1. 数据与口径")
    out.append("")
    out.append("变量字典（来自输入数据字典与推断；单位未知时留空，不臆造）:")
    out.append("")
    out.append("| 变量 | 类型 | 单位 | 说明 | 有效 n | 缺失 n | 缺失率 |")
    out.append("|---|---|---|---|---|---|---|")
    for col, st in (desc.get("numeric") or {}).items():
        out.append("| %s | numeric | %s | %s | %s | %s | %s%% |" % (
            col, st.get("unit") or "-", (st.get("description") or "-")[:40], st.get("n"),
            st.get("n_missing"), st.get("missing_pct")))
    for col, st in (desc.get("categorical") or {}).items():
        out.append("| %s | categorical | %s | %s | %s | %s | %s%% |" % (
            col, st.get("unit") or "-", "-", st.get("n"), st.get("n_missing"), st.get("missing_pct")))
    out.append("")
    out.append("分析计划（%d 项；来自 case 显式计划或自动草稿，可在 `analysis_plan.json` 复核）:" % len(plan.get("analyses") or []))
    out.append("")
    out.append("| ID | 类型 | 目标/变量 | 分组/自变量 | 焦点 | 来源 |")
    out.append("|---|---|---|---|---|---|")
    for an in plan.get("analyses") or []:
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            an.get("analysis_id"), an.get("kind"), an.get("outcome") or an.get("y") or "-",
            an.get("group") or ", ".join(an.get("groups") or []) or an.get("x") or "-",
            "yes" if an.get("focus") else "no", (an.get("reason") or "")[:60]))
    out.append("")

    out.append("## 2. 清洗与质量检查")
    out.append("")
    ed = cleaning.get("exact_duplicates") or {}
    out.append("- 重复记录: 完全重复行 **%s** 行，处理=%s；键重复=%s（%s 行，保留并提示人工核对）" % (
        ed.get("count_rows"), ed.get("action"), (cleaning.get("key_duplicates") or {}).get("n_duplicate_rows"),
        (cleaning.get("key_duplicates") or {}).get("key_column") or "未指定键列"))
    out.append("- 缺失值: 分析行 %s 行，完整行 %s，含缺失行 %s，缺失单元格 %s / %s" % (
        cleaning.get("n_rows_after_exact_dedup"), (cleaning.get("missing") or {}).get("complete_rows"),
        (cleaning.get("missing") or {}).get("rows_with_missing"), (cleaning.get("missing") or {}).get("missing_cells"),
        (cleaning.get("missing") or {}).get("total_cells")))
    out.append("- 类型转换错误: %s 个（按缺失处理，未静默补 0）" % (cleaning.get("coercion_errors") or {}).get("total"))
    out.append("- 越界/不允许取值: %d 项" % len(cleaning.get("out_of_range") or []))
    out.append("")
    out.append("缺失率（按列，仅列缺失>0 的变量）:")
    out.append("")
    out.append("| 变量 | 缺失 | 缺失率 |")
    out.append("|---|---|---|")
    miss = (cleaning.get("missing") or {}).get("per_column") or {}
    for col, v in miss.items():
        if v.get("missing"):
            out.append("| %s | %s | %s%% |" % (col, v["missing"], v["pct"]))
    if not any(v.get("missing") for v in miss.values()):
        out.append("| （无） | 0 | 0% |")
    out.append("")
    out.append("异常值（IQR 与 modified z/MAD；仅标记，不自动删除）:")
    out.append("")
    out.append("| 变量 | n | IQR 越界数 | MAD 越界数 | IQR 下界 | IQR 上界 |")
    out.append("|---|---|---|---|---|---|")
    for col, v in (cleaning.get("outliers") or {}).items():
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            col, v.get("n"), (v.get("iqr") or {}).get("n"), (v.get("modified_z") or {}).get("n"),
            S.fmt((v.get("iqr") or {}).get("low")), S.fmt((v.get("iqr") or {}).get("high"))))
    out.append("")
    out.append("- 处理规则: " + "；".join(cleaning.get("rules_applied") or []))
    if cleaning.get("warnings"):
        out.append("- 警告: " + "；".join(cleaning["warnings"]))
    out.append("")

    out.append("## 3. 描述统计")
    out.append("")
    out.append("| 变量 | n | 缺失 | 均值 | SD | 中位数 | Q1 | Q3 | 最小 | 最大 | 偏度 | 均值 95% CI | 异常(IQR) |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for col, st in (desc.get("numeric") or {}).items():
        ci = st.get("mean_ci95") or [None, None]
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s to %s | %s |" % (
            col, st.get("n"), st.get("n_missing"), S.fmt(st.get("mean")), S.fmt(st.get("sd")),
            S.fmt(st.get("median")), S.fmt(st.get("q1")), S.fmt(st.get("q3")), S.fmt(st.get("min")),
            S.fmt(st.get("max")), S.fmt(st.get("skewness")), S.fmt(ci[0]), S.fmt(ci[1]),
            st.get("outliers_iqr")))
    out.append("")
    out.append("分类变量分布:")
    out.append("")
    for col, st in (desc.get("categorical") or {}).items():
        out.append("- **%s**（n=%s，缺失 %s，唯一值 %s）: %s" % (
            col, st.get("n"), st.get("n_missing"), st.get("n_unique"),
            "; ".join("%s=%s (%.1f%%)" % (c["value"], c["n"], c["pct"]) for c in (st.get("counts") or [])[:10])))
    out.append("")

    out.append("## 4. 统计假设与检验选择")
    out.append("")
    out.append("| 分析 | 方法 | 正态性（每组） | 方差齐性 | 选择理由 |")
    out.append("|---|---|---|---|---|")
    for t in tests:
        asm = t.get("assumptions") or {}
        norm_txt = "; ".join("%s: %s p=%s %s" % (
            n.get("group"), n.get("method"), S.p_to_str(n.get("p")),
            "pass" if n.get("passed") is True else ("fail" if n.get("passed") is False else "NA"))
            for n in (asm.get("normality") or [])) or "-"
        var = asm.get("variance") or {}
        var_txt = ("%s p=%s" % (var.get("method", "variance"), S.p_to_str(var.get("p")))
                   if var.get("valid") else "-")
        out.append("| %s | %s | %s | %s | %s |" % (
            t["analysis_id"], t.get("method") or "not testable",
            norm_txt.replace("|", "/")[:180], var_txt,
            ((t.get("method_selection") or {}).get("reason") or t.get("reason") or "")[:160]))
    out.append("")
    out.append("说明: 正态性检验 n>=20 用 D'Agostino-Pearson、n<20 用 Shapiro-Francia；方差齐性用 Brown-Forsythe（Levene 中位数版）；"
               "小样本或假设不满足时自动切换到非参数检验（Mann-Whitney / Kruskal-Wallis / Spearman / Wilcoxon）。")
    out.append("")

    out.append("## 5. 推断结果（统计量、p 值、效应量与置信区间）")
    out.append("")
    out.append("| 分析 | 比较/变量 | 方法 | n | 统计量 | p | Holm p | BH p | 效应量 (95% CI) | 大小 | 显著(Holm) |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for t in tests:
        st = t.get("statistic") or {}
        es = t.get("effect_size") or {}
        stat_txt = ("%s=%s%s" % (st.get("name"), S.fmt(st.get("value")),
                                 (" df=%s" % st.get("df")) if st.get("df") is not None else "")) if st.get("name") else "-"
        eff_txt = ("%s=%s (%s to %s)" % (es.get("name"), S.fmt(es.get("value")),
                                         S.fmt(es.get("ci_low")), S.fmt(es.get("ci_high")))
                   if es.get("value") is not None else "-")
        comp = t.get("label") or "-"
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            t["analysis_id"], comp[:70], t.get("method") or "-", t.get("n") or "-", stat_txt,
            S.p_to_str(t.get("p_value")), S.p_to_str(t.get("p_adj_holm")), S.p_to_str(t.get("p_adj_bh")),
            eff_txt, es.get("magnitude") or "-",
            ("yes" if t.get("significant_adj_holm") else ("no" if t.get("significant_adj_holm") is False else "NA"))))
    out.append("")
    out.append("逐项解读:")
    out.append("")
    for t in tests:
        out.append("### %s — %s" % (t["analysis_id"], t.get("label", "")))
        out.append("")
        out.append(t.get("interpretation") or "")
        est = t.get("estimate") or {}
        if est:
            out.append("")
            out.append("关键估计: %s = %s（95%% CI %s to %s）。" % (
                est.get("type"), S.fmt(est.get("value")), S.fmt(est.get("ci_low")), S.fmt(est.get("ci_high"))))
        if t.get("posthoc"):
            out.append("")
            out.append("事后两两比较（within-family Holm 校正）:")
            out.append("")
            out.append("| 比较 | 方法 | 统计量 | p | Holm p | 效应量 |")
            out.append("|---|---|---|---|---|---|")
            for ph in t["posthoc"]:
                out.append("| %s | %s | %s | %s | %s | %s=%s |" % (
                    ph.get("pair"), ph.get("method"), S.fmt((ph.get("statistic") or {}).get("value")),
                    S.p_to_str(ph.get("p_value")), S.p_to_str(ph.get("p_adj_holm")),
                    (ph.get("effect_size") or {}).get("name"), S.fmt((ph.get("effect_size") or {}).get("value"))))
        out.append("")
    out.append("多重比较: 主检验族 %d 个，同时给出 Holm 与 Benjamini-Hochberg 校正 p；主判定建议以校正 p 为准。" % (
        (res.get("multiple_comparisons") or {}).get("n_tests", 0)))
    out.append("")

    out.append("## 6. 结果解读与限制")
    out.append("")
    out.append("- 统计显著 ≠ 实际重要：请结合效应量大小、置信区间与领域阈值判断；不把 p 值当作\"证明有效\"。")
    out.append("- 相关不等于因果；观察性数据中的关联可能由混杂、选择或测量误差解释。")
    out.append("- 假设检验的结论只在所用模型（正态性、方差齐性、独立性、线性）成立时成立；本报告已列出假设检查结果。")
    out.append("")
    out.append("需要人工确认 / 缺口:")
    out.append("")
    gaps = res.get("gaps") or []
    if gaps:
        for g in gaps[:30]:
            out.append("- %s%s: %s" % (("[%s] " % g["analysis_id"]) if g.get("analysis_id") else "", g.get("type", "gap"), g.get("gap")))
    else:
        out.append("- 无自动检测到的缺口；仍建议人工核对数据字典单位与异常值是否为录入错误。")
    out.append("")
    out.append("限制:")
    out.append("")
    out.append("- 缺失机制（MCAR/MAR/MNAR）无法仅凭数据验证；本分析按可用样本处理，未做插补。")
    out.append("- 重复行仅按结构与键检测，是否为真实重复需人工确认；异常值是统计标记而非已证实的录入错误。")
    out.append("- 效应量的标准化 CI 为固定种子 percentile bootstrap（1000 次）；Mann-Whitney / Wilcoxon 的 p 使用带并列校正与连续性校正的正态近似。")
    out.append("- 单位来自数据字典；缺失时未臆造单位。多变量/混杂调整不在本计划的单变量比较范围内。")
    out.append("")

    out.append("## 7. 复现与代码环境")
    out.append("")
    out.append("- 运行环境: Python %s（%s）｜引擎: statlib.py（纯标准库，无网络）" % (
        repro.get("python", ""), repro.get("platform", "")))
    out.append("- 随机种子: %s（bootstrap 每次分析派生固定种子，结果确定性可复现）" % repro.get("seed"))
    out.append("- 输入快照: `%s` sha256 `%s`（%d 行）" % (
        ds.get("file", ""), ds.get("sha256", ""), res.get("n_rows_raw") or 0))
    out.append("- 脚本 sha256: " + "；".join("%s=%s" % (s["name"], s["sha256"][:12]) for s in repro.get("scripts", [])))
    out.append("- 复跑: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`")
    out.append("- 产物: 分析计划、数据快照、清洗日志、描述统计、假设检查、推断检验、效应量、图表、本报告与 result.json。")
    out.append("")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    w, out, inp = Path(a.work), Path(a.output), Path(a.input)
    S.ensure_dir(out)
    case_summary = S.read_json(w / "case_summary.json") or {}
    dataset = S.read_json(w / "dataset.json") or {}
    plan = S.read_json(w / "analysis_plan.json") or {}
    cleaning = S.read_json(w / "cleaning.json") or {}
    results = S.read_json(w / "results.json") or {}
    figs_manifest = S.read_json(w / "figures_manifest.json") or {"figures": [], "n_figures": 0}
    env = S.read_json(w / "env.json") or {}
    tests = results.get("tests") or []
    case_id = results.get("case_id") or dataset.get("case_id") or case_summary.get("case_id") or "unknown"
    ts = Path(__file__).resolve().parent

    data_snapshot = {
        "schema": "statistical-data-snapshot/1.0", "case_id": case_id,
        "question": dataset.get("question", ""), "source": dataset.get("source", {}),
        "n_rows_raw": dataset.get("n_rows_raw", 0),
        "columns": dataset.get("columns", []),
        "data_dictionary": dataset.get("dictionary", {}),
        "dictionary_unmatched": dataset.get("dictionary_unmatched", []),
        "available_tables": dataset.get("available_tables", []),
        "coercion_errors": len(dataset.get("coercion_errors") or []),
        "unit_notes": len(dataset.get("unit_notes") or []),
    }
    assumptions_doc = {"schema": "statistical-assumptions/1.0", "case_id": case_id, "alpha": results.get("alpha"),
                       "tests": results.get("assumptions") or [], "n": len(tests),
                       "notes": ["normality: D'Agostino-Pearson (n>=20) or Shapiro-Francia (n<20); homogeneity: Brown-Forsythe/Levene on medians"]}
    tests_doc = {"schema": "statistical-inferential-tests/1.0", "case_id": case_id,
                 "alpha": results.get("alpha"), "correction": results.get("correction"),
                 "multiple_comparisons": results.get("multiple_comparisons"),
                 "n_tests": len(tests), "tests": tests}
    effects_doc = {"schema": "statistical-effect-sizes/1.0", "case_id": case_id,
                   "effect_sizes": [], "posthoc": []}
    for t in tests:
        es = t.get("effect_size") or {}
        if t.get("status") == "ok" and es.get("name"):
            effects_doc["effect_sizes"].append({
                "analysis_id": t["analysis_id"], "kind": t["kind"], "label": t.get("label", ""),
                "outcome": t.get("outcome"), "group": t.get("group"), "x": t.get("x"), "y": t.get("y"),
                "contrast": t.get("label", ""), "effect_size": es.get("name"), "value": es.get("value"),
                "ci_low": es.get("ci_low"), "ci_high": es.get("ci_high"), "magnitude": es.get("magnitude"),
                "benchmark": es.get("benchmark"), "ci_method": es.get("ci_method"),
                "r_squared": es.get("r_squared"),
            })
        for ph in t.get("posthoc") or []:
            effects_doc["posthoc"].append({"analysis_id": t["analysis_id"], "pair": ph.get("pair"),
                                           "method": ph.get("method"), "p_value": ph.get("p_value"),
                                           "p_adj_holm": ph.get("p_adj_holm"),
                                           "effect_size": ph.get("effect_size")})
    effects_doc["n_effect_sizes"] = len(effects_doc["effect_sizes"])
    results_doc = {"schema": "statistical-analysis-results/1.0", "case_id": case_id,
                   "question": results.get("question", ""), "alpha": results.get("alpha"),
                   "correction": results.get("correction"), "seed": results.get("seed"),
                   "dataset_source": results.get("dataset_source"),
                   "n_rows_raw": results.get("n_rows_raw"), "n_rows_analysis": results.get("n_rows_analysis"),
                   "plan": plan, "cleaning_summary": {k: cleaning.get(k) for k in (
                       "n_rows_raw", "n_rows_after_exact_dedup", "n_rows_analysis", "exact_duplicates",
                       "key_duplicates", "coercion_errors", "out_of_range", "outlier_action",
                       "high_missing_columns", "flags", "warnings")},
                   "descriptives": results.get("descriptives"),
                   "assumptions": results.get("assumptions"),
                   "tests": tests, "effect_sizes": effects_doc["effect_sizes"],
                   "multiple_comparisons": results.get("multiple_comparisons"),
                   "figures": figs_manifest.get("figures", []),
                   "gaps": results.get("gaps", []), "notes": results.get("notes", [])}
    scripts = []
    for name in ("statlib.py", "load_data.py", "make_plan.py", "clean_data.py", "analyze.py",
                 "make_figures.py", "assemble_outputs.py", "validate_output.py"):
        p = ts / name
        if p.exists():
            scripts.append({"name": name, "sha256": S.sha256_file(p), "bytes": p.stat().st_size})
    repro = {
        "schema": "statistical-reproducibility/1.0", "case_id": case_id,
        "python": platform.python_version(), "platform": platform.platform(),
        "engine": "statlib.py (pure Python stdlib)", "network_used": False,
        "seed": results.get("seed"), "bootstrap_reps": 1000,
        "input": {"file": (dataset.get("source") or {}).get("file"),
                  "sha256": (dataset.get("source") or {}).get("sha256"),
                  "kind": (dataset.get("source") or {}).get("kind"),
                  "table": (dataset.get("source") or {}).get("table")},
        "n_rows_raw": results.get("n_rows_raw"), "n_rows_analysis": results.get("n_rows_analysis"),
        "scripts": scripts,
        "workflow": ["probe_env.py", "read_case.py", "load_data.py", "make_plan.py", "clean_data.py",
                     "analyze.py", "make_figures.py", "assemble_outputs.py", "validate_output.py"],
        "determinism": "all computations are deterministic; bootstrap uses fixed derived seeds; rerunning gives identical numbers",
        "method_notes": [
            "t CDF / critical values via regularized incomplete beta; chi-square/F via incomplete gamma/beta",
            "normality: D'Agostino-Pearson (n>=20), Shapiro-Francia with Royston (1993) p approximation (n<20)",
            "variance homogeneity: Brown-Forsythe (ANOVA on |x - group median|)",
            "nonparametric: Mann-Whitney U (normal approximation, tie + continuity corrected), Wilcoxon signed-rank, Kruskal-Wallis",
            "multiple comparisons: Holm step-down and Benjamini-Hochberg FDR",
            "effect-size CIs: percentile bootstrap with fixed seeds (1000 reps); correlations: Fisher z",
        ],
        "env_snapshot": {k: env.get(k) for k in ("python", "platform", "stdlib_only", "network_used")},
    }
    if (not tests) and (plan.get("analyses") or []):
        status = "partial"
    elif not (dataset.get("rows") or []):
        status = "failed"
    elif any(t.get("status") != "ok" for t in tests):
        status = "partial"
    else:
        status = "ok"
    if status != "failed" and not results.get("n_rows_analysis"):
        status = "failed"

    result_stub = {"status": status}
    report = render_report(results, plan, cleaning, figs_manifest, repro)

    files_written = []

    def put(rel, content):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            p.write_text(content, encoding="utf-8")
        else:
            S.write_json(p, content)
        files_written.append(rel)

    put("analysis_plan.json", plan)
    put("data_snapshot.json", data_snapshot)
    put("cleaning_log.json", cleaning)
    put("descriptives.json", {"schema": "statistical-descriptives/1.0", "case_id": case_id,
                              "alpha": results.get("alpha"), "numeric": results.get("descriptives", {}).get("numeric", {}),
                              "categorical": results.get("descriptives", {}).get("categorical", {}),
                              "by_group": results.get("descriptives", {}).get("by_group", {})})
    put("assumptions.json", assumptions_doc)
    put("inferential_tests.json", tests_doc)
    put("effect_sizes.json", effects_doc)
    put("analysis_results.json", results_doc)
    put("reproducibility.json", repro)
    put("descriptive_table.csv", desc_csv(results.get("descriptives") or {}))
    put("tests_table.csv", tests_csv(tests))
    put("clean_data.csv", clean_csv(dataset, cleaning))
    put("figure_manifest.json", figs_manifest)
    for fig in figs_manifest.get("figures", []):
        src = w / fig["file"]
        if src.exists():
            put(fig["file"], src.read_text(encoding="utf-8"))
    put("statistics_report.md", report)

    arts = {
        "plan": lambda: plan, "data_snapshot": lambda: data_snapshot,
        "cleaning": lambda: cleaning, "descriptives": lambda: {"schema": "statistical-descriptives/1.0",
                                                                "case_id": case_id, "alpha": results.get("alpha"),
                                                                "numeric": results.get("descriptives", {}).get("numeric", {}),
                                                                "categorical": results.get("descriptives", {}).get("categorical", {}),
                                                                "by_group": results.get("descriptives", {}).get("by_group", {})},
        "assumptions": lambda: assumptions_doc, "tests": lambda: tests_doc, "effects": lambda: effects_doc,
        "results": lambda: results_doc, "repro": lambda: repro, "report": lambda: report,
        "manifest": lambda: figs_manifest, "desc_csv": lambda: desc_csv(results.get("descriptives") or {}),
        "tests_csv": lambda: tests_csv(tests), "clean_csv": lambda: clean_csv(dataset, cleaning),
    }
    contract = case_summary.get("output_contract") or {}
    contract_map = {}
    for key, target in contract.items():
        rel = safe_rel(target if target else (key if "." in key else key + ".json"))
        art = map_contract(key, rel)
        if art == "manifest" and rel.lower().endswith(".svg"):
            figs = figs_manifest.get("figures") or []
            if figs:
                src = w / figs[0]["file"]
                put(rel, src.read_text(encoding="utf-8") if src.exists() else "<svg xmlns=\"http://www.w3.org/2000/svg\"/>")
            else:
                put(rel, "<svg xmlns=\"http://www.w3.org/2000/svg\"><text x=\"10\" y=\"20\">no figure</text></svg>")
        else:
            put(rel, arts[art]())
        contract_map[key] = rel

    summary_text = (
        "Dataset %s (%s rows raw, %s rows analysed); %d variable(s); %d test(s) planned (%d ok, %d not testable); "
        "%d significant before / %d after Holm adjustment; %d figure(s)." % (
            (dataset.get("source") or {}).get("file", "?"), results.get("n_rows_raw"),
            results.get("n_rows_analysis"), len(results.get("descriptives", {}).get("numeric", {})) +
            len(results.get("descriptives", {}).get("categorical", {})), len(tests),
            sum(1 for t in tests if t.get("status") == "ok"), sum(1 for t in tests if t.get("status") != "ok"),
            sum(1 for t in tests if t.get("significant")), sum(1 for t in tests if t.get("significant_adj_holm")),
            figs_manifest.get("n_figures", 0)))
    result = {
        "case_id": case_id, "status": status, "summary": summary_text,
        "counts": {"rows_raw": results.get("n_rows_raw"), "rows_analysis": results.get("n_rows_analysis"),
                   "variables": len(results.get("descriptives", {}).get("numeric", {})) +
                   len(results.get("descriptives", {}).get("categorical", {})),
                   "tests": len(tests), "tests_ok": sum(1 for t in tests if t.get("status") == "ok"),
                   "not_testable": sum(1 for t in tests if t.get("status") != "ok"),
                   "significant": sum(1 for t in tests if t.get("significant")),
                   "significant_adj_holm": sum(1 for t in tests if t.get("significant_adj_holm")),
                   "figures": figs_manifest.get("n_figures", 0)},
        "alpha": results.get("alpha"), "correction": results.get("correction"),
        "contract": contract_map, "files": sorted(set(files_written + ["result.json"])),
        "limitations": [
            "Only /input data and the declared data dictionary were used; units are not invented.",
            "Missing values are not imputed; analyses use available cases and report n.",
            "Normality/variance tests are approximations appropriate to the sample size; nonparametric fallbacks are selected automatically.",
            "Correlation and group differences are associations, not causal effects; unmeasured confounding is not addressed.",
            "Outliers are flagged statistically, not verified as data errors; bootstrap CIs use fixed seeds (1000 reps).",
        ],
        "run": {"skill": "statistical-analysis-interpretation", "generated_at": S.now_iso(),
                "workflow": ["probe_env.py", "read_case.py", "load_data.py", "make_plan.py", "clean_data.py",
                             "analyze.py", "make_figures.py", "assemble_outputs.py", "validate_output.py"]},
    }
    for k, v in contract_map.items():
        result[k] = v
    S.write_json(out / "result.json", result)
    print("ASSEMBLE status=%s rows_analysis=%s tests=%d ok=%d not_testable=%d figures=%d files=%d contract=%s" % (
        status, results.get("n_rows_analysis"), len(tests),
        sum(1 for t in tests if t.get("status") == "ok"), sum(1 for t in tests if t.get("status") != "ok"),
        figs_manifest.get("n_figures", 0), len(result["files"]), ",".join(contract_map.keys()) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
