---
name: results-discussion-evidence-writer
description: 把给定数据表、图、统计输出与参考文献写成可投稿的 Results 与 Discussion 章节，并让每个数字与论断可回溯：先建 fact 台账（单元格/汇总/组均值/检验/图读数/JSON 指标），逐句核对数字来源；Results 只写观察，Discussion 做解释/文献对照/因果边界/局限；显著性需有检验事实、因果措辞需有设计证据、引用只能来自给定文献；门禁拒绝编造数字、无依据显著/因果、未知引用与缺失局限，并输出 evidence_map/claims/references_used。适用于「根据这些数据和图写 Results 和 Discussion / 写结果与讨论 / 读图写结果段 / 讨论怎么对照文献 / 因果和局限怎么写 / 图表读数转写」等任务，English: write Results and Discussion from data/figures/stats, evidence-grounded scientific writing, number traceability, causal boundary, limitations.
---

# 结果与讨论写作：先建事实台账，再写观察与解释，最后逐句核对

把"数据已经在手、图已经画好"变成**可投稿、可复核**的 Results + Discussion：每个数值能回到某个
fact（源单元格/汇总/检验/图读数/JSON 指标），Results 只陈述观察到的现象，Discussion 做解释、
文献对照、因果边界与局限，每个引用都能在给定文献里找到。核心纪律：**先读数据/图建 facts，再写
draft.md，`check_draft.py` 不通过就不许产出 `result.json`**。

## 何时使用

- 「根据 `data.xlsx`/`stats.json`/`figure1` 写 Results 和 Discussion」「把图表读数写成结果段」
  「讨论里和这些文献对照」「因果边界和局限怎么写」「把发现写成论文段落」。
- English: write the Results and Discussion sections from provided tables, figures, statistics and
  references; convert figure readings into prose; compare findings with given references; write
  limitations and causal boundaries.
- **不适用**：没有数据/图/统计的纯观点写作或新闻稿；需要新做实验/新做统计检验（只引用给定统计
  输出，可复算描述统计但把检验标为 as reported）；需要从外部检索新文献（只用输入里的文献，缺文献
  在 limitations 说明）；不负责生成图表（那属于绘图 Skill）。

## 不可违反的规则

1. **每个数字有出处**：`check_draft.py` 逐 token 检查草稿里的数字，必须按书写精度四舍五入匹配
   `facts.json` 某个 fact 的值或 n（占比/百分比按 fraction×100 匹配）。图表编号、引用编号/年份、
   章节号、常见阈值（p<0.05、95% CI）例外；其它（如仪器参数、方法学常数）写进
   `writing_notes.json` 的 `unsourced_numbers` 并给出理由。**不编造、不口算**：需要差值/百分比先用
   facts 里已算好的 fact，或写清"calculated from"并在 notes 声明。
2. **Results 只写观察**：读数、趋势、组间差异、拐点、离群、阴性结果、n、误差线含义；不写
   "because / due to / caused by / mechanism / explains / attributable to / drives"（门禁直接拒绝），
   尽量不写 "suggest/indicate/likely/consistent with"（警告，解释放 Discussion）。
3. **Discussion 承担解释与对照**：与给定文献一致/不一致及可能原因；每个对外部文献的论断
   （author-year 或 [n]）必须解析到 `references.json` 中的一条；至少两条具体局限（设计/样本/
   测量/统计/重复数/批次/外推性）；每个原因段区分"本数据支持什么"与"推测什么"。
4. **因果措辞匹配证据强度**：只有 `writing_notes.json` 的 `design` 提供因果设计证据
   （randomized/controlled/placebo/vehicle/sham/perturb/knockout/knockdown/ablation/intervention/
   dose-response/blinded/crossover/inhibitor/rescue）时才可用 "caused/due to/leads to/drives/results
   from"；否则用 "was associated with / may reflect / is consistent with / cannot be attributed to"。
   不要用 "proves / demonstrates conclusively / confirms causality"（门禁拒绝）。
5. **显著性有检验事实**：写 "significant / significantly / no significant difference" 的句子必须链接
   一个检验 fact（`test`/`stat` 类型）或句内给出 p 值/CI；阴性结论（"no difference / unchanged"）
   同理；不能把"没做检验"写成"无差异"。显著性不要跨组乱用（多重比较未校正时说明）。
6. **读图不靠猜**：图必须先用平台工具（`read_image`、`pdf-render-tool`、`ocr-tool`、`pdftotext`）
   看，把图题/轴/单位/关键读数/误差线/n/显著性标记填进 `figure_readings.json` 并 `validate`；
   读数成为 `figure_reading` facts 后正文才能写这些数。看不清/无标注的写 `confidence=low` 或
   `skipped_figures` 给理由，不要编图上的数。
7. **误差线与 n 说清**：用 `±` 就必须在正文或图注说明是 SD/SEM/95% CI，并给出 n；均值±误差不要
   与范围/中位数混淆；图注里没有的信息不要在正文假设。
