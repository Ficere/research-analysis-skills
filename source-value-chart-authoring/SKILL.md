---
name: source-value-chart-authoring
description: 从源数据表生成或编辑"数值来源绑定"的科研图稿：读取 CSV/TSV/XLSX（全 sheet）/JSON 与现有 SVG，把每个柱高/点/扇区/热图单元映射到具体单元格（file#sheet!col+row），按数据真实值渲染可编辑 SVG（真实 <text>、无位图、data-source 属性）+ PNG 预览 + PDF，并做标注/单位/图例/误差线/样本量校验与源数据回溯；支持对既有 SVG 做保留源数据与未编辑元素的文本/配色/注释修改。适用于"根据这张表画图/把 figure03 的图重画/源数据图表/柱状图折线图热图箱线图多面板/改标签改配色但不改数/出可编辑 SVG+PNG+PDF/校验图上的数和表一致"等任务，English: source-value chart, data-bound figure, editable SVG/PNG/PDF from spreadsheet, figure edit preserving source.
---

# 源数值绑定图稿：先建"数据→图元"映射，再渲染三种格式，最后过源数据门禁

科研图最贵的错误不是"画不出来"，而是"画得像但不准"：柱子高度和表里对不上、图例与系列错配、单位/量级
写错、字体乱码、文字转曲不可编辑、导出不了 PDF、说不清某根柱子来自哪个单元格。本 Skill 用**单一
事实源 `chartspec.json`**：每个数据点写清源文件/表/列/行，`validate_spec.py` 逐点回读源表比对数值，
`render_figure.py` 从同一份 spec 生成可编辑 SVG（真实 `<text>` + `data-source`/`data-value` 属性）、
PNG 与 PDF，`finalize.py` 再查 SVG/PNG/PDF 与 `result.json` 契约。

## 何时使用

- 「用这张表画一张图/重画 figure03/把多张 sheet 画成多面板图/做一个带误差线的分组柱状图」。
- 「改这张现有 SVG 的标签/配色/注释，但不要改数据和其他元素」→ 用编辑模式（`edit_plan.json`）。
- 「检查图上的数值/单位/图例是否和源表一致/给每个图元标来源」。
- English: create a source-bound chart from a spreadsheet; redraw a figure from real values;
  edit labels/colors of an existing SVG while preserving source values; export editable SVG + PNG + PDF.
- **不适用**：没有源数据的示意图/机制图/流程图（本 Skill 不做无数据装饰图）；需要生图模型或照片
  风格；统计方法本身的选择（只把给定均值/误差/显著性如实画出来，不重算显著性）。

## 不可违反的规则

1. **每个图元必须可回溯**：数据点 `source` 必须给出 `file`/`sheet`/`col`/`row`（或 `rows`+`agg`），
   `validate_spec.py` 回读源表比对：柱高/点位置/热图值 = 单元格值（或声明的 mean/sum 聚合重算值）。
   对不上就拒绝渲染；派生值必须写 `formula` + `inputs`。
2. **不改写源数据**：不要为了让图好看而改数、改单位、改行；需要子集/排除必须在 spec 里显式列出所选
   行并保留 `source`（`selection`/`excluded` 可选字段说明原因）。图上数值来自源表，不口算。
3. **文字可编辑**：SVG 用真实 `<text>`（不转路径、不嵌 `<image>`）；标签/单位/图例/注释/样本量都在
   spec 里显式写出。中文用系统 CJK 字体（`probe_env.py` 查），PNG 用同一字体的 Pillow 渲染。
4. **三格式一致**：SVG/PNG/PDF 从同一 display list 生成；PDF 在拉丁字符 + 无旋转文字时为**矢量 + 真
   文本**（`pdf_text_mode=vector`），含中文/旋转/特殊字符时退化为**嵌入位图页**（`raster_fallback`）
   并在 `result.json.limitations` 如实说明（SVG 仍是可编辑矢量，PNG 是栅格）。
5. **标注齐全**：坐标轴标签 + 单位、图例与系列一一对应、误差线含义（SD/SEM/CI）在图注/副标题写清、
   样本量 n 写出、显著性/注释不臆造（有统计文件才画，否则写"see stats file"/不画）、面板编号 A/B、
   源数据脚注（文件 + sheet + 列）。
