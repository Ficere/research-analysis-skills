# SUBMISSION — source-value-chart-authoring（源数值绑定图稿生成与编辑）

作品：`source-value-chart-authoring`（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-analysis-skills/tree/main/source-value-chart-authoring

## 好任务

**真实问题**：把源数据表/工作簿变成能进论文的图，看似是"画图"，实际要同时处理：数据→图元映射
（柱高/点位置/热图值/误差线长度）、样式（字号/线宽/配色/面板/留白）、标注校验（轴标签+单位、图例
与系列、误差线含义、n、显著性）、可编辑源文件与 PDF/PNG 导出，以及"图上每个数来自源数据哪一格"。
现有 Agent/绘图库的典型失败是"画得像但不准"：数值与表对不上、图例/单位错配、中文字体缺失成方框、
文字转曲不可编辑、导出不了矢量 PDF、事后无法回溯某个柱子来自哪一行。平台隐藏案例为
"source_value_chart"：以真实生物源数据画 figure03 类图稿，并要求可编辑 SVG/PNG/PDF 与源保留编辑。

**为什么值得做**：投稿/返修时审稿人问"这个数值怎么来的"，图必须能回指源数据表并可由第二个人按同一
spec 重画出同一张图。本 Skill 用**单一事实源 `chartspec.json`** + 确定性渲染 + 逐点源数据门禁，把
"数值绑定、样式可复用、三格式一致、编辑保真"变成可复跑流程；不做无数据示意图，不编造统计量。

**边界**：不做统计方法选择/显著性检验计算（只把已给的均值/误差/显著性如实画出）；不做生图模型风格图；
不重绘复杂原生 path 的图稿（编辑模式只改文本/属性/注释并保留未选元素）。

## 好作品

**入口**：`SKILL.md`（合法 frontmatter；触发条件、10 条不可违反规则、运行契约、Step 0–8 命令、
chartspec 速查、图型/标注/自查规则、异常处理表、完成判据）。

| 目录 | 内容 |
|---|---|
| `scripts/figlib.py` | 统一 display list → SVG（真实 `<text>`+`data-*`）/ PNG（Pillow 300dpi）/ PDF（矢量+Helvetica/Helvetica-Bold；CJK/旋转自动回退嵌入位图页）；纯标准库导入 |
| `scripts/svgio.py` | SVG 清点（texts/ids/data-*/colors）、编辑计划应用与"未选中元素字节不变"审计、SVG→图元往返（PNG/PDF 导出） |
| `scripts/discover_input.py` | 清点 `/input`、case_id、output_contract、figure 线索 |
| `scripts/read_sources.py` | CSV/TSV/XLSX 全 sheet/JSON → 规范化表（保留原始行号）；现有 SVG/PNG/PDF 清单 |
| `scripts/suggest_spec.py` | 从表自动生成源绑定草稿 spec（每个点含 file/sheet/col/row 或 mean 聚合 rows） |
| `scripts/validate_spec.py` | 源数据门禁：逐点回读源单元格/重算聚合，比对图上数值；结构/标签/hex/重复 x 检查；写 source_ledger |
| `scripts/render_figure.py` | 布局引擎：bar/grouped_bar/stacked_bar/line/scatter/heatmap/box；nice ticks、误差线（对称/非对称）、图例、注释/显著性括号、面板 A/B、色条、数值标签、脚注；SVG 数据图元带 data-source/data-value |
| `scripts/edit_svg.py` | 编辑模式：replace_text/set_text/set_attr/remove/add_text/reflow_legend；保真审计；PNG/PDF 往返 |
| `scripts/finalize.py` | 门禁（spec PASS、SVG 有 text 无 image 有 data-source、PNG 非空白、PDF 头/尺寸、编辑保真）+ `source_map.json`/`style_config.json`/`figure_manifest.json`/`change_log.json`/`audit_report.md`/`result.json` + output_contract 映射 |
| `scripts/selfcheck.py` | 3 个合成案例 + 4 个负例 + CJK 回退检查 |
| `reference/*.md` | 图型/样式/出处规则、源绑定与报错修法、编辑模式、输出契约 |
| `templates/` | `chartspec.template.json`、`edit_plan.template.json` |
| `examples/` | 合成输入（CSV/JSON，明确标注示例）+ 自检产物片段 |

