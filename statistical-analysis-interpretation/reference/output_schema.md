# 输出字段与契约（output schema）

所有文件为 UTF-8 文本（JSON 2 空格缩进；CSV 带表头；图只有 SVG 文本）。所有相对路径写入 `/app/output`。

## 1. `analysis_plan.json`

```json
{"schema": "statistical-analysis-plan/1.0", "case_id": "SYN-STAT-01", "question": "…",
 "dataset_source": {"file": "data.csv", "kind": "file", "table": null, "sha256": "…", "sql": ""},
 "alpha": 0.05, "correction": "holm", "seed": 20240101,
 "flags": {"dedup": true, "exclude_outliers": false, "missing_policy": "available-case per analysis (no imputation); dropped rows are counted and reported"},
 "descriptives": {"numeric": ["y", "x1", "x2"], "categorical": ["group", "cat", "resp"]},
 "analyses": [
   {"analysis_id": "A1", "kind": "two_group", "outcome": "y", "group": "group", "groups": ["A", "B"],
    "test": null, "paired": false, "focus": true, "label": "y by group", "reason": "explicit case plan", "question_match": []},
   {"analysis_id": "A2", "kind": "multi_group", "outcome": "y", "group": "group", "groups": null, "…": "…"},
   {"analysis_id": "A3", "kind": "correlation", "x": "x1", "y": "y", "outcome": "y", "…": "…"},
   {"analysis_id": "A4", "kind": "association", "x": "cat", "y": "resp", "outcome": "resp", "…": "…"}
 ],
 "warnings": [], "notes": ["…"]}
```

`kind` 取值：`two_group / multi_group / correlation / association / paired / descriptive`。
`test` 为可选显式检验（`student`/`welch`/`mann_whitney`/`anova`/`kruskal`/`pearson`/`spearman`/`paired_t`/`wilcoxon`）。

## 2. `data_snapshot.json`

```json
{"schema": "statistical-data-snapshot/1.0", "case_id": "…", "question": "…",
 "source": {"file": "data.csv", "kind": "file|sqlite|json", "table": null, "sha256": "…", "sql": ""},
 "n_rows_raw": 61,
 "columns": [{"name": "id", "dtype": "numeric", "role": "id", "unit": "", "description": "row identifier",
              "missing_codes": [], "allowed_values": null, "range": null, "n_missing": 0, "missing_pct": 0.0,
              "n_unique": 61, "excluded_from_analysis": true, "min": 1, "max": 61},
             {"name": "y", "dtype": "numeric", "role": "analysis", "unit": "score", "description": "primary outcome score",
              "n_missing": 2, "missing_pct": 3.28, "min": 9.5, "max": 50.0}],
 "data_dictionary": {"y": {"description": "…", "unit": "score", "type": "numeric"}},
 "dictionary_unmatched": [], "available_tables": [{"file": "data.csv", "kind": "file", "table": null, "n_rows": 61,
 "columns": ["id", "group", "…"]}], "coercion_errors": 0, "unit_notes": 0}
```

## 3. `cleaning_log.json`

```json
{"schema": "statistical-cleaning-log/1.0", "case_id": "…",
 "n_rows_raw": 61, "n_rows_after_exact_dedup": 60, "n_rows_analysis": 60,
 "exact_duplicates": {"count_rows": 1, "rows": [60], "action": "removed (kept first occurrence)", "columns_compared": ["id", "…"]},
 "key_duplicates": {"key_column": "id", "n_duplicate_rows": 2, "duplicate_values": [{"value": "1", "n": 2}]},
 "missing": {"per_column": {"id": {"missing": 0, "pct": 0.0, "dtype": "numeric", "role": "id"}, "y": {"missing": 2, "pct": 3.33, "…": 1}},
             "complete_rows": 57, "rows_with_missing": 3, "total_cells": 300, "missing_cells": 3},
 "high_missing_columns": [], "coercion_errors": {"total": 0, "per_column": {}, "action": "treated as missing; no row silently edited"},
 "out_of_range": [],
 "outliers": {"y": {"n": 58, "iqr": {"low": 7.9, "high": 19.6, "n": 1, "rows": [59], "values": [50.0]},
                    "modified_z": {"n": 1, "rows": [59], "values": [50.0], "threshold": 3.5}}},
 "outlier_action": "flagged only (not removed); analyses use all kept rows", "excluded_outlier_rows": [],
 "unit_notes": {"unit_note_count": 0, "examples": [], "units": {"y": "score"}},
 "analysis_rows": [0, 1, "…"], "rules_applied": ["…"], "flags": ["exact_duplicates_removed", "key_duplicates_kept", "outliers_flagged_not_removed"],
 "warnings": ["…"], "gaps": ["…"]}
```