6. **不伪造**：没有的统计量/显著性/p 值/误差线不编造；缺数据、缺单位、缺列时在 `limitations` 写明并
   用 `status=partial`；读不到的就别画。
7. **编辑模式保真**：`edit_svg.py` 只改 plan 选中元素；未选中元素必须逐字节不变并在 `edit_report.json`
   报告 changed 元素数；改数值/几何必须回到 spec（源绑定）重渲染，不在 SVG 里手改数字。
8. **不预置答案**：3 个固定案例各自从 `/input` 运行；不提交预生成图稿/二进制资源；`/app/output` 只交
   本次运行产物（运行时 PNG/PDF 可以生成，提交包 `outputs/` 只收文本）。
9. **坐标轴诚实**：柱状图默认从 0 起（避免夸大差异）；截断/自定义范围要在 y 轴或图注写明；不擅自
   裁剪把差异夸大。
10. **可复跑**：同 spec 两次渲染 SVG 文本一致；输出文件名/目录遵守 `output_contract`；脚本无案例硬编码。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 挂载 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（`case_id`、`task_instruction`、`output_contract`、可能的 `figure_id`/`style`）、`/input/task.md`、数据表/工作簿/现有图稿 |
| 工作目录 | `/app/work`；输出 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；脚本秒级完成，先出图再迭代 |
| 依赖 | Python 3 标准库；PNG 与 PDF 位图回退需 Pillow；不依赖 matplotlib/numpy/浏览器 |
| 资源 | ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**提交包只放文本** |
| 输出 | `<figure_id>.svg`、`<figure_id>.png`、`<figure_id>.pdf`、`source_map.json`、`style_config.json`、`figure_manifest.json`、`change_log.json`、`audit_report.md`、`render_command.md`、`result.json` |

`result.json` 必含 `case_id` + `output_contract` 每个字段（值为相对路径或原样保留）、`status`（ok/partial/failed）、
`deliverables`、`contract_mapping`、`validation`、`source_marks`、`limitations`、`run`。

## 工作流（按顺序执行）

设 `SKILL=/skills/weekly-skill`，`W=/app/work`，`IN=/input`，`OUT=/app/output`。

```bash
# Step 0 环境（字体/Pillow/输入清单）
python3 $SKILL/scripts/probe_env.py
# Step 1 清点 case.json / output_contract / 文件角色
python3 $SKILL/scripts/discover_input.py --input $IN --work $W
# 读 $W/inventory.md：找 figure_id、output_contract 字段、数据文件、是否已有图稿/编辑要求
# Step 2 抽取表格 + 现有图稿清单（SVG 文本/data-* 清点）
python3 $SKILL/scripts/read_sources.py --input $IN --work $W
# 读 $W/sources.md：表 id、行列名、行数；图稿的 texts/data attrs
# Step 3 生成草稿 spec（可加 --table Txxx / --figure-id figure03）
python3 $SKILL/scripts/suggest_spec.py --work $W
# Step 4 读 $W/chartspec.draft.json 与 task.md，按任务改写 $W/chartspec.json：
#   选表/选列/图型（bar|grouped_bar|stacked_bar|line|scatter|heatmap|box）、标题/轴标签/单位、
#   颜色、误差线、注释、面板布局、figure_id、width/height_mm、source_note
# Step 5 源数据门禁（必须 PASS）
python3 $SKILL/scripts/validate_spec.py --work $W
# Step 6 渲染 SVG/PNG/PDF（也可直接 finalize，它会调用）
python3 $SKILL/scripts/render_figure.py --spec $W/chartspec.json --out $OUT --work $W
# Step 7 看图自检（打开 PNG；检查标签遮挡/图例/单位/误差线），改 spec 后重跑 Step 5–6
# Step 8 收尾门禁 + 契约映射
python3 $SKILL/scripts/finalize.py --work $W --out $OUT --input $IN
```

**编辑已有图稿**（任务给的是"改这张图"，不是"从表画图"）：

