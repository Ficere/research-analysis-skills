# SUBMISSION — results-discussion-evidence-writer（结果与讨论章节的证据化写作）

作品：`results-discussion-evidence-writer`（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-analysis-skills/tree/main/results-discussion-evidence-writer

## 好任务

**真实问题**：数据已经在手、图已经画好，但把图表变成可投稿的 Results 与 Discussion 最容易出的错
不是"写得不好看"，而是：读图靠猜、正文数值和表/图对不上、Results 写成了原因解释、Discussion 只堆
引用不说一致/不一致、把相关写成因果、把"未达显著"写成"无效应"、局限写成"样本量小，未来需进一步
研究"。现有 Agent 的典型失败还包括编造 p 值/引用、单位/误差线含义丢失、把图上的读数当源表数据。
平台隐藏案例（Writing 10）要求从给定数据/图/统计/文献写出 Results 和 Discussion 并保持可核验。

**为什么值得做**：章节要能过审稿与复算，必须满足四点：每个数字能回指数据单元格/图读数/统计输出；
Results 只写观察、Discussion 承担解释/对照/局限；每条论断对应具体文献或本研究证据；因果措辞与
统计断言匹配证据强度。本 Skill 用"**事实台账 → 逐句门禁 → 证据映射**"把写作变成可审计流程：
不编造、不越界、可用 `[[F-xxxx]]` 精确标出每句依据的来源 fact。

**边界**：不新做统计检验（引用给定统计输出，描述统计/组间差可由脚本给出并注明口径）；不生成图表；
不检索输入之外的文献；不替代作者对领域解释的最终判断（保留 uncertainties/人工确认项）。

## 好作品

**入口**：`SKILL.md`（frontmatter；触发条件、10 条不可违反规则、运行契约、Step 0–9 命令、draft 写法、
判断规则、异常处理表、完成判据）。

| 目录 | 内容 |
|---|---|
| `scripts/discover_input.py` | 清点 `/input`、case_id、output_contract、文件角色 |
| `scripts/read_sources.py` | CSV/TSV/XLSX 全 sheet/JSON → 规范化表（保留原始行号）；图清单（SVG 文本清点）；文献解析（JSON 列表/字典、.bib、编号或 author-year 文本） |
| `scripts/figure_readings.py` | `init` 生成逐图读数模板；`validate` 要求每张图有实质读数或显式 skip 理由（结构、数值、置信度） |
| `scripts/extract_facts.py` | fact 台账：单元格、列汇总（mean/SD/n/min/max）、分组均值/SD/n、组间差/百分比、Welch 筛查 p、趋势（斜率/首末/变化%）、JSON 指标（as reported）、图读数 |
| `scripts/check_draft.py` | 门禁：Results/Discussion 存在与长度；逐 token 数字必须按精度匹配 fact（或图/表编号、引用年份、标准阈值、声明 unsourced）；Results 禁因果/机制措辞、解释动词警告、引用警告；"significant/no difference" 需链接检验 fact 或 p/CI；Discussion 引用必须解析到给定文献、≥2 条局限、因果措辞需设计证据、强断言拒绝；± 需定义；输出 claims/evidence_map |
| `scripts/finalize.py` | 复核门禁 + 清理 tag 正文/分节 + fact_ledger/evidence_map/claims/figure_readings/references_used/change_log/audit_report/result.json + output_contract 映射 |
| `scripts/commonlib.py` | 纯标准库 IO / XLSX(zip+XML) 解析 / 数值与格式化 |
| `scripts/selfcheck.py` | 3 个合成案例 + 6 个负例 |
| `reference/*.md` | 写作规则（两节分工、句式、统计报告、因果阶梯、局限分类、失败模式→改写）、事实台账与报错修法、输出契约 |
| `templates/` | draft / figure_readings / writing_notes 模板 |
| `examples/` | 合成输入（CSV/JSON/MD，明确标注示例）+ 自检产物片段 |

**关键设计（对应评分点）**：

