---
name: experimental-result-interpreter
description: Interpret experimental results and investigate anomalies from raw readings, traces, workbooks, spectra/curves and run logs: compute trend direction/magnitude/change points/plateaus, localize anomalies to row/sample/batch/channel/well/trace with explicit thresholds, rank candidate causes by evidence (supporting + counter-evidence + testable prediction), and produce executable verification steps and next-experiment recommendations — every statement tied to a computed fact with a file/sheet/row/column locator. Use for "解释这批实验结果/这批数据说明什么/哪个点异常/异常原因/怎么复核/下一步做什么实验/实验结果解释与异常分析" and English requests like interpret experimental results, anomaly investigation, trend and outlier analysis, root-cause candidates from lab data. Outputs a five-part report plus findings.json, evidence_map.json and result.json; supports CSV/TSV/XLSX/MAT/JSON, wide and long (many-trace) layouts, calibration, controls and multi-batch time courses.
---

# 实验结果的解释与异常分析：先算事实，再写五段结论，最后过门禁

把一批读数/曲线/图谱/工作簿/日志变成**可复核的解释**：结果趋势 → 异常点 → 可能原因（按证据排序）
→ 复核步骤 → 后续实验建议。核心纪律是**先算后写**：`analyze.py` 用确定性统计把每个数字连同
来源位置写进 `facts.json`；你（Agent）只做判断和写作，`interpretation.json` 里每个数字必须回指
某个 fact id，`validate_interpretation.py` 不通过就不许产出 `result.json`。

## 何时使用

- 「这 197 条弯曲曲线说明了什么」「哪个样本/批次/通道异常、离正常多远」「异常可能是什么原因」
  「第二个人怎么复核」「下一轮实验怎么改」「这张图/这个工作簿的趋势和拐点在哪」。
- 输入：`/input/case.json`（含 `output_contract`）+ `/input/task.md` + 设备导出的读数/曲线/表格/
  工作簿/JSON 指标/图谱/日志/论文（PDF 等）。
- **不适用**：从零设计一个全新实验方案（本 Skill 只解释已有结果并给下一步建议）；纯文献综述；
  替代仪器/统计专家下的法规裁定；没有数据的空泛讨论。

## 不可违反的规则

1. **只认输入与算出来的数**：不编造读数、重复数、批号、仪器状态、质控结果或原因结论；
   输入没有的写进 `limitations`/`uncertainties`（例如缺对照、缺仪器/批次标识、缺单位）。
2. **每个数字回指 fact**：`interpretation.json` 五段里的数值必须能在 `fact_refs` 引用的 fact 中找到
   （或数值来自 `threshold`/`basis.range`，或写进 `unsourced_numbers` 并给出理由——如 SOP 规定阈值）。
   派生量（差值、百分比）优先直接引用已经算好的 fact，不要口算。
3. **先异后因、区分相关与因果**：异常点是候选（robust 规则命中），原因是有证据支持/反对的假设；
   没有对照/扰动/校准证据时只能写关联（"consistent with / associated with"），不要写 "caused"。
   门禁会拒绝没有对照/校准/变点证据的因果措辞。
4. **每条原因都要有排除过程**：`supporting_evidence` 至少 1 个 fact；`counter_evidence` 至少 1 条
   （反证、可能混杂或"本输入无法排除"）；`testable_prediction` 必须能被下一轮实验判别；按证据强度
   `rank`（1 最强）排序；`confounders` 写清批次、通道、顺序、仪器、样本处理等混杂。
5. **复核步骤必须可执行**：写清对象、具体文件/字段/日志（`file_or_field`，如
   `cefixime_workbook.xlsx#TimeCourse!cefixime_conc_ug_mL` 或 "仪器原始导出/批记录"）、预期看到什么、
   通过/失败判据和下一步动作；不能写"检查数据质量"这种空话。
6. **六类要素留痕**：假设与变量、对照组、设备与材料批次、时间与成本、参数范围、风险与异常——
   在 `coverage` 里逐项写 `covered / gap / unknown / not_applicable` + 证据；缺的写缺，不许默认满足。
