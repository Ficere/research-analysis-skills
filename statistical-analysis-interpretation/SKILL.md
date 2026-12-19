---
name: statistical-analysis-interpretation
description: 对固定科研数据做可复核的统计分析：从 CSV/TSV/JSON/SQLite 读取数据并合并数据字典（类型、单位、缺失码、范围），做重复/缺失/异常/类型转换/越界检查（不静默改数、不插补、异常只标记），输出描述统计，先检验正态性与方差齐性再按设计自动选择 t/Welch/ANOVA/Mann-Whitney/Kruskal-Wallis/相关/卡方/Fisher/配对检验，给出效应量与置信区间、Holm/BH 多重比较校正、统计显著与实际意义的区分解读、SVG 图表与完整复现记录（种子、输入 sha256、脚本哈希）。适用于「比较几组差异/相关性强弱/分类变量关联」「清洗数据并给出统计结论和依据」「复现并解释统计结果」等请求；不适用于实验设计、样本量估算或论文写作。
---

# 统计分析与结果解读：给出结果，也保留计算依据

把一份带着缺失值、重复记录、异常值和字符串数值的数据，处理到**可以统计**的状态，再按研究问题
完成描述统计、假设检查、推断检验、效应量与置信区间，并把结论翻译成科研人员能判断的表述：
统计显著不等于实际重要，相关不等于因果，缺失与异常不掩盖、不静默修改。

## 何时使用

- 「比较 A/B（或 A/B/C）几组的某指标有没有差异、差异多大」「两个变量有没有相关、多强」
  「两个分类变量是否有关联」「清洗这份数据并给出统计结果与解读」「复现这组统计结论」。
- 输入：`/input/case.json`（研究问题、可选 `analysis_plan`/`analyses`/`comparisons`、`outcome`/`group`/
  `predictors`、`alpha`、`correction`、`data_dictionary`、`data_file`/`table`/`sql`、`output_contract`）+
  `/input/task.md` + 数据文件（CSV/TSV/JSON 记录列表/SQLite `.db/.sqlite` 中的表或 SQL 查询结果）。

**不适用**：实验方案设计、样本量/检验效能估算、论文写作；生存分析/混合模型/贝叶斯建模等本引擎
未实现的高级方法；因果推断（本 Skill 只报告关联并提示混杂限制）；联网取数；编造缺失的单位或数据。

## 运行契约

| 项 | 约定 |
|---|---|
| 安装位置 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下数据文件；数据目录/SQL 由 case 提示或自动选择 |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 依赖 | 仅 Python 3 标准库（内建统计引擎 `statlib.py`：分布函数、检验、bootstrap、SVG）；无网络 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接、无二进制（图只有 SVG 文本） |
| 输出 | `analysis_plan.json`、`data_snapshot.json`、`cleaning_log.json`、`descriptives.json`、`assumptions.json`、`inferential_tests.json`、`effect_sizes.json`、`analysis_results.json`、`reproducibility.json`、`descriptive_table.csv`、`tests_table.csv`、`clean_data.csv`、`figure_manifest.json`、`figures/*.svg`、`statistics_report.md`、`result.json`；并按 `output_contract` 映射字段到要求的相对路径 |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对路径），另含 `status`、`summary`、`counts`、`alpha`、`correction`、`contract`、`files`、`limitations`、`run` |
| 状态 | `ok`（有数据且所有计划检验可检验）｜`partial`（有不可检验的检验/无检验但有计划）｜`failed`（无数据行或无数据集）。由 `assemble_outputs.py` 填写，不手改 |

## 不可违反的规则

1. **先读数据字典与口径**：变量类型、单位、缺失码、允许取值/范围、id 列；单位未知就留空，不臆造。
   id 列与空列不参与分析。
2. **不静默改数**：缺失值不插补、不当 0；数值列里无法解析的字符串转为缺失并计入 `coercion_errors`；
   文本数字（含单位后缀）可按数值解析并记 `unit_notes`。每项清洗动作写进 `cleaning_log.json`。
