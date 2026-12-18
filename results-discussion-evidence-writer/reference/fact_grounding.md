# 事实台账与数字门禁

## 1. facts.json 的 fact 类型与来源

| type | 含义 | 示例 metric | 取值 | n | source |
|---|---|---|---|---|---|
| `cell` | 源表每个数值单元格 | `yield_pct (row 3)` | 该单元格值 | 1 | `{file,sheet,col,row}` |
| `summary` | 整列描述统计 | `yield_pct mean/SD/n/min/max` | 均值/SD/n/… | n | `{file,sheet,col,rows}` |
| `group` | 分组均值/SD/n | `yield_pct group=Control mean` | 组均值/… | 组 n | `{file,sheet,col,rows}` |
| `test` | 组间差/百分比/Welch p | `yield_pct percent change High dose vs Control`、`… Welch p (High dose vs Control)` | 差值/%/p | n1+n2 | `{file,sheet,col}` |
| `trend` | 时间/剂量趋势 | `remaining_mg_per_L vs time_h slope`、`first value at time_h=0` | 斜率/首末值/% | 点数 | `{file,sheet}` |
| `metric` | 输入 JSON 里的报告值 | `anova_p`、`high_vs_control_p` | 数值 | — | `{file,json_path}` |
| `figure_reading` | 读图得到的数值 | `<figure> <panel> <label>` | 数值 | 可写 n | `{file,panel,label}` |
| `error` | 某文件/表解析失败 | `fact extraction failed for …` | — | — | `{file}` |

每个 fact 有 `fact_id`（F-0001…）。`extract_facts.py` 生成（含 figure_readings 与 JSON 指标）。
**注意**：`metric` 类是"as reported"（如 stats.json 的 ANOVA p），不要改写或重算；`test` 类的 Welch p
由脚本用正态近似筛查计算，写进正文时注明"Welch test / screening"，必要时以 stats 文件的 p 为准。

## 2. 数字匹配规则（check_draft.py）

- 草稿里的每个数值 token（不含图/表编号、引用、章节号）与 fact 的 `value`/`n`/`t`/`df`/`diff`/`p`/
  `first`/`last`/`slope`/`sd` 比较：按**书写小数位**四舍五入后相等（如 fact 41.778 写 41.78 或 41.8 均可）；
  百分比写法允许 fact 为比例时 ×100 匹配。
- 允许的例外：标准阈值 0.05/0.01/0.001/95/0；`100%`；`reference` 的出版年；`Figure 1`/`Table S1`/
  `Panel B` 等编号；`Section 3.2` 类章节号；`writing_notes.unsourced_numbers` 里声明了 value+reason 的数。
- 建议：均值±SD 写成 fact 值（可先用 `facts.json` 查），组间差/百分比/p 直接引用已算 fact；用
  `[[F-xxxx]]` 行内 tag 可让句子与 fact 的映射精确（最终输出自动剥离 tag）。
- 找不到来源的数**不要写**；确需写（如方案规定 37 °C、5 次重复设计）就在 `writing_notes.json`：
  `"unsourced_numbers": [{"value": 37, "reason": "protocol temperature in task.md"}]`。

## 3. writing_notes.json

```json
{
  "design": "randomized controlled dose-response with vehicle control and blinded measurement",
  "error_bar_definition": "SD",
  "unsourced_numbers": [{"value": 0.05, "reason": "standard significance threshold"}],
  "results_interpretation_allowed": "false",
  "limitations": ["Single synthetic batch; illustrative only."],
  "uncertainties": ["p values are unadjusted; screen only"],
  "human_confirmation_required": ["confirm half-life with the original analyst"],
  "revisions": [{"action": "recomputed n per group", "reason": "graphics label said 5, table has 6"}]
}
```
- `design` 含 randomized/controlled/placebo/vehicle/sham/perturb/knockout/knockdown/ablation/intervention/
  dose-response/blinded/crossover/inhibitor/rescue 之一才允许 Discussion 用因果措辞；没有则把因果句改成
  "may reflect / was associated with / cannot be established"。
- `error_bar_definition` 与正文的 ± 对应；不填但正文有 ± 且未出现 SD/SEM/CI 会报错。
- `results_interpretation_allowed=true` 可关闭 Results 的 interpret-verb 警告（不推荐）。

## 4. claims.json / evidence_map.json

- `claims.json`：逐句 `{claim_id, section, sentence_no, sentence, fact_ids, numbers, citations, flags{significant,null,causal,limitation}}`。
- `evidence_map.json`：`by_fact`（fact → claim ids）、`by_claim`、`references_cited`（解析成功的引用）、
  `citations_all`、`unsourced_numbers`（声明但未核对的数）、`figure_readings`、`facts_used`。
- finalize 还会输出 `references_used.json`（全部文献/引用/解析结果）与清理 tag 后的正文。

## 5. 常见门禁报错与修法

| 报错 | 原因 | 修法 |
|---|---|---|
| `number X is not grounded in any fact …` | 数值无来源/写错/用了口算值 | 查 facts 用真实值；或用已算 fact 的差值/百分比；确需就在 notes 声明 |
| `causal/mechanistic wording 'because' belongs in Discussion` | Results 写了原因 | 删掉原因，只留观察；解释移到 Discussion |
| `interpretation verb 'suggest' … Results`（warning） | Results 用了 suggest/indicate/likely | 改成 "was higher/lower/showed"，解释放 Discussion |
| `discussion … causal wording 'caused' without design evidence` | Discussion 用因果词但 design 无证据 | 改 hedge（may reflect / associated with / cannot establish）或补真实设计证据 |
| `significance/null claim without a linked test fact` | 写"significant/no difference"没有检验 fact/p/CI | 引用 test/stat fact 或句内写 p 值；没检验就不写"significant" |
| `citation … does not match any provided reference` | 引用不在 references.json | 改成给定文献（author-year/[n]）；不要编 |
| `Discussion has no citation` | 有文献却没引用 | 每条一致/不一致论断引用对应文献 |
| `Discussion reports N limitation statement(s)` | 局限 <2 句 | 写两条具体局限（样本/批次/设计/统计/外推） |
| `draft uses '±' but never defines the error bar` | 没定义误差线 | 写 "mean ± SD/SEM/95% CI" |
| `citation … but no reference list was found`（warning） | 输入无文献列表 | 不编引用；limitations 注明 references 缺失 |
| `input has figures/tables but the draft never refers to a Figure/Table`（warning） | 没提图/表 | 在 Results 引用 Figure 1/Table 1 |
| `facts with units referenced … unit text not found`（warning） | 写了数但没写单位 | 数值后补单位（与 fact 一致） |