```bash
python3 $SKILL/scripts/discover_input.py --input $IN --work $W
python3 $SKILL/scripts/read_sources.py --input $IN --work $W        # 看 $W/figures.json 的 texts / data-*
# 写 $W/edit_plan.json（见 templates/edit_plan.template.json），选元素用 id 或 data-role/data-source
python3 $SKILL/scripts/edit_svg.py --plan $W/edit_plan.json --input $IN --work $W --out $OUT
# 读 $W/edit_report.json：changed_elements、preservation_rule、png/pdf
python3 $SKILL/scripts/finalize.py --work $W --out $OUT --input $IN  # 编辑模式自动识别
```

## chartspec.json 速查

```json
{
  "case_id": "与 inventory 一致",
  "figure_id": "figure03",
  "title": "…", "subtitle": "Mean +/- SD; n = 3", "caption": "…",
  "source_note": "Source: data.xlsx#Sheet1, columns …",
  "width_mm": 170, "height_mm": 110,
  "layout": {"columns": 2},
  "style": {"palette": ["#0072B2", "#D55E00", "…"], "font_size": 11, "dpi": 300,
            "grid": true, "show_values": false, "sig_figs": 3},
  "panels": [{
    "id": "A", "chart": "bar|grouped_bar|stacked_bar|line|scatter|heatmap|box",
    "title": "…",
    "x": {"label": "Time", "unit": "h", "values": ["0", "12", "24"]},
    "y": {"label": "Concentration", "unit": "µg/mL", "min": null, "max": null},
    "series": [{
      "name": "Batch B1", "color": "#0072B2",
      "points": [
        {"x": 0, "y": 48.2, "err": 1.1,
         "source": {"file": "data.xlsx", "sheet": "TimeCourse", "col": "Batch B1", "row": 2, "value": 48.2}},
        {"x": "24h", "y": 12.3, "source": {"file": "data.xlsx", "sheet": "TimeCourse",
                                           "col": "Batch B1", "rows": [5, 6, 7], "agg": "mean", "value": 12.3}}
      ]}],
    "annotations": [{"x1": "0", "x2": "24", "y": 60, "text": "* p<0.05 (from stats file)"}],
    "legend": true
  }]
}
```

- `source.row` 是源表**原始行号**（XLSX 的 Excel 行号；CSV 表头为第 1 行）；`source.col` 是表头原文。
  `agg=mean|sum|min|max` + `rows` 表示按所列行聚合，`validate_spec.py` 会重算比对。
- `heatmap`：`x.values` 列标签、`y.values` 行标签，`series[0].points` 每点 `{"x": 列, "row": 行, "value": v, "source": {...}}`。
- `box`：每个 series 一组（`name`=组名），points 只有 `y` + `source`，四分位/须由源值现场计算。
- `err` 可为数值（对称）或 `[lo, hi]`（非对称）——须在 subtitle/caption 说明含义与 n。
- 颜色：`#RRGGBB`；不给用 Okabe-Ito 默认色板；颜色语义（如对照=蓝、处理=橙）在文件内保持一致。
- 尺寸：`width_mm` 单栏 ~85、双栏 ~170–180；多面板 2 列用 200–210 mm 宽。

## 判定与自查规则（写 spec 前先看）

- **选对图型**：时间/剂量序列 → line（点少可用 scatter+err）；分类比较 → bar/grouped_bar；
  多组分布 → box；矩阵/多时间多基因 → heatmap；堆叠组成 → stacked_bar。不把连续时间当分类柱状图（除非任务要求）。
- **单位和量级**：表头有单位（`Name (unit)`）就写进 `y.unit`，图上轴标签显示 `Name (unit)`；表头没单位
  不要编（在 limitations 写"单位按源表未标注"）。µ/°C 等 Latin-1 字符支持矢量 PDF；不要用 emoji/箭头（会触发位图 PDF）。
- **图例**：多系列必须有 legend（渲染器自动画）；系列过滤后要保留语义名称，不把 "Treated" 改成 "T"。
- **误差线**：只画源表里真实存在的 SD/SEM/CI 列；把含义与 n 写进 subtitle/caption；没有就画点/柱不加误差线。
- **注释/显著性**：只在有统计输出（如 `stats.json`/论文文本）时画，并把来源写进 `annotations[].text` 或
  caption；不要为了让图"完整"编 p 值。`show_values` 可把数值标在柱顶/热图格内，必须与源值一致。