7. **重算优先、如实标注**：JSON 里给好的指标（如 5-split/2-estimator 的 accuracy）是"输入的原始
   口径"，analyze.py 把它记为 `metric` 并注明未重算；要比较就引用该 fact，不要改写数值。
   `time`/`conc` 列只做自变量，不当结果；行序趋势只在明确无索引时使用并标注 caveat。
8. **长表（多条轨迹/多样本 × 时间）按序列处理**：不要把所有行混成一条趋势；看
   `series_collection`/`anomalous <id>`/`high outlier rate` 等 fact，逐序列定位，再按批次/分组归因。
9. **诚实的部分结果**：输入缺失/解析失败/无法判断时，`status=partial` 或 `failed`，在 `limitations`
   写清哪些文件没解析、哪些结论不能下；先保存可交付的五段再迭代。
10. **不预置答案**：3 个固定案例各自从真实 `/input` 运行；不提交预生成结果；不提交二进制资源。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 挂载 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（`case_id`、`task_instruction`、`output_contract`…）、`/input/task.md`、`/input` 下材料 |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；**先跑完脚本再写解释**，最后统一收尾 |
| 依赖 | Python 3 标准库（无 numpy/pandas 依赖）；读取 XLSX/MAT 用内置纯标准库解析器；PDF/DOCX/图片用平台工具读 |
| 资源 | ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**只交文本** |
| 输出 | `interpretation_report.md`、`findings.json`、`fact_ledger.json`、`evidence_map.json`、`anomalies.json`、`trends.json`、`coverage.json`、`change_log.json`、`audit_report.md`、`run_meta.json`、`result.json` |

`result.json` 必含 `case_id` + `output_contract` 每个字段（值为相对路径或原样保留），另含 `status`、
`summary`、`findings`、`evidence`、`fact_ledger`、`validation`、`limitations`、`uncertainties`、`sources`、`run`。

## 工作流（按顺序执行，不要跳步）

设 `SKILL=/skills/weekly-skill`（本地自检时为 `outputs/scripts`），`W=/app/work`，`IN=/input`。

```bash
# Step 0 环境探测（可选但推荐：确认 python 版本与可用的 PDF/OCR 工具）
python3 $SKILL/scripts/probe_env.py
# Step 1 清点输入与输出契约（case_id、output_contract 字段、文件角色）
python3 $SKILL/scripts/discover_input.py --input $IN --work $W
# 读 $W/inventory.md 与 $W/inventory.json
# Step 2 抽取所有表格/工作簿/JSON 指标（保留 file#sheet!column+row 定位）
python3 $SKILL/scripts/extract_tables.py --input $IN --work $W
# 读 $W/tables.json 的索引（每个表的行数、数值列、主索引）
# Step 3 确定性事实计算（趋势/异常/分组/对照/校准/变点/长序列/JSON 指标）
python3 $SKILL/scripts/analyze.py --work $W
# 读 $W/facts.json、$W/analysis.json、$W/anomalies.json、$W/trends.json、$W/cause_candidates.json
# Step 4 用平台工具读不能自动解析的材料（PDF/DOCX/图片/日志），补进 limitations/sources
# Step 5 写 $W/interpretation.json（按 templates/interpretation.template.json；只引用真实 fact id）
# Step 6 门禁
python3 $SKILL/scripts/validate_interpretation.py --work $W
# 若 FAIL：按报错改 interpretation.json 后重跑，直到 PASS
# Step 7 组装并映射 output_contract
python3 $SKILL/scripts/finalize.py --work $W --output /app/output
# 只在 PASS 时写 result.json；最后核对输出文件清单
```

> 时间不够时：Step 1–3 很快（秒级）；先保证 `interpretation.json` 五段各至少 1 条、事实引用准确，
> 再补充更多趋势/异常条目。`finalize.py` 失败时看 `$W/validation.json`。

## interpretation.json 契约

