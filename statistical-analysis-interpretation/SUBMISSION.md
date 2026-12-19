# SUBMISSION — 统计分析与结果解读：给出结果，也保留计算依据

## 好任务

**真实问题**：科研人员拿到的往往不是干净的表，而是实验测量记录、临床随访表、组学结果表、问卷导出
或数据库查询结果；要回答的问题很具体：两组之间有没有差异、差异多大、结论有多确定、能不能写进报告。
现有 AI/统计工具几分钟就能算出一串数字，但数字之外的问题更多：缺失值被当 0 或整行无说明删除；异常值
没识别就进均值；重复记录让样本量凭空变大；三组数据塞进两样本 t 检验；正态性/方差齐性从不检验，非正态
小样本照样套参数方法；只报 p 值，没有效应量、没有置信区间，p=0.04 写成"证明有效"；多重比较不校正；
单位（μg/mg）与字段类型（字符串/数值）全程没人交代；换台机器因包版本不同而跑不出来。

**为什么值得做**：统计结论要能进入报告与复核，必须满足三点：清洗每一步有记录（删了哪行、缺了多少、
异常是谁、为什么）、检验方法与数据分布/设计匹配且选择理由可查、每个结论绑定效应量与置信区间并能区分
统计显著与实际意义。本 Skill 把"数据字典 → 清洗质检 → 假设检查 → 自动选择检验 → 效应量/CI →
多重比较 → 解读 → 图/复现 → 校验门禁"固化成可重复流程；平台用固定 3 案例（UCI Concrete/Iris/Wine 等
快照与 SQLite 库）、基础 Agent vs Skill Agent 对照（3 次重复）评效果与增益。

**边界**：不做实验方案设计、样本量/效能估算或论文写作；不做生存分析/混合模型/贝叶斯等引擎未实现方法；
不做因果推断（只报告关联并提示混杂限制）；不联网、不编造缺失单位或数据。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；何时使用、运行契约、12 条不可违反规则、
Step 0–8 流程、输入适配、异常降级、参考/模板、自检与限制）。

**核心思想**：**一步一记录，先假设后检验，每个结论绑定效应量与区间**。`data_snapshot.json` 固定数据来源
（文件/表/SQL + sha256）、列字典与单位；`cleaning_log.json` 固定清洗动作与行号；`assumptions.json` 固定
每组正态性/方差齐性与检验选择理由；`inferential_tests.json` 固定统计量、原始 p、Holm/BH 校正 p、效应量、
CI、估计与解读；`effect_sizes.json` 单独汇总；`reproducibility.json` 固定种子、版本、输入/脚本哈希；
`statistics_report.md` 把数据口径、清洗、描述、假设、推断、解读与限制讲清楚；图只有 SVG 文本。