8. **单位与精度**：用源表/图/统计输出的单位；不在正文擅自换算（如 µM→mg/L）；有效数字与源数据
   精度一致（不把 41.2 写成 41.23456）；百分比/百分点区分清楚。
9. **不新增事实、不编引用**：不引入输入之外的数值、样本、仪器、批号、统计量或文献；文献列表为空
   时不要凭空引用，"references 缺失"写进 limitations（门禁会警告而非编造）。
10. **诚实与可继续编辑**：结果只覆盖部分指标/图未读到/统计输出缺失/材料矛盾时写 `status=partial`
    与 `limitations`、`uncertainties`；draft 保留可编辑 Markdown；可用 `[[F-0001]]` 行内 fact tag
    强化证据映射（最终输出自动剥离 tag）。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 挂载 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（`case_id`、`task_instruction`、`output_contract`）、`/input/task.md`、数据表/工作簿/统计输出/图/文献/已有稿 |
| 工作目录 | `/app/work`；输出 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；脚本秒级；先建 facts 再写，避免反复改稿 |
| 依赖 | Python 3 标准库（CSV/XLSX/JSON/MD/BIB 纯标准库解析）；PDF/图片用平台工具读 |
| 资源 | ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**提交包只放文本** |
| 输出 | `results_and_discussion.md`、`results.md`、`discussion.md`、`fact_ledger.json`、`evidence_map.json`、`claims.json`、`figure_readings.json`、`references_used.json`、`change_log.json`、`audit_report.md`、`result.json` |

`result.json` 必含 `case_id` + `output_contract` 每个字段（相对路径或原样保留）、`status`（ok/partial/failed）、
`deliverables`、`contract_mapping`、`validation`、`counts`、`limitations`、`uncertainties`、`run`。

## 工作流（按顺序执行）

设 `SKILL=/skills/weekly-skill`，`W=/app/work`，`IN=/input`，`OUT=/app/output`。

```bash
# Step 0 环境与工具（PDF/OCR）
python3 $SKILL/scripts/probe_env.py
# Step 1 清点 case.json / output_contract / 文件角色
python3 $SKILL/scripts/discover_input.py --input $IN --work $W
# 读 $W/inventory.md：数据/图/文献/统计输出/已有稿；确定 output_contract 字段
# Step 2 抽取表、图清单、文献列表
python3 $SKILL/scripts/read_sources.py --input $IN --work $W
# 读 $W/sources.md：表 id/列/行；图清单；references 数量与格式
# Step 3 生成图读数模板
python3 $SKILL/scripts/figure_readings.py init --work $W
# Step 4 用平台工具逐图读图（read_image / pdf-render-tool+ocr-tool / pdftotext），
#        填 $W/figure_readings.json 的 description/axes/unit/n/error_bar/value_readings/stats/confidence
python3 $SKILL/scripts/figure_readings.py validate --work $W
# Step 5 生成事实台账（含图读数、统计 JSON、描述统计、组间差/百分比/Welch 筛查 p）
python3 $SKILL/scripts/extract_facts.py --work $W
# 读 $W/facts.json（或写个小脚本列出 type/metric/value/fact_id），选要引用的 fact
# Step 6 写 $W/writing_notes.json（design 设计证据、unsourced_numbers、error_bar_definition、limitations）
# Step 7 写 $W/draft.md：## Results ... ## Discussion ...（数值用 fact 值，可用 [[F-xxxx]] tag）
# Step 8 门禁
python3 $SKILL/scripts/check_draft.py --work $W
# FAIL → 逐条修（见下表），直到 PASS
# Step 9 收尾 + 契约映射
python3 $SKILL/scripts/finalize.py --work $W --out $OUT
```

## draft.md 写法

```markdown
## Results

<按图序或问题组织：先说观察对象与分组/n，再按主要指标给趋势与组间差异；
均值 ± SD/SEM/CI 写清；图/表编号引用；绝不写原因/机制；阴性结果照写；
不常见的数先查 facts 再写。>

## Discussion

<1 段：主要发现一句 + 与给定文献一致/不一致（每处 author-year 或 [n]）；
2 段：可能原因与证据/反证、因果边界（无设计时明确不能下因果结论）；
3 段：局限（≥2 条具体）+ 下一步。>
```

- 数字格式：直接抄 `facts.json` 的值并按书写精度四舍五入（如 41.78→41.8 或 41.78 都行；门禁按小数位
  比较）。n 写在括号里（`n = 6`）；p 值写 `p = 0.004` 或 `p < 0.05`（0.05 属标准阈值允许）。
- 引用：`Smith et al. (2020)` / `(Smith et al., 2020)` / `[1]`，只能用 `references.json` 里的文献；
  无文献时不要造引用。
- 行内 fact tag：`[[F-0042]]` 放在句末（可多个），让 `claims.json`/`evidence_map.json` 精确映射；
  最终交付文件里会被剥离（`draft_clean.md`）。没有 tag 时门禁按数值自动匹配 fact。
- 图读数写成文字时标图号：`(Figure 1A)`；图注含义（SD/SEM/n/显著性）在正文首段或图注里说明。
- `±` 出现前先在正文/`writing_notes.error_bar_definition` 定义误差线含义。