- **数字可核验**：`check_draft.py` 对每句做数字 token 抽取（先剔除引用/图号/章节号），按书写精度
  四舍五入匹配 fact 值或 n；百分比允许 fraction×100；`unsourced_numbers` 必须带理由；未命中直接失败
  并给出上下文。`claims.json` 记录每句 fact_ids/numbers/citations/flags；`evidence_map.json` 建双向映射。
- **读得准**：图必须先经 `figure_readings.py validate`（description/source_tool/axes/values/confidence），
  读数通过 `extract_facts` 成为 `figure_reading` facts，正文才能引用；SVG 自动提取文本标签供核对；
  看不清可 `confidence=low` 或 `skipped_figures` 说明，不猜数。
- **分得清**：Results 的因果/机制措辞直接拒绝，解释动词警告；Discussion 强制引用给定文献、至少两条
  具体局限；`writing_notes.design` 是因果措辞的开关；强断言（proves/confirms causality）始终拒绝。
- **说得住**：显著/阴性断言需要 linked test/stat fact 或句内 p/CI；`±` 需 SD/SEM/CI 定义；Welch 是
  脚本筛查值，正文注明 screening / as reported；stats.json 的 ANOVA p 原样引用为 as reported。
- **核得了**：`[[F-xxxx]]` 行内 tag（输出剥离）+ 数值匹配双通道建立证据映射；`references_used.json`
  汇总给定文献与解析结果；无文献列表时不编引用并写进 limitations。
- **可复用**：纯标准库；`--work/--out` 可换；无案例硬编码；草稿是普通 Markdown，可继续编辑。

## 好效果

**实际做过的验证（可复跑）**：`scripts/selfcheck.py`（合成案例，非隐藏案例）：

```
SELFCHECK case_a: PASS claims=15 facts_used=15 citations=[Jones et al. (2021), Patel et al. (2019), Smith et al. (2020)]
SELFCHECK case_b: PASS claims=13 results_words=70
SELFCHECK case_c: PASS claims=9 warnings=0
NEGATIVE invented_number / causal_results / causal_discussion_no_design / significance_no_test / unknown_citation / missing_limitations: REJECTED as expected
SELFCHECK RESULT: PASS (3 synthetic writing cases + 6 negative gate tests)
```

- **A（CSV + SVG + JSON 文献）**：99 facts（39 单元格、组均值/SD/n、百分比变化、Welch p、图读数、stats
  指标）；Results 89 词给出 Control 41.78±0.93% → High dose 56.68±2.47%、+35.65%、p=0.0039（筛查）；Discussion
  190 词对照 3 篇文献、说明因果边界（design 无随机化 → 只用 may reflect/consistent）、5 句局限；
  3 条引用全部解析到 references.json；15 条 claim 映射到 15 个 fact，0 warning。
- **B（3-sheet XLSX + md 文献 + PNG 图）**：74 facts；Results 70 词给首末值/斜率/半衰期（as reported）；
  Discussion 181 词，`[n]` 风格引用改为 author-year 后全部解析；契约字段 `results_section`→`results.md`、
  `discussion_section`→`discussion.md`、`references`→`references_used.json` 自动映射。
- **C（无文献、无图）**：22 facts；门禁只给"无文献列表"警告（不强迫编引用），正文含 2 条具体局限，
  `result.limitations` 注明 references 缺失。
- **负例**：编造数值 77.19、Results 写 because/caused、Discussion 无设计证据用 caused、无检验 fact 写
  "significant"、引用 Nobody et al. (1999)、删掉局限段，全部被拒绝并指出具体句子与原因。

**相对基础 Agent 的提升点（设计层面，最终以平台对照为准）**：把"写完读一遍"升级为"先建台账 + 逐句
数字/角色/引用/因果/统计门禁 + 证据映射"，从源头拦住编造数字、越界因果、无依据显著、未知引用和空泛
局限；读图有模板与校验、统计输出标注 as reported；换学科/换数据只需换输入与 facts，不改流程。
**平台隐藏案例与评分未在本地复现，本文件不声称任何平台分数。**