`analysis_rows` 是最终用于分析的原始行号（0-based）；`clean_data.csv` 与其一一对应。

## 4. `descriptives.json`

```json
{"schema": "statistical-descriptives/1.0", "case_id": "…", "alpha": 0.05,
 "numeric": {"y": {"n": 58, "n_total": 60, "n_missing": 2, "missing_pct": 3.33, "mean": 14.379, "sd": 5.388,
                   "se": 0.707, "median": 13.2, "q1": 10.8, "q3": 16.9, "iqr": 6.1, "min": 9.5, "max": 50.0,
                   "skewness": 3.9, "kurtosis_raw": 19.2, "kurtosis_excess": 16.2, "mean_ci95": [12.96, 15.80],
                   "unit": "score", "role": "analysis", "description": "primary outcome score",
                   "outliers_iqr": 1, "outliers_modified_z": 1}},
 "categorical": {"group": {"n": 60, "n_total": 60, "n_missing": 0, "missing_pct": 0.0, "n_unique": 3, "unit": "",
                          "description": "experimental group", "counts": [{"value": "B", "n": 20, "pct": 33.33}]}},
 "by_group": {"group": {"A": {"n": 20, "y": {"n": 19, "mean": 10.6, "sd": 1.1, "median": 10.6, "q1": 9.9, "q3": 11.3}}, "…": {}}}}
```

约束：`n + n_missing == n_total == n_rows_analysis`；分类 `counts` 之和 = n。

## 5. `assumptions.json`

```json
{"schema": "statistical-assumptions/1.0", "case_id": "…", "alpha": 0.05, "n": 4,
 "tests": [{"analysis_id": "A1", "method": "Student t-test", "alpha": 0.05,
            "normality": [{"group": "A", "n": 19, "method": "Shapiro-Francia", "statistic": 0.97, "p": 0.72,
                           "passed": true, "note": "small sample (n<20): Shapiro-Francia primary"},
                          {"group": "B", "…": "…"}],
            "variance": {"valid": true, "F": 0.21, "df1": 1, "df2": 36, "p": 0.643, "method": "Brown-Forsythe (Levene on medians)"},
            "conclusion": "normality tested per group; variance homogeneity tested with Brown-Forsythe",
            "normality_conclusion": "all groups normal", "variance_conclusion": "homogeneous (p=0.643)"}],
 "notes": ["…"]}
```

## 6. `inferential_tests.json`

```json
{"schema": "statistical-inferential-tests/1.0", "case_id": "…", "alpha": 0.05, "correction": "holm",
 "multiple_comparisons": {"family": "primary", "n_tests": 4, "methods": ["holm", "bh"], "alpha": 0.05, "note": "…"},
 "n_tests": 4,
 "tests": [
  {"analysis_id": "A1", "kind": "two_group", "label": "y by group", "focus": true, "outcome": "y", "group": "group",
   "levels": ["A", "B"], "x": null, "y": null, "status": "ok", "method": "Student t-test",
   "method_selection": {"selected": "student", "reason": "normality satisfied and variances homogeneous (Brown-Forsythe p=0.643): Student t-test selected",
                        "explicit": false, "normality_rule": "normality per group (alpha=0.05)", "variance_rule": "Brown-Forsythe p>=alpha keeps equal-variance test"},
   "n": 38, "groups": [{"level": "A", "n": 19, "mean": 10.6, "sd": 1.1, "median": 10.6, "q1": 9.9, "q3": 11.3, "mean_ci": [10.1, 11.1]}, {"level": "B", "…": "…"}],
   "statistic": {"name": "t", "value": -10.134, "df": 36}, "p_value": 4.3e-12, "alpha": 0.05,
   "p_adj_holm": 1.3e-11, "p_adj_bh": 1.3e-11, "significant": true, "significant_adj_holm": true, "significant_adj_bh": true,
   "effect_size": {"name": "hedges_g", "value": -3.219, "cohens_d": -3.25, "ci_low": -4.401, "ci_high": -2.585,
                   "magnitude": "very large", "benchmark": "Cohen: 0.2 small, 0.5 medium, 0.8 large",
                   "bootstrap_reps": 1000, "direction": "group1_minus_group2", "ci_method": "percentile bootstrap (fixed seed …)"},
   "estimate": {"type": "mean_difference", "value": -2.9, "ci_low": -3.6, "ci_high": -2.2, "se": 0.29, "direction": "A - B"},
   "assumptions": {"normality": ["…"], "variance": {"…": "…"}, "alpha": 0.05, "conclusion": "…",
                   "normality_conclusion": "all groups normal", "variance_conclusion": "homogeneous (p=0.643)"},
   "direction": "negative", "interpretation": "…", "limitations": ["…"],
   "posthoc": [{"pair": "A vs B", "method": "Welch t-test", "statistic": {"name": "t", "value": 3.0, "df": 33.0},
                "p_value": 0.005, "p_adj_holm": 0.015, "p_adj_bh": 0.008, "significant_adj_holm": true,
                "estimate": {"type": "mean_difference", "value": 2.9, "ci_low": 0.9, "ci_high": 4.9},
                "effect_size": {"name": "hedges_g", "value": 2.0, "magnitude": "large"}}]},
  {"analysis_id": "A5", "status": "not_testable", "reason": "each group needs >=2 non-missing observations (n A=1, n B=2)",
   "method": null, "p_value": null, "effect_size": null, "estimate": null, "n": 0, "assumptions": {},
   "interpretation": "This analysis could not be tested: …", "limitations": ["…"]}
 ]}
```

