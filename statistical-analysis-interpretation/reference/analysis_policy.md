# 统计分析策略（analysis policy）

本文件是 `load_data.py` / `make_plan.py` / `clean_data.py` / `analyze.py` / `make_figures.py` 的行为规范。
与代码不一致处以代码为准，并更新本文件。

## 1. 加载与口径（load_data.py）

- 支持 CSV/TSV（自动识别分隔符、UTF-8 BOM）、JSON 记录列表/列式字典、JSONL、SQLite（全部用户表；
  `case.json` 提供 `data_file`+`sql` 时用只读连接执行 SQL）。
- 数据集选择顺序：`analysis_hints`（`table`/`dataset`/`data_file`/`sql`/`primary_dataset`）→ 问题文本命中表名/
  文件名 → 行数最多的表。所有候选列在 `available_tables`。
- 类型推断：非缺失值中 ≥90% 可解析为数字 → numeric；日期形态 → date；其余 categorical；全空 → empty。
  数据字典 `type/dtype` 可覆盖推断（num/float/int/continuous → numeric；cat/nominal/ordinal/factor/string → categorical；
  date/time → date）。`role=id` 的列（名称匹配 id/index/no/row/record/... 或 `_id` 后缀，或唯一整数且值域像序号）
  不参与分析；`role=empty` 也不参与。
- 缺失码：默认 `""`、`na`、`n/a`、`nan`、`null`、`none`、`?`、`-`、`--`、`.`、`#n/a`、`missing`、`unknown`，
  以及数据字典的 `missing_codes`（不区分大小写）。
- 数值解析：纯数字/带千分位逗号；带单位后缀的字符串（`12.3 mg`）解析为数值并记 `unit_notes`；
  无法解析 → 置空并记 `coercion_errors`（不补 0）。
- 每列输出：dtype、role、unit、description、missing_codes、allowed_values、range、n_missing、missing_pct、
  n_unique、levels（分类前 20 个取值+频数）、min/max（数值）。

## 2. 分析计划（make_plan.py）

- 计划来源优先级：
  1. `analysis_plan` / `analysis_plan_hint` / `comparisons` / `tests` / `analyses`（list 或 dict 包装）——规范化为
     `analyses`（`reason="explicit case plan"`）；
  2. `outcome`+`group`（and `groups`）→ 一组比较；`outcome`+`predictors`（numeric）→ 相关；
  3. 自动草稿（`reason="auto: ..."`）：
     - 相关：所有数值变量两两组合，按问题关键词命中（各 +1.5，两个都命中 +4）、correlation 线索（+0.5）与
       |Pearson r|（+1.5·|r|）打分，取前 5；
     - 组间比较：分类变量（2–8 水平，且 ≥2 组各 ≥3 条） × 数值变量，按关键词命中（各 +2）、比较线索（+0.75）
       与 eta²（+1.0·eta²）排序，取前 6；2 组 → `two_group`，>2 组 → `multi_group`；
     - 列联：分类变量两两，按关键词命中（各 +2）与 assoc/correlation 线索（+0.5）排序，取前 3。
- `analysis_id` 为 `A1..An`；`focus` 表示是否高置信（显式条目恒 true；自动条目按分数阈值）。
- `alpha`（默认 0.05）、`correction`（`holm`/`bh`/`none`，默认 `holm`）、`seed`（默认 20240101）、
  `flags.dedup`（默认 true）、`flags.exclude_outliers`（默认 false）、`flags.missing_policy`。
- 描述统计覆盖所有非 id、非空列；`descriptives.by_group` 对计划中用到的分组列给出分组统计。
- 修改方式：编辑 `work/analysis_plan.json`（或 case 的 `analysis_plan`）后重跑 clean_data→analyze。

## 3. 清洗与质检（clean_data.py）

- 完全重复行：按全部原始列的类型化值比较；默认删除保留首行（`dedup=true`），记录原始行号与列清单；
  `dedup=false` 时保留并标记。
