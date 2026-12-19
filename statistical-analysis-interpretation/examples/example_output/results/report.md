# 统计分析与结果解读报告

- case_id: `SYN-STAT-01`
- 研究问题: Does outcome y differ between groups A and B, and across A/B/C? Is x1 correlated with y, and is cat associated with resp?
- 数据来源: `data.csv`（file，sha256 `8e5ebb460f05fdb7`），原始 61 行 → 清洗后 60 行用于分析
- 口径: alpha=0.05；多重比较校正=holm；bootstrap 重抽样=1000 次（固定种子）；缺失值不插补、按可用样本分析
- 结果概览: 分析 4 个检验（可检验 4 / 不可检验 0；显著 4，Holm 校正后显著 4）；数值变量 3 个，分类变量 3 个；图 4 张

## 1. 数据与口径

变量字典（来自输入数据字典与推断；单位未知时留空，不臆造）:

| 变量 | 类型 | 单位 | 说明 | 有效 n | 缺失 n | 缺失率 |
|---|---|---|---|---|---|---|
| y | numeric | score | primary outcome score | 58 | 2 | 3.33% |
| x1 | numeric | units | correlated covariate | 59 | 1 | 1.67% |
| x2 | numeric | units | unrelated covariate | 60 | 0 | 0.0% |
| group | categorical | - | - | 60 | 0 | 0.0% |
| cat | categorical | - | - | 60 | 0 | 0.0% |
| resp | categorical | - | - | 60 | 0 | 0.0% |

分析计划（4 项；来自 case 显式计划或自动草稿，可在 `analysis_plan.json` 复核）:

| ID | 类型 | 目标/变量 | 分组/自变量 | 焦点 | 来源 |
|---|---|---|---|---|---|
| A1 | two_group | y | group | yes | explicit case plan |
| A2 | multi_group | y | group | yes | explicit case plan |
| A3 | correlation | y | x1 | yes | explicit case plan |
| A4 | association | resp | cat | yes | explicit case plan |

## 2. 清洗与质量检查

- 重复记录: 完全重复行 **1** 行，处理=removed (kept first occurrence)；键重复=2（id 行，保留并提示人工核对）
- 缺失值: 分析行 60 行，完整行 57，含缺失行 3，缺失单元格 3 / 360
- 类型转换错误: 0 个（按缺失处理，未静默补 0）
- 越界/不允许取值: 0 项

缺失率（按列，仅列缺失>0 的变量）:

| 变量 | 缺失 | 缺失率 |
|---|---|---|
| y | 2 | 3.33% |
| x1 | 1 | 1.67% |

异常值（IQR 与 modified z/MAD；仅标记，不自动删除）:

| 变量 | n | IQR 越界数 | MAD 越界数 | IQR 下界 | IQR 上界 |
|---|---|---|---|---|---|
| y | 58 | 1 | 1 | 4.370 | 23.310 |
| x1 | 59 | 1 | 1 | 3.979 | 17.987 |
| x2 | 60 | 0 | 0 | -7.625 | 25.375 |

- 处理规则: exact duplicate rows removed (first occurrence kept)；missing values are not imputed and never treated as zero; available-case analysis per test；outliers detected with IQR (Q1-1.5*IQR, Q3+1.5*IQR) and modified z-score (MAD, |0.6745*(x-median)/MAD|>3.5)；outliers are flagged, not removed, unless plan.flags.exclude_outliers=true；numeric cells that fail parsing are coerced to missing and counted as coercion errors
- 警告: key column id has duplicate values (kept; manual review needed)；units from data dictionary: y=score, x1=units, x2=units

## 3. 描述统计

| 变量 | n | 缺失 | 均值 | SD | 中位数 | Q1 | Q3 | 最小 | 最大 | 偏度 | 均值 95% CI | 异常(IQR) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| y | 58 | 2 | 14.379 | 5.388 | 13.840 | 11.473 | 16.207 | 9.630 | 50.000 | 5.035 | 12.963 to 15.796 | 1 |
| x1 | 59 | 1 | 11.367 | 4.360 | 11.028 | 9.232 | 12.734 | 6.100 | 40.200 | 4.956 | 10.231 to 12.503 | 1 |
| x2 | 60 | 0 | 8.800 | 4.957 | 9.000 | 4.750 | 13.000 | 1.000 | 17.000 | 0.016 | 7.520 to 10.080 | 0 |

分类变量分布:

- **group**（n=60，缺失 0，唯一值 3）: A=20 (33.3%); B=20 (33.3%); C=20 (33.3%)
- **cat**（n=60，缺失 0，唯一值 2）: high=30 (50.0%); low=30 (50.0%)
- **resp**（n=60，缺失 0，唯一值 2）: no=30 (50.0%); yes=30 (50.0%)

## 4. 统计假设与检验选择

| 分析 | 方法 | 正态性（每组） | 方差齐性 | 选择理由 |
|---|---|---|---|---|
| A1 | Student t-test | A: Shapiro-Francia p=1.0000 pass; B: Shapiro-Francia p=1.0000 pass | Brown-Forsythe (Levene on medians) p=0.6428 | normality satisfied and variances homogeneous (Brown-Forsythe p=0.643): Student t-test selected |
| A2 | Kruskal-Wallis H test (tie-corrected) | A: Shapiro-Francia p=1.0000 pass; B: Shapiro-Francia p=1.0000 pass; C: D'Agostino-Pearson p=<0.001 fail | Brown-Forsythe (Levene on medians) p=0.3885 | normality not established for group(s) C: nonparametric Kruskal-Wallis selected |
| A3 | Spearman rank correlation | x1: D'Agostino-Pearson p=<0.001 fail; y: D'Agostino-Pearson p=<0.001 fail | - | normality not established (or small n): Spearman rank correlation selected |
| A4 | Chi-square test of independence | - | - | all expected counts >=5 (or table larger than 2x2): chi-square selected |

说明: 正态性检验 n>=20 用 D'Agostino-Pearson、n<20 用 Shapiro-Francia；方差齐性用 Brown-Forsythe（Levene 中位数版）；小样本或假设不满足时自动切换到非参数检验（Mann-Whitney / Kruskal-Wallis / Spearman / Wilcoxon）。

## 5. 推断结果（统计量、p 值、效应量与置信区间）

| 分析 | 比较/变量 | 方法 | n | 统计量 | p | Holm p | BH p | 效应量 (95% CI) | 大小 | 显著(Holm) |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | y by group | Student t-test | 38 | t=-10.134 df=36 | <0.001 | <0.001 | <0.001 | hedges_g=-3.219 (-4.401 to -2.585) | very large | yes |
| A2 | y by group | Kruskal-Wallis H test (tie-corrected) | 58 | H=50.670 df=2 | <0.001 | <0.001 | <0.001 | epsilon_squared=0.889 (0.890 to 0.890) | large | yes |
| A3 | x1 vs y | Spearman rank correlation | 57 | rho=0.953 df=55 | <0.001 | <0.001 | <0.001 | rho=0.953 (0.917 to 0.964) | large | yes |
| A4 | cat x resp | Chi-square test of independence | 60 | chi2=21.600 df=1 | <0.001 | <0.001 | <0.001 | cramers_v=0.600 (0.389 to 0.800) | large | yes |

逐项解读:

### A1 — y by group

A (mean 10.839, SD 0.860, n=19) vs B (mean 13.769, SD 0.922, n=19): mean difference -2.930 (95% CI -3.516 to -2.344); Student t-test t(36) = -10.134, p < 0.001; Hedges' g = -3.219 (very large; 95% bootstrap CI -4.401 to -2.585). This difference is statistically significant at alpha=0.05. The effect size is very large; the difference is both statistically and practically meaningful under conventional benchmarks, pending domain confirmation. In the family of 4 primary tests, Holm-adjusted p = p < 0.001 and BH-adjusted p = 8.69e-12 (the primary decision should use the adjusted p).

关键估计: mean_difference = -2.930（95% CI -3.516 to -2.344）。

### A2 — y by group

Kruskal-Wallis across 3 groups (A: median 10.570 (IQR 10.525-11.465, n=19), B: median 13.410 (IQR 13.365-14.305, n=19), C: median 16.680 (IQR 16.207-17.152, n=20); n=58): H(2) = 50.670, p < 0.001; epsilon-squared = 0.889 (large; 95% bootstrap CI 0.890 to 0.890). The omnibus difference is statistically significant at alpha=0.05. The effect size is large; the difference is both statistically and practically meaningful under conventional benchmarks, pending domain confirmation. In the family of 4 primary tests, Holm-adjusted p = p < 0.001 and BH-adjusted p = 1.32e-11 (the primary decision should use the adjusted p).

关键估计: epsilon_squared = 0.889（95% CI 0.890 to 0.890）。

事后两两比较（within-family Holm 校正）:

| 比较 | 方法 | 统计量 | p | Holm p | 效应量 |
|---|---|---|---|---|---|
| A vs B | Mann-Whitney U test (normal approximation, tie-corrected, continuity corrected) | 0.000 | <0.001 | <0.001 | rank_biserial=-1.000 |
| A vs C | Mann-Whitney U test (normal approximation, tie-corrected, continuity corrected) | 0.000 | <0.001 | <0.001 | rank_biserial=-1.000 |
| B vs C | Mann-Whitney U test (normal approximation, tie-corrected, continuity corrected) | 0.000 | <0.001 | <0.001 | rank_biserial=-1.000 |

### A3 — x1 vs y

Spearman rank correlation between x1 and y (n=57 complete pairs): rho = 0.953 (95% CI 0.917 to 0.964), r-squared = 0.908, p < 0.001. The association is statistically significant at alpha=0.05. This is a correlation, not evidence of causation; check for confounding, non-linearity and influential outliers. In the family of 4 primary tests, Holm-adjusted p = p < 0.001 and BH-adjusted p = 1.61e-29 (the primary decision should use the adjusted p).

关键估计: correlation = 0.953（95% CI 0.917 to 0.964）。

### A4 — cat x resp

Contingency table of cat (rows: high, low) by resp (cols: no, yes), n=60: chi-square(1) = 21.600, p < 0.001; Cramer's V = 0.600 (large; 95% bootstrap CI 0.389 to 0.800); minimum expected count 15.00, 0 cells <5. The association is statistically significant at alpha=0.05. Cross-tabular association does not establish causation; check confounding and study design. In the family of 4 primary tests, Holm-adjusted p = p < 0.001 and BH-adjusted p = 3.36e-06 (the primary decision should use the adjusted p).

关键估计: cramers_v = 0.600（95% CI 0.389 to 0.800）。

多重比较: 主检验族 4 个，同时给出 Holm 与 Benjamini-Hochberg 校正 p；主判定建议以校正 p 为准。

## 6. 结果解读与限制

- 统计显著 ≠ 实际重要：请结合效应量大小、置信区间与领域阈值判断；不把 p 值当作"证明有效"。
- 相关不等于因果；观察性数据中的关联可能由混杂、选择或测量误差解释。
- 假设检验的结论只在所用模型（正态性、方差齐性、独立性、线性）成立时成立；本报告已列出假设检查结果。

需要人工确认 / 缺口:

- [A2] limitation: omnibus tests do not identify which groups differ; see post-hoc comparisons
- [A2] assumption_violation: normality rejected for group C (D'Agostino-Pearson p=2.00e-11)
- [A3] limitation: correlation does not imply causation
- [A3] limitation: association may be confounded or non-linear
- [A3] assumption_violation: normality rejected for group x1 (D'Agostino-Pearson p=6.72e-22)
- [A3] assumption_violation: normality rejected for group y (D'Agostino-Pearson p=6.40e-22)
- [A4] limitation: association is not causation
- [A4] limitation: sparse cells reduce reliability of the statistic
- missing_data: missing values present; available-case analysis used, no imputation
- cleaning_warning: key column id has duplicate values (kept; manual review needed)
- cleaning_warning: units from data dictionary: y=score, x1=units, x2=units

限制:

- 缺失机制（MCAR/MAR/MNAR）无法仅凭数据验证；本分析按可用样本处理，未做插补。
- 重复行仅按结构与键检测，是否为真实重复需人工确认；异常值是统计标记而非已证实的录入错误。
- 效应量的标准化 CI 为固定种子 percentile bootstrap（1000 次）；Mann-Whitney / Wilcoxon 的 p 使用带并列校正与连续性校正的正态近似。
- 单位来自数据字典；缺失时未臆造单位。多变量/混杂调整不在本计划的单变量比较范围内。

## 7. 复现与代码环境

- 运行环境: Python 3.14.6（macOS-27.2.1-arm64-arm-64bit-Mach-O）｜引擎: statlib.py（纯标准库，无网络）
- 随机种子: 20240101（bootstrap 每次分析派生固定种子，结果确定性可复现）
- 输入快照: `data.csv` sha256 `8e5ebb460f05fdb7843dab0d83a2bee7d5dad7187cc8dbe9ea1a902aa216cec9`（61 行）
- 脚本 sha256: statlib.py=e3598f33c9eb；load_data.py=40e9781fd28b；make_plan.py=d58c58773971；clean_data.py=c30b77771476；analyze.py=2ad35f77cd72；make_figures.py=44c70b9b77af；assemble_outputs.py=732c67ca0d2f；validate_output.py=723cde221209
- 复跑: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`
- 产物: 分析计划、数据快照、清洗日志、描述统计、假设检查、推断检验、效应量、图表、本报告与 result.json。