- 可检验：`method`、`statistic`、`p_value`（0–1）、`effect_size{name,value,ci_low,ci_high,magnitude}`、
  `estimate{type,value,ci_low,ci_high}`、`assumptions`、`interpretation`、`n` 必填；`significant == p<alpha`；
  `significant_adj_holm == p_adj_holm<alpha`；均值差 CI 必须包含点估计。
- 不可检验：`p_value`/`effect_size` 必须为 null，`reason` 与 `interpretation` 必填。
- `p_adj_holm`/`p_adj_bh` 必须等于由全部可检验主分析的原始 p 重算的 Holm/BH 值（容差 1e-9）。
- 事后比较字段：`pair, method, statistic, p_value, p_adj_holm, p_adj_bh, estimate, effect_size`。

## 7. `effect_sizes.json`

```json
{"schema": "statistical-effect-sizes/1.0", "case_id": "…",
 "effect_sizes": [{"analysis_id": "A1", "kind": "two_group", "contrast": "y by group", "effect_size": "hedges_g",
                   "value": -3.219, "ci_low": -4.401, "ci_high": -2.585, "magnitude": "very large",
                   "benchmark": "…", "ci_method": "…", "r_squared": null}],
 "posthoc": [{"analysis_id": "A2", "pair": "A vs B", "method": "Mann-Whitney U test …", "p_value": 0.0001,
              "p_adj_holm": 0.0003, "effect_size": {"name": "rank_biserial", "value": -0.9, "magnitude": "large"}}],
 "n_effect_sizes": 4}
```

## 8. `analysis_results.json`

综合文件：`case_id, question, alpha, correction, seed, dataset_source, n_rows_raw, n_rows_analysis, plan,
cleaning_summary, descriptives, assumptions, tests, effect_sizes, multiple_comparisons, figures, gaps, notes`。
字段语义同上（`tests` 与 `inferential_tests.json.tests` 相同）。

## 9. `reproducibility.json`

```json
{"schema": "statistical-reproducibility/1.0", "case_id": "…", "python": "3.14.6", "platform": "…",
 "engine": "statlib.py (pure Python stdlib)", "network_used": false, "seed": 20240101, "bootstrap_reps": 1000,
 "input": {"file": "data.csv", "sha256": "…", "kind": "file", "table": null},
 "n_rows_raw": 61, "n_rows_analysis": 60,
 "scripts": [{"name": "statlib.py", "sha256": "…", "bytes": 12345}, "…"],
 "workflow": ["probe_env.py", "read_case.py", "load_data.py", "make_plan.py", "clean_data.py", "analyze.py",
              "make_figures.py", "assemble_outputs.py", "validate_output.py"],
 "determinism": "all computations are deterministic; bootstrap uses fixed derived seeds; rerunning gives identical numbers",
 "method_notes": ["…"], "env_snapshot": {"python": "…", "platform": "…", "stdlib_only": true, "network_used": false}}
```

## 10. CSV 文件

- `descriptive_table.csv`：列 `variable,type,role,unit,n,n_total,n_missing,n_unique,mean,sd,median,q1,q3,min,max,
  skewness,kurtosis_excess,mean_ci_low,mean_ci_high,outliers_iqr,top_values`；行数 = 数值变量数 + 分类变量数。
- `tests_table.csv`：列 `analysis_id,kind,label,outcome,group,x,y,method,n,statistic_name,statistic_value,df,df2,
  p_value,p_adj_holm,p_adj_bh,effect_name,effect_value,effect_ci_low,effect_ci_high,effect_magnitude,significant,
  status,interpretation`；行数 = tests 数。
- `clean_data.csv`：列 = 数据快照的原始列；行数 = `n_rows_analysis`，与 `analysis_rows` 一一对应；
  缺失写空；数值用 repr 保持精度。

## 11. `figure_manifest.json` 与 `figures/*.svg`