- 键/ID 重复：`id_column`/`key` 提示或自动检测含重复的 id 类列；只标记（`key_duplicates`），不删除。
- 缺失：`per_column`（missing, pct, dtype, role）、`complete_rows`、`rows_with_missing`、`total_cells`、
  `missing_cells`（仅统计非 id、非空的分析列）；>50% 缺失的列列入 `high_missing_columns`。
- 类型转换错误：`coercion_errors` 按列聚合（数量+示例），按缺失处理。
- 越界：数据字典 `range`（list/dict/"lo-hi" 字符串）与 `allowed_values`；越界/不允许取值记 `out_of_range`。
- 异常值：每个数值列 `outliers[col]`：
  - `iqr`：`low=Q1-1.5*IQR`、`high=Q3+1.5*IQR`、`n`、`rows`、`values`；
  - `modified_z`：`|0.6745*(x-中位数)/MAD| > 3.5` 的 `n`、`rows`、`values`。
  默认只标记不删除；`exclude_outliers=true` 时排除"分析结局列中 IQR 异常"的行并记 `excluded_outlier_rows`。
- 单位：数据字典 `unit/units` 收集到 `unit_notes.units`；`unit_notes.examples` 记录解析时剥离的单位。
- 输出 `analysis_rows`（最终用于分析的行号集合）、`rules_applied`、`flags`、`warnings`、`gaps`。

## 4. 假设检查与检验选择（analyze.py）

- 正态性 `normality_test(x)`：n≥20 → D'Agostino-Pearson（偏度+峰度 omnibus，K²~χ²(2)）为主，Shapiro-Francia
  作为 secondary；8≤n<20 → Shapiro-Francia 为主；n<8 → Shapiro-Francia（n≥5）或不可解释（passed=None）。
  Shapiro-Francia：正态分数相关系数 W'，Royston (1993) 近似 p 值。`passed = p > alpha`。
- 方差齐性：Brown-Forsythe（对 |x−组中位数| 做单因素 ANOVA），`valid/p`。
- 两组比较（`two_group`）：
  - 显式 `test`：`welch` → Welch t；`student`/`t` → Student t；`mann_whitney`/`mw` → Mann-Whitney U；
  - 否则：任一组 n<8 → Mann-Whitney；任一组正态性未通过（passed 非 True）→ Mann-Whitney；
    方差齐性 p<alpha → Welch t；否则 Student t。理由写入 `method_selection.reason`。
- 多组比较（`multi_group`）：2 组时按两组处理；>2 组：
  - 显式 `test`：`anova` → 单因素 ANOVA；`kruskal` → Kruskal-Wallis；
  - 否则：任一组 n<8 或正态性未通过或方差齐性 p<alpha → Kruskal-Wallis；否则 ANOVA。
  - 总体检验显著（p<alpha）时做事后两两比较：ANOVA 族用 Welch t，Kruskal 族用 Mann-Whitney；各自族内 Holm 校正，
    输出 `posthoc[{pair, method, statistic, p_value, p_adj_holm, p_adj_bh, estimate, effect_size}]`。
- 相关（`correlation`）：x/y 数值列，完整对 n≥3；显式 `spearman`/`pearson` 优先；否则两变量正态均通过 →
  Pearson，否则 Spearman；同时报告 `pearson` 与 `spearman` 结果。
- 列联（`association`）：x/y 分类列，完整对 n≥4；水平取数据中出现的前 8 个；构建 r×c 列联表；
  卡方检验；若 2×2 且最小期望频数<5 或任一期望<5 → Fisher 精确检验（双侧）为 primary 并给 OR（零格不校正，标注）；
  更大表但期望频数<5 → 保留卡方并在限制/缺口说明。
- 配对（`paired`）：列 x（前）与 y（后）完整对，差值 d=y−x，n≥2；差值正态性检查；显式 `paired_t`/`wilcoxon`；
  否则 n<8 或差值非正态 → Wilcoxon 符号秩，否则配对 t。
- 不可检验条件：组水平不足、每组 n<2、零方差、完整对不足等 → `status=not_testable` + `reason`。

