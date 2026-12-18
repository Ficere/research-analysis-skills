# SUBMISSION — experimental-result-interpreter（实验结果解释与异常分析）

作品：`experimental-result-interpreter`（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-analysis-skills/tree/main/experimental-result-interpreter

## 好任务

**真实问题**：一轮实验跑完，科研人员手上是一批读数、曲线、工作簿、图谱和日志，要回答的却是
"趋势是什么、哪个点/批次/通道异常、离正常多远、可能什么原因、凭什么、下一步复核/补做什么"。
现有 Agent 的典型失败：趋势写成读数复述，把正常波动当异常（或把趋势本身当异常），异常归到错误
的样本/批次，原因只给一个没有排除过程的猜测，复核写成"检查数据质量"，数字无法回指到文件/字段，
换个人复算对不上。平台隐藏案例覆盖：多条弯曲轨迹（197 条 raw traces + 样本工作簿/MATLAB）、
5-split/2-estimator 计算实验（iris）、多 sheet 工作簿 + 论文（cefixime 12 sheet）。

**为什么值得做**：解释结论要进入真实科研流程（课题会、返修、下一轮实验决策），必须满足四点：
每条结论能回到文件/表/列/行与阈值；异常定位到批次/通道/时间/序列；原因有支持+排除+可检验预测；
复核步骤第二个人能照着做。本 Skill 把"输入清点 → 确定性事实计算 → 五段解释 → 数字门禁 → 结构化
交付"固化为可复跑流程；不依赖任何领域预置答案，换输入只换 `/input`。

**边界**：不做全新实验方案设计、不做文献综述、不替代法规/伦理裁定；输入没有的仪器/批号/对照/预算
明确记为 gap/unknown，不默认满足。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、10 条不可违反规则、运行契约、
Step 0–7 可复制命令、五段判断规则、输入形态表、异常处理表、完成判据）。

**文件**（文本，无二进制）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、契约、判断口径 |
| `scripts/probe_env.py` | 运行环境/依赖/工具探测（只读） |
| `scripts/discover_input.py` | 清点 `/input`、`case_id`、`output_contract`、文件角色 |
| `scripts/extract_tables.py` | CSV/TSV/XLSX 全 sheet/MAT/JSON → 规范化表格，保留文件#sheet+行号 |
| `scripts/analyze.py` | 确定性事实：summary、去趋势残差离群、趋势/拐点/平台/饱和、分组/对照 Welch、校准/LOD、组内斜率、分组×索引 cell 异常、长表多序列（197 轨迹）逐序列斜率与离群率、JSON 指标 |
| `scripts/validate_interpretation.py` | 门禁：五段、fact 引用、句中数字必须落进 fact（或声明 unsourced 理由）、原因排除/因果措辞、复核可执行、六类覆盖、局限/来源 |
| `scripts/finalize.py` | 复核门禁 + 生成报告/结构化产物 + `output_contract` 映射 + `result.json`（最后写） |
| `scripts/commonlib.py` | 纯标准库 IO / XLSX 解析（zip+XML）/ MAT v5 数值矩阵解析 / 格式化 |
| `scripts/selfcheck.py` | 3 个合成案例端到端 + 4 个负例门禁测试 |
| `reference/*.md` | 方法细则（阈值/规则/措辞强度）、六类要素口径、输出契约与报错修法、PDF/DOCX/图片/日志读取规范 |
| `templates/*.json` | `interpretation.json` 骨架 |
| `examples/` | 合成输入（CSV/JSON，明确标注示例）+ 示例输出 |

**关键设计（对应评分点）**：

- **数字可核验**：`analyze.py` 为每个数生成 `F-xxxx` fact（值/n/单位/方法/文件#sheet!列/行）；门禁递归
  收集引用 fact 的值、n、衍生量，逐 token 校验解释句里的数字，未引用的数字直接失败；派生量或 SOP
  阈值走 `unsourced_numbers` 并写理由。报告附证据台账与 `evidence_map.json`。
