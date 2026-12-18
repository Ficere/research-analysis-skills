# 输出契约、字段与门禁报错修法

## 1. 输入 → 工作文件 → 输出

| 阶段 | 脚本 | 产物 |
|---|---|---|
| 清点 | `discover_input.py` | `$W/inventory.json`（case_id、output_contract、文件角色）、`$W/inventory.md` |
| 抽表 | `extract_tables.py` | `$W/tables.json`（索引）、`$W/tables/<id>.json`（行 + 原始行号）、`$W/metrics` 内嵌在 tables.json |
| 计算 | `analyze.py` | `$W/facts.json`、`$W/analysis.json`、`$W/anomalies.json`、`$W/trends.json`、`$W/cause_candidates.json` |
| 解释 | Agent | `$W/interpretation.json` |
| 门禁 | `validate_interpretation.py` | `$W/validation.json`（PASS/FAIL + errors/warnings） |
| 组装 | `finalize.py` | `/app/output/*`（见下表） |

## 2. `/app/output` 文件

| 文件 | 内容 |
|---|---|
| `interpretation_report.md` | 五段式报告 + 六类覆盖表 + 证据台账 + 局限/不确定 + 来源 + 复现命令 |
| `findings.json` | 五段结构化结果 + coverage + limitations + decision_summary（schema `experimental-result-interpretation/v1`） |
| `fact_ledger.json` | 全部计算 fact（含 source locator、method、note） |
| `evidence_map.json` | 被引用 fact → 来源/方法/值映射 + 全部 fact id |
| `anomalies.json` | Agent 报告的异常 + 自动检测的异常候选 |
| `trends.json` | Agent 报告的趋势 + 自动检测的趋势候选 |
| `coverage.json` | 六类要素覆盖（status/evidence/fact_refs） |
| `change_log.json` | 流程步骤、是否有人工确认项、未解决问题 |
| `audit_report.md` | 门禁结果、检查项、方法说明、警告 |
| `run_meta.json` | 生成时间、Skill 名、文件清单、验证状态、python 版本 |
| `result.json` | `case_id` + `output_contract` 每个字段映射 + 上述文件索引 + 状态/局限/来源/run |

`result.json` 的 `contract_mapping` 解释每个 `output_contract` 字段映射到哪个文件：
`deliverable/report/interpret → interpretation_report.md`；`result/finding/analysis → findings.json`；
`evidence/source/ledger → evidence_map.json`；`change/log → change_log.json`；未知字段 → `findings.json`。
`case_id` 字段始终等于输入 `case_id`（原样保留）。

## 3. fact 类型速查

`table`（形状/主索引）、`summary`（n/mean/SD/median/IQR/CV/min/max/missing）、`quality`（缺失/重复/
截顶信号）、`trend`（Theil-Sen/Spearman/OLS/首末/change%/plateau/saturation）、`change_point`（切分点与
Cohen d）、`group`（按 batch/channel/sample… 的组均值、组间差、组内 SD）、`group_trend`（各组斜率）、
`control`（对照 vs 处理 Welch 差值/t/p）、`calibration`（斜率/截距/R²/残差 SD/LOD）、`anomaly`（点级/
序列级/高离群率）、`series_collection`（长表多序列汇总）、`metric`（输入 JSON 原样指标）、`error`（解析失败）。

## 4. 常见门禁报错与修法

| 报错 | 原因 | 修法 |
|---|---|---|
| `number X is not grounded in referenced facts` | 句中数字不在引用 fact 的值里 | 改引用包含该数字的 fact；或把派生量改成 fact 值；或加 `unsourced_numbers: [{"value": X, "reason": "SOP 阈值"}]` |
| `number X matches a fact value but not the referenced facts`（warning） | 数字对得上别的 fact 但没引用 | 把该 fact id 加进 `fact_refs` |
| `unknown fact_ref F-…` | 引用了不存在的 fact | 查 `facts.json` 的真实 id（`truncate` 后不要手写） |
| `supporting_evidence must cite fact ids` | 原因没证据 | 加 `supporting_evidence` |
| `counter_evidence ... required` | 没写反证/排除 | 写至少一条反证或"本输入无法排除…" |
| `causal wording requires controlled-contrast ...` | 无对照却用了 caused/due to/leads to | 改措辞为 consistent with/associated；或补 `control`/`calibration`/`change_point` fact 并写 `confounders` |
| `verification ... file_or_field is required` | 复核步骤不具体 | 写文件名#sheet!列 或仪器原始导出/批记录 |
| `decision_rule ... required` | 没有通过/失败判据 | 写"若复现→…；否则→改提取并重跑 analyze.py" |
| `next_experiments ... control is required` | 后续实验没写并行对照 | 补 vehicle/blank/standard/换批对照 |
| `coverage.X is empty` | 六类缺项 | 按 `reference/six_elements.md` 填状态+证据 |
| `section 'causes' missing or empty` | 五段不全 | 至少 1 条趋势、异常、原因、复核、后续实验 |

## 5. 状态口径

- `ok`：输入已解析、五段与覆盖齐全、门禁 PASS。
- `partial`：有文件不可解析/关键输入缺失/结论只覆盖部分指标；仍产出可交付五段，`limitations` 点名。
- `failed`：无法形成任何可核验结论（例如无数据文件）；`limitations` 写原因，不编造结果。