```json
{
  "case_id": "与 inventory 一致",
  "status": "ok | partial | failed",
  "summary": "一段话总结（只写有 fact 支撑的判断）",
  "trends": [{
    "id": "TR-01", "statement": "……（数值与方向）", "metric": "fact.metric",
    "direction": "increasing|decreasing|flat|no monotonic trend|mixed|plateau",
    "magnitude": "斜率/差值", "confidence": "high|moderate|low",
    "basis": {"range": "时间/浓度范围与 n", "groups": "纳入的分组/过滤", "method": "拟合或比较方法"},
    "fact_refs": ["F-0005"], "unsourced_numbers": [{"value": 3.5, "reason": "SOP 阈值"}]
  }],
  "anomalies": [{
    "id": "AN-01", "dimension": "row|point|series|group|batch|channel|sample|well|plate|timepoint|trace",
    "object": "哪个样本/批次/通道/行/序列（可定位）", "statement": "……",
    "rule": "用的稳健规则", "threshold": "阈值", "confidence": "high|moderate|low",
    "fact_refs": ["F-0006"]
  }],
  "causes": [{
    "id": "CA-01", "rank": 1, "statement": "候选原因（无对照写关联）",
    "supporting_evidence": ["F-0006", "F-0011"], "counter_evidence": ["……不是X的依据 / 本输入无法排除……"],
    "testable_prediction": "什么实验能判别", "confounders": ["batch", "run order", "instrument drift"],
    "confidence": "low|moderate|high", "is_causal_claim": false
  }],
  "verification": [{
    "id": "VF-01", "action": "回查/加做对照/平行重复……", "object": "对象",
    "file_or_field": "cefixime_workbook.xlsx#TimeCourse!cefixime_conc_ug_mL 或 仪器原始导出/批记录",
    "expected": "预期看到什么", "decision_rule": "通过/失败判据与下一步", "blocking": true,
    "fact_refs": ["F-0006"]
  }],
  "next_experiments": [{
    "id": "NX-01", "change": "下一轮改什么", "rationale": "为什么（对应哪个原因/证据缺口）",
    "expected": "预期结果与判别", "control": "对照/重复/空白", "fact_refs": ["F-0006"]
  }],
  "coverage": {
    "hypothesis_variables": {"status": "covered|gap|unknown|not_applicable", "evidence": "……", "fact_refs": []},
    "controls": {"status": "…", "evidence": "…", "fact_refs": []},
    "equipment_materials": {"status": "…", "evidence": "…", "fact_refs": []},
    "time_cost": {"status": "…", "evidence": "…", "fact_refs": []},
    "parameter_range": {"status": "…", "evidence": "…", "fact_refs": []},
    "risk_anomaly": {"status": "…", "evidence": "…", "fact_refs": []}
  },
  "limitations": ["…"],
  "uncertainties": ["阈值/单位/方法口径的不确定性…"],
  "sources": [{"file": "bending_traces.csv", "role": "raw traces", "notes": "…"}]
}
```

## 五段的判断规则（按证据写）

- **结果趋势**：方向（升/降/平/无单调趋势/平台）以 Theil-Sen 斜率 + Spearman rho + OLS R² 为准，
  幅度写起点→终点、差值/百分比、斜率；`basis` 写清区间、纳入的分组、拟合/比较方法；平台写
  plateau=yes，饱和/截顶（max 重复过多）要在 `uncertainties` 说明可能是检测上限。
  跨批次时同时看 `group` 与 `group_trend`：组间均值差 vs 组间斜率差是两件事。
- **异常点**：先看 `anomaly` 类 fact（点级残差 modified z / 序列斜率 modified z / 序列高离群率 /
  分组×索引 cell / 分组均值）。`object` 必须定位到行号、样本、批次或序列 id；`rule`/`threshold`
  写清用的规则与阈值（默认 |z|>3.5；SOP 有阈值时以 SOP 为准并在 `unsourced_numbers` 说明）；
  `confidence` 区分"强离群（多倍 MAD）"和"边界命中"。**不要把设计上的标准浓度点（如 10 µg/mL
  校准点）当异常**——analyze 已把 conc/time 当自变量，不再作为被检量。
- **可能原因**：候选至少覆盖：批次/通道/仪器/操作效应、样本处理或记录/数字化伪影（四舍五入、截顶、
  复制）、真实处理效应（需要对照/剂量梯度支撑）、时间漂移/试剂变化（变点 fact）。按"支持证据数量与
  强度 + 能否解释离群幅度/模式 + 反证可排除性"排序；先写最强，再写替代解释；必须写排除过程和
  可检验预测。无对照时不做因果断言，`is_causal_claim=false` 或改措辞。