- **异常定位到维度**：点级（去趋势残差 modified z / raw modified z / IQR）、序列级（斜率 modified z、
  高离群率）、分组均值、**分组×索引 cell**（同时间点某批 vs 其它批 + 合并组内 SD）、组内斜率、变点。
  `object` 写到 `file#sheet!column/batch=B3@time_h=24` 或行号；标准/时间列不当被检量。
- **原因按证据排序**：每条含 support / counter / testable_prediction / confounders / confidence；
  因果措辞必须附带对照/校准/变点证据，否则门禁拒绝；`cause_candidates.json` 把质量信号、平台、
  饱和、序列异常转成带证据的候选假设，Agent 决定采纳/拒绝。
- **复核与后续实验可执行**：复核必须写具体文件/字段/日志 + 预期 + 通过/失败判据 + 是否阻断；
  后续实验必须写改动 + 理由 + 预期 + 并行对照。
- **诚实与边界**：缺失/无法解析/缺对照/单位不明/饱和/伪重复都在 `limitations`、`uncertainties`、
  `coverage`（六类逐项 covered/gap/unknown/not_applicable）与 `status=partial` 体现；输入 JSON 里的
  指标标为"as reported"而非重算。
- **可复用**：纯 Python 标准库（含自写 XLSX 与 MAT v5 解析），不依赖作者私有机或未说明的手工步骤；
  `--input/--work/--output` 可换路径；没有案例硬编码。

## 好效果

**实际做过的验证（可复跑）**：`scripts/selfcheck.py`（合成案例，非隐藏案例）：

```
SELFCHECK a_bending: PASS facts=11 auto_anomalies=4
SELFCHECK b_iris: PASS facts=31 auto_anomalies=2
SELFCHECK c_cefixime: PASS facts=21 auto_anomalies=5
NEGATIVE unsupported_number / cause_without_evidence / unfounded_causal_claim / unexecutable_verification: REJECTED as expected
SELFCHECK RESULT: PASS (3 synthetic cases + 4 negative gate tests)
```

- **A 长表多轨迹**：40 条合成弯曲轨迹（3 条漂移 + 2 条尖峰）中，`series_collection` 报 3 条正斜率 vs
  37 条负斜率；序列斜率 modified z 命中 T007/T019/T033（漂移），高离群率命中 T011/T025（尖峰）；
  样本工作簿的 treated vs control 差值 0.2665（Welch t=9.485，p=2.89e-06，仅筛查）被 `control` fact 记录。
- **B 计算实验**：iris 3 组 × 4 测量列生成 summary/group/异常；5 split × 2 estimator 的 JSON 指标以
  `metric` fact 原样保留（0.8812 vs 0.9127，差值 0.0315），不伪称重算。
- **C 多 sheet 工作簿**：4 个 sheet 全部解析（校准/时间过程/QC/Note）；校准斜率 1202.1、R²=0.9999、
  LOD=0.115；时间过程斜率 −2.927；**B3@24h cell 异常**（14.37 vs 其它批 3.02，z=3.3）与 QC 空白/标准
  对照（−4.117 / +4.751）被自动定位；点级离群与批次均值偏移作为候选列出。
- **门禁负例**：无依据数字 37.42、原因无证据、无对照却写 "caused"、复核无判据，均被拒绝。

**相对基础 Agent 的提升点（设计层面，最终以平台对照为准）**：把"读完就写"变成"先算事实再写并过
门禁"，减少编造数字/漏对照/无判据复核；异常从"看起来异常"升级为按行/序列/批次/时间 cell 定位并
带阈值；原因从单点猜测升级为带反证与可检验预测的排序；输出结构与 `output_contract` 自动映射，
换学科/换数据形态无需改代码。**平台隐藏案例与评分未在本地复现，本文件不声称任何平台分数。**