3. **重复可解释**：完全重复行默认删除并保留首行、记录行号（`plan.flags.dedup=false` 可保留）；键/ID 重复
   只标记不删除（无法自动判断哪行正确），提示人工核对；报告删除/保留的行数。
4. **异常值只标记**：IQR（Q1−1.5·IQR, Q3+1.5·IQR）与 modified z（MAD，阈值 3.5）双规则；默认不删除；
   仅当 `plan.flags.exclude_outliers=true` 时才排除分析结局中的 IQR 异常行并记录。
5. **先假设、后选择检验**：两组/多组先做正态性（n≥20 用 D'Agostino-Pearson，n<20 用 Shapiro-Francia）
   与方差齐性（Brown-Forsythe/Levene 中位数版）；小样本（任一组 n<8）或假设不满足 → 非参数
   （Mann-Whitney U / Kruskal-Wallis / Spearman / Wilcoxon）；正态且方差齐 → Student t / ANOVA；
   正态但方差不齐 → Welch t（多组退化为 Kruskal-Wallis）。选择理由写进 `method_selection.reason`。
6. **效应量与置信区间成对出现**：t 检验给均值差 + 95% CI、Hedges' g + bootstrap CI；ANOVA 给 eta²/omega² +
   CI；Kruskal-Wallis 给 epsilon² + CI；相关给 r/rho + CI 与 r²；卡方/Fisher 给 Cramér's V + CI（2×2 期望频数<5
   用 Fisher 精确检验并给 OR）；配对给 dz 或 rank-biserial + 中位差 CI。CI 方法（解析/固定种子 bootstrap）要标注。
7. **多重比较**：主检验族同时计算 Holm 与 BH 校正 p；主判定以校正 p 为准并写入
   `significant_adj_holm`；事后两两比较在各自族内做 Holm；报告里同时给出原始 p 与校正 p。
8. **结果解读不越界**：区分统计显著与实际意义（按效应量基准与领域阈值提示）；不用"证明"；相关不称因果；
   不显著写"无统计证据"而非"没有差异"；每项写清 n、缺失/剔除行、假设检查结论、方向、CI 与限制。
9. **不可检验就诚实标注**：组别不足、方差为零、样本过少、列缺失等 → `status=not_testable` + `reason`，
   `p_value`/`effect_size` 为 null，不编造数字；报告列为缺口。
10. **可复现**：输入文件 sha256、Python/平台版本、随机种子、bootstrap 次数、脚本 sha256、复跑命令写入
    `reproducibility.json`；bootstrap 使用固定派生种子，结果确定性。
11. **数据库字段**：SQLite 用只读连接；记录表名/列类型/SQL；类型错误、空表、连接失败要说明并在报告限制中列出。
12. **只读输入、不预置答案**：不读 `/app/output` 旧产物/他人提交、不联网、不写死案例答案；只交真实运行产物。

## 工作流（按顺序执行）

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

看输出：`case_id`、问题、`contract_keys`、`data_dict`、文件/表（列名与行数）、`hints`、`analysis_plan_hint`。
通读 `$W/case_summary.json` 与 `$I/task.md`，确认研究问题、目标变量/分组、数据字典/单位、时间/设计、
输出契约与需要特别说明的约束。

### Step 1 — 加载数据（自动或按提示选择数据集/表/SQL）

```bash
python3 "$SKILL/scripts/load_data.py" --input "$I" --work "$W"
```

输出 `dataset.json` / `schema.json`。检查：选中了哪张表（`available_tables`）、每个变量的 dtype/role/单位/
缺失/取值水平、`coercion_errors` 数量。若选错数据集：在 `case.json` 的 `data_file`/`table`/`sql` 指定，
或直接修改 `$W/case_summary.json` 的 `analysis_hints` 后重跑 Step 1。