**文件清单**（46 个文本文件，约 550 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/statlib.py` | 纯标准库统计引擎：数据加载（CSV/TSV/JSON/JSONL/SQLite）、类型推断、描述统计、分布函数（normal/t/χ²/F，经不完全 beta/gamma）、正态性（D'Agostino-Pearson、Shapiro-Francia+Royston p）、方差齐性（Brown-Forsythe）、t/Welch/配对 t/ANOVA/Mann-Whitney/Wilcoxon/Kruskal-Wallis/Pearson/Spearman/卡方/Fisher、效应量与 bootstrap CI、Holm/BH、SVG 工具 |
| `scripts/probe_env.py` | 运行环境/可选包检测、`/input` 清单（无网络） |
| `scripts/read_case.py` | `case_id`、问题、契约、数据字典、分析提示、文件/表/SQLite 表清单（列/行数/sha256） |
| `scripts/load_data.py` | 选择数据集/表/SQL；类型推断与 role（id/空列排除）；数据字典合并（单位/缺失码/范围/允许值）；逐格类型化；coercion/单位备注 |
| `scripts/make_plan.py` | 规范化显式 `analysis_plan`/`comparisons`/`tests`/`outcome+group`；无提示时按关键词+方差/相关自动起草；alpha/correction/seed/flags |
| `scripts/clean_data.py` | 完全重复/键重复、缺失、类型转换错误、越界/不允许取值、IQR+MAD 异常值、单位备注；`analysis_rows` 与规则日志 |
| `scripts/analyze.py` | 描述统计（含 95% CI/偏度/异常计数/分组统计）、假设检查、检验选择、t/Welch/配对/ANOVA/KW/MW/相关/卡方/Fisher、事后比较、效应量+CI、Holm/BH、逐项解读、缺口 |
| `scripts/make_figures.py` | 均值±95%CI 柱状图、散点+最小二乘线、行百分比堆叠柱（仅 SVG 文本）+ 图注清单 |
| `scripts/assemble_outputs.py` | 15 个固定产物 + `figures/*.svg` + `result.json`；按 `output_contract` 写映射副本；报告渲染 |
| `scripts/validate_output.py` | 61 项校验门禁（契约、输入 sha256、清洗计数、CSV 行、描述 n、检验完整性、p 范围/显著标志、p_adj 重算、效应量/CI 一致、假设覆盖、SVG 文本、复现记录、报告数字/章节、状态诚实） |
| `scripts/run_all.py` | 一键按序执行 |
| `scripts/selfcheck.py` | 合成案例端到端（CSV 显式计划）+ 8 个负例 + 空数据诚实失败 + SQLite 自动计划 + 确定性 |
| `reference/*.md` | 统计策略、输出 schema 与契约映射、质量核对表与常见误用对照 |
| `templates/analysis_plan.template.json` | 分析计划模板（含 6 类分析条目示例） |
| `examples/` | 合成输入（case/data/task）与真实运行输出（标注示例，非正式案例答案） |

**关键设计（逐条对照评分点）**：

- **数据与口径**：CSV/TSV/JSON/JSONL/SQLite（表或只读 SQL）；数据字典合并（单位/类型/缺失码/范围/允许值）；
  id 列与空列不参与分析；字符串数值/带单位数值解析并记录；未知单位留空不臆造。
- **清洗可复核**：完全重复默认删除并记录行号（可关闭）；键/ID 重复只标记；缺失不插补不填 0 并报告 n；
  类型错误转缺失并计数；越界记录；IQR+MAD 双规则异常值只标记（可按计划排除并记录）。
- **假设驱动检验选择**：每组正态性（n≥20 D'Agostino-Pearson，n<20 Shapiro-Francia）+ Brown-Forsythe
  方差齐性；小样本/非正态 → 非参数；正态方差齐 → Student t/ANOVA；正态方差不齐 → Welch t；显式 test 优先；
  选择理由与假设结论写入输出。
- **效应量与区间成对**：均值差+解析 CI、Hedges' g/Cohen's d + bootstrap CI、eta²/omega² + CI、
  epsilon² + CI、r/rho + Fisher z/ bootstrap CI + r²、Cramér's V + CI、dz/rank-biserial、配对中位差 CI。
- **多重比较**：主检验族 Holm + BH 校正并由校验器用原始 p 重算比对；事后比较族内 Holm；`significant` 与
  `significant_adj_holm` 分开。
- **解读不越界**：逐项模板（组统计/估计/CI/统计量/p/效应量/显著/实际意义），显著但效应小要明说；
  不显著写"无统计证据"；相关/关联写"不等于因果"并提示混杂；缺假设违反/小样本/期望频数不足等限制。
- **诚实与异常**：不可检验 → `not_testable` + 原因 + 无统计量；空数据 → `status=failed` 且校验仍 PASS；
  SQLite 连接/查询失败、列/字典不一致、常数变量等都有降级路径并写限制。
- **复现**：输入 sha256、Python/平台、固定种子、bootstrap 1000 次固定派生种子、脚本 sha256、复跑命令；
  确定性测试通过。
- **契约**：`result.json` 顶层含每个 `output_contract` 字段并映射文件；未知字段按关键词映射；
  报告与 JSON 数字由校验器一致性检查。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/load_data.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/make_plan.py" --input "$I" --work "$W"
# 读 task.md 与 work/analysis_plan.json，按需校正/编辑后再继续
python3 "$SKILL/scripts/clean_data.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/analyze.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/make_figures.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SYN-STAT-01`，**仅为示例**）；
复现：`python3 scripts/selfcheck.py --work work`。

**适用条件**：有可读表格数据（CSV/TSV/JSON/JSONL 或 SQLite 表/SQL 结果）+ 明确或可推断的变量/分组；
数据字典给出单位/类型/缺失码时效果最好；支持显式分析计划（两组/多组/相关/列联/配对）或自动起草。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

`PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work` →
**`RESULT: PASS (41/41 checks)`**，其中 `validate_output.py` **`VALIDATE PASS (61 checks)`**。

- **清洗**：`data.csv` 61 行原始 → 1 条完全重复行删除（保留首行，行号 60）→ 60 行分析；缺失 y=2、x1=1
  （不插补）；IQR/MAD 命中 1 个异常值（group C, y=50, x1=40.2，行号 59）；ID 列重复被标记保留；
  flags=`exact_duplicates_removed, key_duplicates_kept, outliers_flagged_not_removed`；数据字典单位 y=score 合并进描述。
- **A1 两组（y by group A/B）**：正态性通过、Brown-Forsythe p=0.643 → **Student t**：t(36) = −10.134，
  p = 4.3e-12，Holm p = 1.3e-11；均值差 −2.9（CI 含点估计）；Hedges' g = −3.219（95% bootstrap CI −4.401 to −2.585）。
- **A2 多组（y by A/B/C）**：C 组异常值破坏正态性 → **Kruskal-Wallis**：H(2)=50.67，p=9.9e-12；
  epsilon²=0.889；3 个事后两两比较（Mann-Whitney，族内 Holm）。
- **A3 相关（x1 vs y）**：y 非正态 → **Spearman**：rho=0.953（95% CI 0.917–0.964），p=4.0e-30；
  同时报告 Pearson；r² 与"相关不等于因果"解读。
- **A4 列联（cat × resp）**：期望频数≥5 → **卡方**：χ²(1)=21.6，p=3.4e-6；Cramér's V=0.600（CI 0.389–0.800）；
  Fisher 路径在 2×2 期望<5 时自动启用。
- **多重比较**：4 个主检验 Holm/BH 校正 p 由校验器从原始 p 重算比对一致；`significant`/`significant_adj_holm` 分开。
- **图表**：4 张 SVG（A1/A2 柱状+CI 误差条、A3 散点+拟合线、A4 行百分比堆叠柱），均文本、含标题/图注/n。
- **负例门禁**：篡改 Holm p、删效应量、删契约字段、删 clean_data 一行、删报告"限制"、删图、改描述 n、
  给 not_testable 塞统计量 → 8 个负例全部被 `validate_output.py` 拒绝。
- **空数据**：仅表头的 CSV → `status=failed`、校验仍 PASS（诚实失败）；**SQLite 路径**：`SELECT * FROM measurements`
  → 60 行、自动计划 13 个检验、校验 PASS（`sqlite_validator_pass`）。
- **确定性**：同一输入重跑，`inferential_tests` 全字段一致（bootstrap 固定派生种子）。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例（UCI Concrete 1030 / Iris 150 / Wine 178 快照与 SQLite 库）上运行，**没有平台分数**；
  本报告不含任何 benchmark 分数。
- 未做本地"基础 Agent vs Skill Agent"对照——由平台在固定案例 × 3 次重复上产生；本包提供可复跑流程、
  合成自检与可重算的统计证据。
- 隐藏案例的 schema/问题文本未知：`load_data.py`/`make_plan.py` 覆盖常见列名、数据字典与提示；极端自定义
  schema 或问题需要 Agent 读 `task.md` 校正计划后重跑，不补造数据或单位。
- 统计引擎为纯标准库：正态性/方差齐性为近似检验，Mann-Whitney/Wilcoxon p 为带并列与连续性校正的正态近似，
  bootstrap 为 1000 次百分位法；与 scipy/R 的结果可能有小数位差异（方法名与随机种子已记录）。
- 只做单变量比较/相关/列联/配对，不做多变量调整、交互、生存分析或因果推断；缺失机制无法验证，
  重复/异常是统计判定而非已证实的数据错误；这些限制写入报告。
- 图只有 SVG 文本（无 PNG 预览），因为提交包禁止二进制资源。
