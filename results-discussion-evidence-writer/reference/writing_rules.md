# 写作规则：Results 与 Discussion 的分工、句式与边界

## 1. 两节的分工（门禁会查）

| | Results | Discussion |
|---|---|---|
| 回答 | 我们**观察到**什么 | 这**意味着**什么 |
| 内容 | 数据/图读数、方向、幅度、n、误差线、统计量（与检验）、图/表编号、阴性结果、缺失 | 主要发现一句、与给定文献一致/不一致、可能机制与替代解释、因果边界、局限、下一步 |
| 禁止 | `because / due to / caused by / mechanism / explains / attributable to / drives`（直接拒绝）；`suggest/indicate/likely`（警告） | 编造引用、无设计证据的因果措辞、`proves/demonstrates conclusively`（拒绝）、只有 1 条/空泛的局限 |
| 引用 | 尽量不引（警告） | 必须至少一处引用（有文献列表时） |

## 2. Results 写法

**结构**：按图序或问题组织。每段：对象/分组/n → 主要读数（含单位、误差线含义）→ 方向/幅度/
差异 → 统计量（如有）→ 图/表编号。

**句式模板**（把尖括号换成 fact 值）：
- "In the <group> group, <measure> was <mean> ± <SD>% (mean ± SD, n = <n>) (Figure 1)."
- "The <measure> increased from <first> at <x1> to <last> at <x2> (a <pct>% change)."
- "The difference between <A> and <B> was <diff> <unit> (Welch p = <p>; test reported in stats.json)."
- "<Measure> did not differ significantly between <A> and <B> (p = <p>), although the study may be underpowered."
- "No data were available for <quantity>; this is reported in the limitations."（不编数）

**不要**：
- 把"趋势"写成逐点复述（"at 0h it was X, at 2h it was Y, …"堆 10 个数）——给幅度/斜率/首末值 + 关键拐点；
- 把显著性写成"明显/显著"而没有检验；
- 把图上的估算值写成源表数值（只写 `figure_readings` 里读到的）；
- 均值±SD 不写 n 或不定义 SD/SEM。

## 3. Discussion 写法

**结构**（2–4 段）：
1. **主要发现**一句 + **与给定文献的一致/不一致**（每条落回具体点；写清证据来源）。
2. **可能机制/替代解释** + **因果边界**（本设计能/不能说什么；无设计证据时写 may reflect / cannot be attributed）。
3. **局限**（≥2 条具体）+ **下一步**（针对最大缺口）。

**句式模板**：
- "The <direction> in <measure> is consistent with <Author> (<year>), who reported <their finding>."
- "In contrast, <Author> (<year>) found <different result>, which may reflect differences in <strain/condition/method>."
- "Because <design limitation>, the present data cannot establish that <X> caused <Y>; the association may instead reflect <alternative>."
- "Several limitations should be noted. First, <sample size/replication>. Second, <design/measurement>. Third, <statistics/extrapolation>. Future work should <specific next step>."

**因果阶梯**（措辞强度必须与证据匹配）：

| 证据 | 可用措辞 | 不能用 |
|---|---|---|
| 单组/单时间点描述 | "was higher/lower", "showed" | associated with（如果没做关联分析） |
| 观察性关联（有分组/相关） | "was associated with", "co-varied with", "was consistent with" | caused, due to, leads to |
| 有对照/剂量梯度/随机化/扰动/敲除/盲法 | "caused", "led to", "due to", "drove"（需在 `writing_notes.design` 写明设计） | proves, confirms causality |
| 只有推测机制 | "may reflect", "could be explained by", "one possibility is" | demonstrates, proves |

## 4. 统计报告

- 报告：n（每组）、中心趋势（mean/median）、离散（SD/SEM/95% CI，必须定义）、检验名/统计量/p 值（as reported 时注明来源）。
- "significant" / "no significant difference" 必须链接 `test`/`stat` fact 或句内 p/CI；不要用"显著"
  描述没有检验的差异（改 "numerically higher"）。
- 多重比较未校正时写"p values are unadjusted/screening only"；p 值不要写成 0 或 0.0000（写 p<0.001）。
- 报告效应量（差值/百分比）比只报 p 值更重要；差值用 facts 里的 difference/percent change 值。
- 不把"相关"写成"因果"；不把"未达显著"写成"无效应"（写"no significant difference; the study may be underpowered"）。

## 5. 局限分类（至少 2 条，具体到本研究）

| 层面 | 示例（按输入事实改写） |
|---|---|
| 样本与功效 | "sample size was small (n = 6 per group), so the variance estimate is imprecise" |
| 重复与批次 | "single-batch experiment without independent biological replication" |
| 设计/因果 | "single temperature/dose/time point, no manipulation, so temperature dependence cannot be estimated" |
| 测量/仪器 | "readings were taken from one instrument/plate; no independent calibration" |
| 统计 | "the reported ANOVA p value was taken from stats.json rather than recomputed; multiple comparisons were not adjusted" |
| 外推性 | "only one strain/condition was tested, limiting generalization" |
| 数据质量 | "missing values/truncated measurements for <quantity>" |

不要写："样本量较小，未来需进一步研究"（空泛）。要写清"哪方面、影响哪条结论、下一步怎么补"。

## 6. 常见失败模式 → 改写

| 失败 | 例子 | 改写 |
|---|---|---|
| 读数复述/流水账 | "At 0h 50.1, 2h 39.9, 4h 31.2, 8h 19.6, 12h 12.9, 24h 3.0" | "Remaining drug declined from <first> at 0 h to <last> at 24 h (<pct>% decrease), with a slope of <slope> <unit>/h" |
| 把正常波动当异常 | "a slight dip at 12 h was abnormal" | 仅在 facts 有离群/检验支持时写；否则不写 |
| 因果断言 | "The additive caused the yield increase" | "Yield was higher with the additive; given the single-batch design, this association may reflect the additive or batch effects" |
| 无依据显著 | "The difference was significant" | "The difference was <diff> <unit> (p = <p>, Welch test)" |
| 引用堆砌不相关 | "Several studies (A 2018; B 2019; C 2020) support this." | 每条引用写清"一致/不一致 + 具体点" |
| 局限泛泛 | "There are some limitations." | 两条具体局限（见上表） |
| 编数补图 | 图上读数不清也写具体值 | 用 `figure_readings` 的 `confidence=low` 或不写；写"figure not quantified" |