- **标签遮挡**：读自己渲染的 PNG（`render_figure.py` 产物）检查：标题/轴标签/图例/长分类名/数值标签
  是否重叠；必要时加宽画布、减少分类、缩写并在 caption 给全称、调整 `layout.columns`。
- **顺序**：分类顺序按 source 出现顺序或 spec `x.values` 顺序；不要按数值大小偷偷重排（除非任务要求）。
- **编辑保真**：`edit_plan` 只选确定的元素（`data-role`+`data-source`/`id`）；文本替换后若图例变长加
  `{"op":"reflow_legend"}` 防重叠；`edit_report.json` 的 `changed_elements` 应≈操作数，不是整图重写。

## 异常处理

| 情况 | 做法 |
|---|---|
| 表没有数值列/只有汇总文本 | `suggest_spec.py` 会失败；改用手动 spec 或编辑模式；在 limitations 说明 |
| 源值对不上（validate_spec FAIL） | 按报错改 `y`/`row`/`col`/`agg`；绝不改源表或放宽校验 |
| 缺行/缺列/空单元格 | 该点不画（并在 `limitations` 写缺失行/列），或用相邻可用点并明确说明；不补零 |
| 单位不明 | 轴标签写名称；`limitations` 写"源表未标单位"；不擅自换算 |
| Pillow 缺失 | SVG + PDF(vector) 仍生成；PNG 缺失写入 `result.json.limitations`，`status` 仍按实际门禁 |
| 中文字体缺失 | `probe_env.py` 查可用字体；Pillow 用默认字体可能显示方框 → 在 limitations 说明；SVG 交浏览器/期刊端字体渲染 |
| PDF 退化为位图页 | 保持 SVG 可编辑；在 result.limitations 说明原因（CJK/旋转/粗体外的特殊字符）；尽量用 Latin-1 字符避免 |
| 现有 SVG 结构不认识（path 复杂） | 编辑模式只做文本/属性/注释修改 + 简单几何回退；`edit_report.roundtrip_skipped.path` 记录未转换的 path；不重写原图结构 |
| 输出契约字段未知 | `contract_mapping` 记录启发式映射；`result.json` 仍包含每个字段；必要时手工在 spec 加 `figure_id` 对齐字段名 |
| 任务同时要求表和图 | 用 `annotations`/caption 引用统计文件，不重算检验；数值门禁只查图上数据 |

## 输出与完成判据

- `validate_spec.py` → `SPEC VALIDATION PASS`；`finalize.py` → `FINALIZE PASS`（退出码 0）。
- `/app/output`：`<figure_id>.svg`（真实 `<text>`、无 `<image>`、数据图元有 `data-source`/`data-value`）、
  `<figure_id>.png`（非空白，≥300 dpi 默认，尺寸=mm×dpi/25.4）、`<figure_id>.pdf`（`%PDF-` 头；矢量或
  诚实标记的位图回退）、`source_map.json`（每点→单元格/聚合行/值）、`style_config.json`、`figure_manifest.json`、
  `change_log.json`、`audit_report.md`、`result.json`。
- 你已打开 PNG 检查过标签/图例/单位/误差线/面板对齐；图上每个数能在 `source_map.json` 找到来源。
- `result.json` 含 `case_id` + `output_contract` 全部字段且指向存在的文件。

## 参考与模板

- `reference/chart_rules.md`：图型选择、轴/刻度/标签/图例/误差线/注释/色板与投稿样式规则。
- `reference/source_binding.md`：`source` 定位格式、聚合与校验规则、`source_map` 字段、常见报错修法。
- `reference/editing.md`：编辑模式选择器、操作、保真审计、`reflow_legend`、何时回 spec 重渲染。
- `reference/output_contract.md`：输出文件、`result.json`、契约映射、SVG/PNG/PDF 技术说明。
- `templates/chartspec.template.json`、`templates/edit_plan.template.json`。
- `examples/synthetic_case/`（合成输入与示例 spec，非隐藏案例）与 `examples/example_output/`（自检产物片段）。
