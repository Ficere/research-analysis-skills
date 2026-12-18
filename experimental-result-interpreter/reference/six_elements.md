# 六类要素覆盖口径与留痕

题面要求：任何一条解释结论都要能回指到它所依据的假设与变量、对照设置、设备与材料批次、时间与成本
约束、参数范围和风险判断；`coverage` 六键必填，逐项状态 + 证据 + fact 引用。

| key | 中文 | 要检查什么 | 输入里有 → | 输入里没有 → |
|---|---|---|---|---|
| `hypothesis_variables` | 假设与变量 | 研究/实验要检验什么；自变量（处理、时间、剂量、批次）、因变量（读数、曲线指标、准确率）、协变量 | `covered`：列出自变量/因变量/分组及其来源列 | `gap`：列出无法从输入确认的变量或假设 |
| `controls` | 对照组 | 空白/vehicle/未处理/标准品/基线/参考方法；对照与处理的同条件可比性 | `covered`：引用 `control`/`group` fact；写对照标签名 | `gap`：写"无对照/空白，因果与批次效应无法区分"；不要标 covered |
| `equipment_materials` | 设备与材料批次 | 仪器/型号/校准状态、试剂/材料批号、孔板/芯片/抗体/样本批次、操作人 | `covered`：文件名/日志/批号 + 对应 fact | `unknown`：写明"输入未提供仪器/批号，无法核对" |
| `time_cost` | 时间与成本 | 实验时间轴（采样时刻、周期）、截止期限、预算/工时、设备占用 | `covered`：时间列/记录与范围 | `not_applicable` 或 `unknown`：说明输入是否含时间轴/成本；缺就缺 |
| `parameter_range` | 参数范围 | 取值域（剂量/浓度/温度/时间/频率）、是否超量程/饱和/截顶、单位一致性、缺失 | `covered`：min/max/IQR 或 `saturation_suspect`/`missing` fact | `gap`：写缺哪些量程/单位信息 |
| `risk_anomaly` | 风险与异常 | 离群点/离群序列/批间差异/变点/趋势拐点/数据质量（缺失、重复、截顶）、风险处置 | `covered`：引用 `anomaly`/`quality`/`change_point` fact；写复核与处置 | `gap`：写"无法评估异常（无原始重复/无质控）" |

状态取值：`covered`（输入有且已核对）、`gap`（应该有但输入缺）、`unknown`（输入可能未提，无法判断）、
`not_applicable`（本任务不涉及）。**任何状态下 evidence 都必须写具体依据**；`covered` 要带 fact_refs，
`gap/unknown` 的 fact_refs 可以为空但必须点名缺什么、影响哪条结论。

留痕要求：
- 写解释时，如果某条结论依赖 `controls` 或 `equipment_materials`，而它们状态是 `gap/unknown`，必须在
  `limitations` 或对应原因的 `counter_evidence` 里写出来（如"无空白对照，无法排除批次效应"）。
- `risk_anomaly` 的 evidence 要与 `anomalies` 段一致（引用同一批 fact），不要 coverage 说 covered 而
  anomalies 段为空。
- 不把"没写"当"满足"：输入没有的仪器状态/批号/预算不能默认正常或充足。