**关键设计（对应评分点）**：

- **数值可回溯**：`validate_spec.py` 回读每个 `file#sheet!col+row`，数值不符即失败；支持 `agg=mean/sum/min/max`
  按 `rows` 重算；`source_map.json` 与 SVG `data-source`/`data-value` 一一对应；`audit_report.md` 给出门禁证据。
- **三格式真实可编辑**：SVG 用 `<text>` + 字体栈（无转曲/无 `<image>`）；PNG 300dpi Pillow 渲染；PDF 用自写
  PDF writer 输出**矢量 + 可选文本**（Helvetica/Helvetica-Bold），并诚实标注 CJK 时的位图回退。
- **编辑保真**：`edit_svg.py` 只改选中元素，`edit_report.json` 报告 changed 元素与 matched 数；`reflow_legend`
  在文本变长后重排图例避免遮挡；改数值必须回源绑定 spec 重渲染。
- **标注齐全**：轴标签+单位（来自表头）、图例、误差线含义/n、面板编号、显著性注释（仅在有统计文件时）、
  source 脚注；`show_values` 可把源值标在柱顶/热图格。
- **可复用**：纯标准库 + Pillow 可选；`--input/--work/--out` 可换；无案例硬编码；同 spec 重跑 SVG 字节一致。

## 好效果

**实际做过的验证（可复跑）**：`scripts/selfcheck.py`（合成案例，非隐藏案例）：

```
SELFCHECK figure_a: PASS marks=6 pdf_mode=vector png=[1772, 1181]
SELFCHECK figure_b: PASS marks=72 pdf_mode=vector png=[2480, 2008]
SELFCHECK figure_c: PASS changed=6 png=[1181, 788] pdf_mode=vector
NEGATIVE wrong_value / missing_source / bad_row / bad_col: REJECTED as expected
CJK: SVG keeps <text> in Chinese; PDF mode = raster_fallback (reported honestly)
SELFCHECK RESULT: PASS (3 synthetic figure cases + 4 negative spec tests + CJK fallback)
```

- **A 分组柱+误差线**：6 个源单元格全部核对通过；CSV 长表按 condition×treatment 取 6 点、SD 误差线；
  SVG 6 个 `data-source`、PDF 矢量文本（`pdf_text_mode=vector`）、PNG 150×100 mm@300dpi。
- **B 4 面板图**：从 4-sheet XLSX 读取 72 个源点（line 18 / scatter+err 6 / heatmap 12 / box 36）；四类图型
  与共享/独立坐标正确；SVG 72 个数据标记、无位图；PDF 矢量；人工查看 PNG 后修正了热图轴标签与面板
  编号的遮挡（`reference/chart_rules.md` 已写入该检查）。
- **C 源保留编辑**：现有 SVG 改名 "Control"→"Vehicle control"、`reflow_legend` 重排图例、改 48h Treated 柱
  `fill` 为 `#009E73`、加修订注记；`changed_elements=6`（未选元素保持不变），PNG/PDF 正常导出。
- **负例门禁**：把 y 改成 99.9 / 删 source / 错行 999 / 错列名，均被 `validate_spec.py` 拒绝并指出具体
  `file#sheet!col+row` 与值差。

**相对基础 Agent 的提升点（设计层面，最终以平台对照为准）**：把"画完看图"升级为"逐点源值门禁 + 可编辑
三格式 + 可审计编辑"；异常（源值不符、缺 source、错行错列）在渲染前就拦住；多面板/热图/箱线/误差线
标准化，换数据/换学科只换输入和 spec。**平台隐藏案例与评分未在本地复现，本文件不声称任何平台分数。**