## 5. 统计量、效应量与置信区间

| 设计 | 检验 | 统计量 | 效应量 | 置信区间 |
|---|---|---|---|---|
| 两组（参数） | Student / Welch t | t, df | Hedges' g（+Cohen's d） | 均值差 95% CI（解析，t 临界值）；g 的 bootstrap CI |
| 两组（非参） | Mann-Whitney U（正态近似、tie+连续性校正） | U1, U2, z | rank-biserial r = 2U1/(n1·n2)−1 | bootstrap CI；中位差无解析 CI |
| 多组（参数） | 单因素 ANOVA | F(df1, df2) | eta²（+omega²） | eta² bootstrap CI |
| 多组（非参） | Kruskal-Wallis（tie 校正） | H(df) | epsilon² = H/(N−1) | epsilon² bootstrap CI |
| 相关 | Pearson / Spearman | r / rho, t, df | r（r²）/ rho | Fisher z CI（Pearson/Spearman 解析）；Spearman 另给 bootstrap CI |
| 列联 | 卡方 / Fisher 精确 | chi²(df) 或 p_two_sided/OR | Cramér's V | bootstrap CI |
| 配对（参数） | 配对 t | t(df) | Cohen's dz | 均值差解析 CI；dz bootstrap CI |
| 配对（非参） | Wilcoxon 符号秩（正态近似） | W+, z | rank-biserial | 中位差 bootstrap CI |

- bootstrap：1000 次，百分位法（2.5%/97.5%）；每次分析用固定派生种子
  `seed + int(sha1(analysis_id)[:6],16) % 100000`，重跑一致。
- 效应量大小基准（`magnitude_label`）：标准化的 d/g/dz：0.2 小 / 0.5 中 / 0.8 大；r/rho/V/rank-biserial：
  0.1 小 / 0.3 中 / 0.5 大（Cramér's V 阈值随自由度变化，仅作参考）；eta²/epsilon²/omega²：
  0.01 小 / 0.06 中 / 0.14 大。解读里同时说明这些是经验基准，实际意义需结合领域阈值。
- 方向：均值差/中位差为 group1−group2；相关为符号；关联为是否存在；`significant` 与 `significant_adj_holm` 分开。

## 6. 多重比较

- 主检验族 = 所有可检验的主分析（`ok` 且 p 非空）。同时计算 Holm（step-down）与 Benjamini-Hochberg FDR，
  写入每个检验的 `p_adj_holm`、`p_adj_bh`、`significant_adj_holm`、`significant_adj_bh`。
- `plan.correction=holm` 时主判定以 `significant_adj_holm` 为准（解读追加校正 p 说明）；`none` 时校正 p 与 p 相同。
- 事后两两比较在各自分析族内单独做 Holm/BH（不与主检验族混合）。
- 解读必须同时出现原始 p 与校正 p（单检验时可只写原始 p；多检验时写明族大小与校正 p）。

## 7. 解读与状态

- 解读模板：`<方法> (<组统计>)：<估计/差异><CI>；<统计量>，<p>；<效应量><CI>；该差异<显著/不显著>；<实际意义提示>`
  - 显著且效应小 → 明确写"统计显著但效应小，需结合领域阈值"；
  - 显著且效应中/大 → 写"统计与实际意义均较明显，待领域确认"；
  - 不显著 → 写"无统计证据，不等于无差异；CI 给出仍兼容的效应范围"。
- 相关解读必须写"相关不蕴含因果"并提示混杂/非线性/异常值。
- 列联解读提示"关联不建立因果"与期望频数/稀疏单元限制。
- 缺口与限制进入 `results.gaps` 与报告第 6 节：不可检验原因、假设违反、缺失/重复/异常/类型错误/单位缺失、
  期望频数不足、小样本、bootstrap 次数、非参数 p 近似等。
- `status`（assemble）：`failed`（无分析行或无数据）；`partial`（存在 not_testable 检验，或计划有检验但无检验结果）；
  其他 `ok`。纯描述（计划无检验）且有数据 → `ok`。