### Step 2 — 起草并核对分析计划

```bash
python3 "$SKILL/scripts/make_plan.py" --input "$I" --work "$W"
```

输出 `$W/analysis_plan.json`：`alpha`、`correction`、`flags`、描述变量与 `analyses`
（`two_group`/`multi_group`/`correlation`/`association`/`paired`/`descriptive`，含 `outcome`/`group`/`groups`/
`x`/`y`/`test`/`paired`/`focus`/`reason`）。
**必读 task.md 并核对/编辑**：问题问到的组别、结局、自变量是否在计划中；是否要指定 `groups`、显式 `test`、
`paired`、`exclude_outliers`、`correction`；无关的自动候选可删除或标 `focus=false`。改完再继续。

### Step 3 — 清洗与质量检查

```bash
python3 "$SKILL/scripts/clean_data.py" --input "$I" --work "$W"
```

输出 `$W/cleaning.json`。检查 `exact_duplicates`、`key_duplicates`、`missing.per_column`、`coercion_errors`、
`out_of_range`、`outliers`（IQR 与 MAD 行号/值）、`analysis_rows`、`flags`、`warnings`。
若清洗规则与题目要求冲突（例如要求保留重复行）：改 `analysis_plan.json` 的 `flags` 后重跑。

### Step 4 — 统计分析

```bash
python3 "$SKILL/scripts/analyze.py" --input "$I" --work "$W"
```

输出 `$W/results.json`（descriptives / tests / assumptions / gaps）。逐项检查：
- 检验方法与 `method_selection.reason` 是否合理（正态/方差/小样本 → 参数或非参数）；
- `p_value`、`p_adj_holm`、`p_adj_bh`、`effect_size`（值/CI/大小）、`estimate` CI、`posthoc`；
- `significant` 与 `significant_adj_holm` 的区分；`not_testable` 的原因；
- interpretations 是否区分显著性与实际意义、是否写清 n/假设/限制。
若方法选择与任务要求不符（如题目明确要求 Welch 或配对）：在计划里加 `test`/`paired` 重跑 Step 2–4。

### Step 5 — 图表（仅 SVG 文本）

```bash
python3 "$SKILL/scripts/make_figures.py" --work "$W"
```

输出 `figures/fig_a*.svg` 与 `figures_manifest.json`（类型、标题、说明、分析 ID）。图只渲染与表格一致的数字。

### Step 6 — 组装交付物

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

生成 15 个固定产物 + `figures/*.svg` + `result.json`，并按 `output_contract` 写映射副本（`result.json`
顶层含每个契约字段 = 相对路径）。

### Step 7 — 校验门禁（必须 PASS）