```json
{"schema": "statistical-figures-manifest/1.0", "case_id": "…", "n_figures": 4,
 "figures": [{"figure_id": "fig_a1", "analysis_id": "A1", "kind": "two_group",
              "file": "figures/fig_a1.svg", "title": "A1 — y by group",
              "caption": "Group means of y by group with 95% CI error bars; Student t-test, p=<0.001, hedges_g=-3.219.",
              "svg_bytes": 4567}],
 "notes": ["…"]}
```

- 图类型：两组/多组/配对 → 均值柱状图 + 95% CI 误差条 + n；相关 → 散点 + 最小二乘线；列联 → 行百分比堆叠柱。
- 文件均为 `<?xml ...><svg ...>` 文本（`figures/fig_<analysis_id 小写>.svg`）；图注写明检验、p、效应量。

## 12. `statistics_report.md`

章节：标题与概览（case_id、来源、口径、`分析 N 个检验` 计数）→ 1 数据与口径（变量字典表/分析计划表）→
2 清洗与质量检查（重复/缺失/类型/越界/异常值表/规则/警告）→ 3 描述统计（数值表 + 分类分布）→
4 统计假设与检验选择（正态性/方差齐性/选择理由）→ 5 推断结果（统计量/p/Holm/BH/效应量 CI 表 + 逐项解读 +
事后比较）→ 6 结果解读与限制（显著≠实际重要、相关≠因果、缺口、限制）→ 7 复现与代码环境（版本/种子/输入
sha256/脚本 sha256/复跑命令）。必须包含"缺口""限制""效应量""置信区间""多重比较""假设"。

## 13. `result.json` 与 `output_contract`

```json
{"case_id": "SYN-STAT-01", "status": "ok", "summary": "Dataset data.csv (61 rows raw, 60 rows analysed); 6 variable(s); 4 test(s) planned (4 ok, 0 not testable); 4 significant before / 4 after Holm adjustment; 4 figure(s).",
 "counts": {"rows_raw": 61, "rows_analysis": 60, "variables": 6, "tests": 4, "tests_ok": 4, "not_testable": 0,
            "significant": 4, "significant_adj_holm": 4, "figures": 4},
 "alpha": 0.05, "correction": "holm",
 "contract": {"descriptives": "results/descriptives.json", "…": "…"},
 "files": ["analysis_plan.json", "…", "figures/fig_a1.svg", "results/descriptives.json", "result.json"],
 "limitations": ["…"],
 "run": {"skill": "statistical-analysis-interpretation", "generated_at": "…", "workflow": ["probe_env.py", "…"]},
 "descriptives": "results/descriptives.json",
 "inferential_tests": "results/inferential_tests.json",
 "effect_sizes": "results/effect_sizes.json",
 "report": "results/report.md",
 "figures": "results/figure_manifest.json"}
```

- **每个 `output_contract` 字段都是 result.json 的顶层键**，值为实际写出的相对路径；文件写到 `/app/output/<target>`。
- 映射（`assemble_outputs.map_contract`，匹配 key + target 文件名）：
  1. `descript/summary_stat/stats_table/description` → `descriptives.json`
  2. `assumption/normal/levene/diagnostic` → `assumptions.json`
  3. `effect` → `effect_sizes.json`
  4. `clean/quality/wrangl/missing/dedup` → `cleaning_log.json`（`.csv` 或 key 含 `clean_data` → `clean_data.csv`）
  5. `figure/chart/plot/svg` → `figure_manifest.json`（若 target 以 `.svg` 结尾则写首张图 SVG 到该路径）
  6. `dictionary/schema/snapshot/raw/metadata` → `data_snapshot.json`
  7. `repro/version/seed/environment/code` → `reproducibility.json`
  8. `plan/protocol` → `analysis_plan.json`
  9. `test/infer/significan/hypothes` → `inferential_tests.json`（`.csv` → `tests_table.csv`）
  10. `.md` 或 `report/narrative/summary/interpret` → `statistics_report.md`；`.csv` → `descriptive_table.csv`
  11. `result/analysis/all` → `analysis_results.json`；`data` → `data_snapshot.json`；默认 → `analysis_results.json`
- 固定写出所有标准产物；`status` 由 `assemble_outputs.py` 依据数据行、检验可检验性与计划判定。
- `validate_output.py`（61 项）检查：文件存在、契约字段与文件、case_id 一致、输入 sha256、清洗计数/缺失/重复/
  analysis_rows、CSV 行列、描述统计 n 与 clean 行一致、检验完整性（ok 与 not_testable）、p 范围、效应量/CI、
  p_adj 重算一致、显著标志一致、假设与效应量表覆盖、SVG 文本与图注、复现记录、报告数字与必需章节、状态诚实。