## 判断规则（按证据写）

- **Results 与 Discussion 分工**：Results = what we observed（值、方向、幅度、n、误差、统计量、
  图/表编号、阴性/缺失）；Discussion = what it means（与文献一致/不一致、可能机制/替代解释、
  因果边界、局限、下一步）。Results 不写 "because/caused by/mechanism"；Discussion 不重复堆数字，
  每条解释落回具体发现。
- **一致 vs 不一致**：与文献一致写"consistent with / in line with"；不一致写"in contrast to /
  differed from … which may reflect strain/condition/method differences"；不要只说"与文献一致"
  而不说哪一点一致、哪一点不一致。
- **因果阶梯**：观察（X was higher in A than B）→ 关联（X was associated with A）→ 机制/因果
  （A causes X；需 controlled/perturbation/dose-response/randomized）。只在 `writing_notes.design`
  有对应设计证据时用第三级措辞；否则写"cannot be attributed to / may reflect"。
- **显著性/不确定性**：写"significant"必须链接检验 fact（`test`/`stat`）或句内 p/CI；描述性差异没有
  检验就不写"显著"，可写"numerically higher/lower"；阴性结果写"no significant difference (p=…)；
  the study may be underpowered"；多重比较未校正时说明。
- **局限要具体**（≥2 条）：样本量/功效、单批次/无独立重复、单剂量或单时间点、测量/仪器/算子偏差、
  统计模型与多重比较、外推性（只测本条件/本菌株/本细胞系）、测量误差/截顶、混杂（批次/操作顺序）。
  不写"样本不够/未来需进一步研究"这种空话。
- **图读数转写**：先说图显示什么（类型、轴、单位、组、n、误差线）、再给关键读数/趋势；但图读数
  只能引用 `figure_readings` facts 的值（读图工具读出的），不要从图估算源表没有的数。
- **数值精度**：与 fact 的小数位一致；百分比/百分点区分；单位与源表一致；不擅自换算。

## 异常处理

| 情况 | 做法 |
|---|---|
| 数字未 grounded | 查 `facts.json` 真实 fact（单元格/组均值/percent change/p/图读数）；改成 fact 值或在 `writing_notes.unsourced_numbers` 声明并给理由；绝不放宽门禁 |
| 图未读/读不清 | `figure_readings.json` 写 `confidence=low` 并在 `value_readings` 只写看清的数；或 `skipped_figures` 写理由；正文对看不清的内容不下断言 |
| 没有文献列表 | 不编引用；在 Discussion 只写"内部证据"与局限；`limitations` 注明 references 缺失；门禁只警告 |
| 检验事实缺 p/CI | 不写"significant"；写数值差异 + 明确"no formal test reported" |
| 统计输出与源表不一致 | 两者都以 as reported 引用；在 `uncertainties` 写差异；不要挑一个掩盖另一个 |
| 材料互相矛盾（图 vs 表） | 以源表/统计输出为准并说明；`uncertainties` 记录 |
| 只能写部分（缺图/缺组） | `status=partial` 由 finalize 自动给出（若 `--skip-gate`）；正常情况改写草稿使门禁 PASS 并在 limitations 说明 |
| 已有旧稿要改 | 在 `writing_notes.revisions` 记修改动作/原因；draft 重写后重跑 facts 与门禁；不删掉不利结果 |
| 章节过长/过短 | Results ≥30 words、Discussion ≥40 words（门禁下限）；按模板扩写为 2–3 段而非灌水 |

## 输出与完成判据

- `check_draft.py` → `DRAFT CHECK PASS`；`finalize.py` → `FINALIZE PASS`（退出码 0）。
- `/app/output`：`results_and_discussion.md`（清理 fact tag 后的正文）、`results.md`、`discussion.md`、
  `fact_ledger.json`（全部事实含来源）、`evidence_map.json`（fact↔claim、引用、未声明数字、图读数）、
  `claims.json`（逐句：section/fact_ids/citations/flags）、`figure_readings.json`、`references_used.json`、
  `change_log.json`、`audit_report.md`、`result.json`（case_id + output_contract 全部字段）。
- 每个数字可在 `fact_ledger.json` 找到；每个引用在 `references_used.json`；每处显著性/因果措辞有对应
  证据或恰当 hedge；至少两条局限；`±` 有定义；图读数与 `figure_readings` 一致。

## 参考与模板

- `reference/writing_rules.md`：Results/Discussion 结构、句式、数字/单位/统计报告、因果阶梯、
  局限分类、常见失败模式与改写。
- `reference/fact_grounding.md`：facts 类型与来源格式、数值匹配规则、`unsourced_numbers` 用法、
  门禁报错修法、`claims/evidence_map` 字段。
- `reference/output_contract.md`：输出文件、`result.json`、契约映射、编辑/修订记录。
- `templates/draft.template.md`、`templates/figure_readings.template.json`、`templates/writing_notes.template.json`。
- `examples/synthetic_case/`（合成输入与示例草稿，非隐藏案例）与 `examples/example_output/`（自检产物片段）。