```bash
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

`VALIDATE PASS (n checks)` 才算完成；`FAIL` 指出具体不一致（如 p_adj 无法由 p 重算、效应量缺失、
clean_data 行数不符、报告缺关键段落/数字、图不是 SVG 文本、状态夸大）。修数据/计划后重跑，不绕过校验。

### Step 8 — 读报告收尾

通读 `$O/statistics_report.md`：数据口径、清洗与质量（缺失/异常/重复/类型/单位）、描述统计、
假设与检验选择、推断结果（统计量/p/Holm/BH/效应量/CI）、解读与限制（缺口、人工确认项）、复现。
与 JSON 数字核对一致。一键复跑（可选）：
`python3 "$SKILL/scripts/run_all.py" --input "$I" --work "$W" --output "$O"`。

## 输入适配

- 数据文件：CSV/TSV（自动识别分隔符，UTF-8 BOM 兼容）、JSON 记录列表/列式字典、JSONL、SQLite
  （`.db/.sqlite/.sqlite3` 读取全部用户表；`case.json` 给 `data_file`+`sql` 时执行只读 SQL）。
- 数据集选择：`analysis_hints`（`data_file`/`table`/`dataset`/`sql`）→ 问题文本与表/文件名匹配 → 最大表。
- 数据字典：`data_dictionary`/`dictionary`/`variables`/`columns`/`codebook`，支持 dict-of-dicts（`unit`/`type`/
  `description`/`missing_codes`/`allowed_values`/`range`）或 list-of-dicts。未匹配的字典键列在 `dictionary_unmatched`。
- 分析提示：`analysis_plan`/`analyses`/`comparisons`/`tests`（显式条目，优先），或 `outcome`/`group`/`predictors`；
  都没有时按问题关键词+数据特征自动起草（`reason` 以 `auto:` 开头，必须复核）。
- 其它字段：`alpha`/`significance_level`、`correction`（holm/bh/none）、`seed`、`id_column`/`key`、
  `exclude_outliers`、`dedup`/`drop_duplicates`。

## 异常与降级

| 情况 | 处理 |
|---|---|
| 无数据文件/空表/0 行 | `status=failed`、空描述统计、`limitations` 写明；仍产出文件并通过校验（诚实失败） |
| SQLite 连接/查询失败 | `load_data.py` 报 `LOAD_WARN`，回退到提示表/最大表或标记无数据；报告限制 |
| 列名/字典键不一致 | `dictionary_unmatched` 列出；不做猜测映射；单位缺失留空 |
| 数值列含非数字 | 计入 `coercion_errors`、按缺失处理（不静默补 0），报告警告 |
| 缺失比例过高 | `high_missing` 标记、按可用样本并报告 n；不插补 |
| 完全重复 / 键重复 | 完全重复按计划删除并记行号；键重复保留并提示人工核对 |
| 异常值 | IQR/MAD 双规则标记；默认不删；`exclude_outliers` 才排除并记录 |
| 组别不足 / 组内方差为 0 / n 太小 | `not_testable` + 原因；不伪造统计量；报告缺口，状态 `partial` |
| 正态性或方差齐性不满足 | 自动切换非参数/Welch；`assumptions`/`gaps` 记录违反项；解读写限制 |
| 期望频数<5（列联表） | 2×2 用 Fisher 精确检验 + OR；更大表保留卡方但标注期望频数不足 |
| 常数变量/零方差相关 | `not_testable`（相关/检验不定义），报告缺口 |
| 计划为空且问题无法推断 | 仍做描述统计；`partial`（若有计划但无检验）；提示补充 `analysis_plan` |
| 输出契约字段未知 | 按关键词映射（见 `reference/output_schema.md`）；无法判断时写 `analysis_results.json` 并在报告说明 |

## 参考与模板

- `reference/analysis_policy.md`：清洗规则、检验选择、效应量/CI、多重比较、解读与限制的完整规则。
- `reference/output_schema.md`：每个输出文件字段、`result.json` 与 `output_contract` 映射。
- `reference/quality_checklist.md`：交付前逐项核对表与常见统计误用对照。
- `templates/analysis_plan.template.json`：`analysis_plan.json` 模板（含显式分析条目示例）。
- `examples/`：合成输入与示例输出（`SYN-STAT-01`，明确非正式案例答案）。

## 自检与限制

```bash
python3 scripts/selfcheck.py --work work    # 合成案例端到端 + 8 个负例 + 空数据诚实失败 + SQLite 路径 + 确定性
```

- 仅使用 `/input` 数据、数据字典与题目声明；不联网、不臆造单位/样本量/缺失机制。
- 正态性/方差齐性为近似检验；小样本下非参数检验效能有限；bootstrap CI 为固定种子百分位法。
- Mann-Whitney/Wilcoxon 的 p 采用带并列与连续性校正的正态近似；极大样本与极端并列时与精确检验略有差异。
- 单变量比较与相关/列联分析，不做多变量调整、交互作用、生存分析或因果推断；这些限制写入报告。
- 字段 schema 异常时可能漏识别：报告必须如实写限制，不补造结果。