- **复核步骤**：按"最便宜、最能证伪"排序；`blocking=true` 的条目（如质控失败/原始导出对不上）
  应先做；每条能交给第二个人照做（文件/字段/日志 + 预期 + 判据）。
- **后续实验建议**：针对最大的证据缺口（缺对照、重复不足、只在一个剂量/时间点/批次出现、
  样本量小、测量范围受限、只看到相关），写清改什么、为什么、预期能看到什么、并行对照是什么。
  不写"扩大样本量"这种无对象建议。

## 常见输入形态与处理

| 形态 | 线索 | 处理 |
|---|---|---|
| 多条弯曲轨迹（197 条） | 长表 `trace_id, time, value` 或宽表/MAT | `series_collection` + 序列斜率/离群 fact；按 trace 定位再映射 sample/batch |
| 工作簿多 sheet（校准/时间过程/QC…） | XLSX 多 sheet | 每个 sheet 一表；看 `calibration`/`group`/`group_trend`/`control`/`cell anomaly` |
| 计算实验（如 5-split × 2-estimator） | 结果 JSON/CSV | `metric` facts 为输入口径；`summary`/`group` 为原始数据；比较要写差值与不确定度 |
| 原始曲线/图谱图片/PDF 论文 | 图片、PDF、DOCX | 用平台 pdf-text-tool / ocr-tool / pdf-render-tool；读到的内容写进 `sources`，不编造数值 |
| 设备日志/批记录 | .log/.txt | 用 read/grep 查批号、时间、报警；在 `equipment_materials`/`verification` 引用 |

## 异常处理

| 情况 | 做法 |
|---|---|
| 某个文件解析失败 | extract 记 `extract_error`；`limitations` 点名文件，`status=partial`，不假装读过 |
| 缺对照/空白 | `controls.status=gap`，原因候选里写"无法排除批次/操作效应"，下一轮补对照 |
| 重复数不足（n<3） | 不报 p 值/不写"显著"；异常只用稳健规则并标 low confidence |
| 单位/量级不明 | 保留表头单位；无单位的在 `uncertainties` 写明"按表头/假设单位"；不擅自换算 |
| 读数超量程/饱和 | 看 `saturation_suspect`/`plateau`/重复值 fact；写"疑似截顶/上限"，复核查仪器量程/原始导出 |
| 结论互相冲突（如组均值 vs 组斜率） | 两条都列为 fact，在 `uncertainties` 解释差异来源，不挑一条掩盖另一条 |
| 表格太大 | analyze 对分组/序列有上限记录；`tables.json` 写明行数；抽样结论标 caveat |
| 门禁失败 | 按 `validation.json` 报错修：补 fact_refs、把数字换成 fact 值或加 `unsourced_numbers`；绝不放宽门禁 |

## 输出契约与完成判据

- `validate_interpretation.py` → `VALIDATION PASS`；`finalize.py` → `FINALIZE PASS`（退出码 0）。
- `result.json` 含 `case_id` + `output_contract` 全部字段；每个字段映射到的文件真实存在且非空。
- 五段每段 ≥1 条且每条有 fact 引用；原因有 support + counter + prediction；复核有 file_or_field +
  expected + decision_rule；六类 coverage 齐全；`limitations`/`sources` 非空。
- 报告里的数字在 `evidence_map.json`/`fact_ledger.json` 可回溯到文件/表/列/行；没有编造的读数、重复数或原因。
- 最终 `/app/output` 里没有 PNG/PDF/DOCX 等二进制文件（数据输入在 `/input`；输出仅文本）。

## 参考与模板

- `reference/method_rules.md`：趋势/异常/原因/复核/后续实验的判定细则、阈值与措辞强度。
- `reference/six_elements.md`：六类要素的覆盖口径与留痕字段。
- `reference/output_contract.md`：interpretation.json 与 result.json 字段、示例、常见门禁报错修法。
- `reference/reading_other_materials.md`：PDF/DOCX/图片/日志的读取与引用规范。
- `templates/interpretation.template.json`、`templates/cause.template.json`。
- `examples/synthetic_case/`：三个合成案例（弯曲轨迹 / iris 计算实验 / 多 sheet 工作簿）与自检产物，
  **明确标注为示例，不是正式案例答案**。
