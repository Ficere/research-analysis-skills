# 图型与样式规则（源数值绑定图稿）

## 1. 图型选择

| 数据形态 | 图型 | 要点 |
|---|---|---|
| 分类 × 一个数值（每类一个值或均值） | `bar` | 柱宽 ~0.8 band；默认 y 从 0 起；加 `err` 才有误差线 |
| 分类 × 2+ 系列（如对照/处理、多批次） | `grouped_bar` | 同组柱并排、共享基准；系列顺序固定并在图例一一对应 |
| 分类 × 多系列组成 | `stacked_bar` | 仅当各部分相加有明确意义；段上标值需与源值一致 |
| 连续自变量（时间/剂量/浓度） × 1+ 系列 | `line` | 点用圆点、线宽 2；缺测的空点断开（不要连线跨空值）；点少（≤6）可考虑 `scatter` |
| 两个连续变量 / 剂量-反应 | `scatter` | 建议带 `err`；不要连成线除非实验就是连续追踪 |
| 矩阵（基因 × 时间/处理） | `heatmap` | 顺序色阶；色条标数值范围；格子内标值（≤100 格） |
| 多组分布（n≥5 原始值） | `box` | 箱=Q1–Q3，线=中位数，须=1.5×IQR 内极值，离群点空心圆；不要用箱线图掩盖 n<3 |
| 多面板组合 | `layout.columns=2` 等 | 每面板独立坐标；面板编号 A/B/C/D 由渲染器自动加（`label` 可覆盖） |

## 2. 轴与刻度

- 轴标签格式 `Quantity (unit)`；单位来自源表头括号；没有就只写名称并在 `limitations` 记"单位未标注"。
- y 轴：数值图自动取 nice ticks（1/2/2.5/5×10^k）；柱状图默认从 0 起；`y.min`/`y.max` 可显式覆盖——
  一旦截断，在 `subtitle`/`caption` 写"y axis truncated at …"。箱线图/散点按数据范围加 padding。
- x 轴：分类用 `x.values` 的顺序（=源表出现顺序或任务指定顺序）；数值 x 只画范围内的 nice ticks。
- 刻度字号自适：分类 >10 个时自动缩小；>18 个建议拆面板或缩短标签（在 caption 给全称）。
- 不要用 3D、阴影、渐变；不要双 y 轴除非任务明确要求（本渲染器不提供双轴，拆成两个面板）。

## 3. 图例、颜色、误差线

- 多系列必画图例（渲染器自动）；图例名=系列名，不用单字母/代号除非源表如此。
- 色板默认 Okabe-Ito：`#0072B2 #D55E00 #009E73 #CC79A7 #E69F00 #56B4E9 #F0E442 #222222`（色盲友好）。
  同一实体跨面板/多图用同一颜色；语义固定（如 Control 蓝、Treated 橙），并在 `style_config.json` 记录。
- 误差线：仅当源表有 SD/SEM/CI 列；`err` 数值或 `[lo, hi]`；在 subtitle/caption 写明"Mean ± SD, n = …"。
  不要从原始值自己算 SD 而不声明（如需可写 `annotations`/caption 说明由源表某列计算）。
- 显著性：只在有统计输出文件时画。`annotations` 画括号（`x1`/`x2` 分类或数值，`y` 数据坐标）或文字标注
  （`x`,`y`,`text`）；把 p 值来源写进 text/caption；不要编造 `*`。

## 4. 标题、注释、来源脚注

- `title`：一句结论性/对象性标题（≤95 字符换行）；`subtitle`：设计、n、误差线含义；`caption`：图注细节。
- `source_note`：`Source: <file>#<sheet>, columns <…>.` 让读者知道数据来源；`finalize` 另写 `source_map.json`。
- 每个面板可单独 `title`/`x`/`y`/`annotations`/`legend`。
- 多面板的面板编号（A/B…）在左上角；`id` 同时用于 `source_map.json` 的 `panel` 字段。

## 5. 尺寸与导出（投稿口径）

- 单栏 85–90 mm，双栏 170–180 mm，多面板 190–210 mm；高度按面板数 90–170 mm。
- SVG：`viewBox` 单位 = px@96dpi；文字用 `<text>` + 字体栈（Helvetica/Arial/Noto Sans CJK SC/PingFang SC）；
  数据图元带 `data-role`（data-bar/data-point/data-cell/data-box）、`data-source`、`data-source-value`、`data-value`。
- PNG：默认 300 dpi（可设 `style.dpi`），白底；字体用 `probe_env.py` 找到的第一个可用 CJK/无衬线字体。
- PDF：拉丁字符+无旋转+常规/粗体 → 矢量 + 真实 Helvetica/Helvetica-Bold 文本（可检索/可编辑）；
  含中文、旋转或其它非 Latin-1 字符 → 自动嵌入位图页（`pdf_text_mode=raster_fallback`），在
  `result.json.limitations` 说明。不要在文字里用 emoji/箭头/长破折号来避免不必要回退（可用 "-"、">="）。
- 渲染器不依赖 matplotlib；同 spec 重跑 SVG 字节级一致（无随机/时间戳）。

## 6. 常见"画得像但不准"清单（渲染前自查）

- [ ] 每根柱/每个点/每个热图格的数值等于源单元格（validate_spec PASS）
- [ ] 轴标签有量 + 单位；量级/单位与源表一致（如 µg/mL 不是 mg/mL）
- [ ] 图例与系列颜色/顺序一一对应；没有多系列共用同一色
- [ ] 误差线含义与 n 已写；没有凭空加误差线
- [ ] 标准品/对照/阴性结果如实呈现（不删减不利数据，除非任务明确要求子集并说明）
- [ ] 长标签未遮挡/未截断；面板对齐、留白一致；数值标签不压线/不压柱顶
- [ ] 中文不乱码（PNG 目检；SVG 字体栈有 CJK 回退）
- [ ] SVG 有 `<text>`、无 `<image>`；PNG 非空白；PDF 打开有内容
- [ ] 图注/脚注给了源文件、sheet、列名、n、误差线含义
