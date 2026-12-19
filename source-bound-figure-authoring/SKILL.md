---
name: scientific-figure-source-bound
description: 从给定科研材料生成或编辑"来源绑定"的科研图稿：先抽取来源原文块与数据单元格表，写一份 grounding 图稿规格（每个实体/关系带逐字引文，每个图表值绑定到源表单元格），再确定性渲染为可编辑分层 SVG（真实 <text>、data-source/data-value、无位图）+ PNG 预览 + PDF，同时产出 provenance/figure_manifest/change_log/audit_report/result.json；支持对现有 SVG 做保留源文件的局部编辑（只改指定元素，其余元素逐元素校验未变）。适用于「根据这些生物/实验来源画 figure03 总览图/机制图/流程图/数据图」「用这张表画柱状图/折线图」「给图里每个元素标来源」「改这张 SVG 的标签/颜色/注释但保留其余元素」「交可编辑 SVG+PNG+PDF」等请求（scientific overview figure, mechanism diagram, source-bound chart, editable SVG+PNG+PDF, source-preserving SVG edit, provenance manifest）。
---

# 来源绑定科研图稿：生成图稿，也保留可编辑来源

科研图最贵的错误是"画得像但不准、说不清来源、改一个标签却把别的元素动了"。本 Skill 用
**两份单一事实源**驱动整张图：

1. `work/spec.json` —— 图的科学内容：实体/关系（每个带 `source_ref` 逐字引文）+ 图表数据
   （每个点绑定 `file#row,column` 单元格）；必需实体与画布/面板布局也在这里。
2. `work/edit_plan.json`（编辑模式）—— 对现有 SVG 的**局部**修改清单（改哪个 id/text、改成
   什么、为什么），其余元素必须原样保留。

输入来源/数据表由脚本先抽成可定位的文本块（`S01.B003`）与单元格表（`T01` row/column），规格
校验门禁通过后才渲染成 **可编辑 SVG + PNG + PDF**。

## 何时使用

- 「根据来源材料画/重画 figure03 总览图、机制图、流程图」「把这张 CSV 画成柱状/折线/点图」
  「多面板图：机制图 + 表达量图」「给每个实体、箭头、数据点标来源」「交可编辑 SVG + PNG + PDF
  + manifest」「改现有 SVG 的文字/配色/注释，保留其它元素和源数据」。
- 输入：`/input/case.json` + `/input/task.md` + 材料（PDF/DOCX/TXT/MD 来源；CSV/TSV/JSON 数据；
  编辑模式还有现有 `.svg` 与编辑要求）。
- 输出：`/app/output/` 下 `<figure>.svg`（可编辑源文件）+ `<figure>.png` + `<figure>.pdf` +
  `provenance.json`、`figure_manifest.json`、`change_log.json`、`audit_report.md`、
  `validation.json`、`result.json`，以及 `output_contract` 要求的文件。

**不适用**：从无到有的艺术插画/生图模型风格图；没有数据却要求画统计量；编造来源里没有的
实体/关系/数值；只交位图；把文字转成路径（不可编辑）。

## 不变量（任何一步都不能破）

1. **科学内容只来自输入**：实体、关系、图表值来自来源原文块与数据表单元格；不新增/删减
   来源里没有的关系，不改数值，不编造引文。
2. **引文逐字**：每个实体/关系的 `source_ref` 给 `block_id`+`quote`，`quote` 必须能在该块
   原文中逐字找到（空白/引号/连字符规范化后）。
3. **数值逐格**：每个图表数据点 `{category, value, cell:{file,row,category_column,value_column}}`
   的 `value` 必须等于源表该行该列的数值，`category` 必须等于该行类别列原文；
   `validate_spec.py` 逐点回读源表。
4. **可编辑源文件**：SVG 用真实 `<text>`（不转曲）、分层 `<g id="layer-...">`、无 `<image>`；
   每个实体/关系/数据标记带 `data-source`（数据标记另带 `data-value`）。
5. **三种导出真实**：PNG 是真 PNG（非空尺寸合理）；PDF 是真 PDF（嵌入渲染页）；SVG 是主交付。
6. **边界与未知**：材料没有的字段/实体写进 `audit_report.md` 的局限与 `result.json.limitations`，
   不补造；抽不出文本的来源列入未引用/不可用说明。
7. **编辑保留源**：`edit_svg.py` 只改 edit_plan 指定的元素；其余元素逐元素规范化对比必须一致
   （`edit_report.json.ok`）；目标找不到就失败退出，不静默改别的元素。
8. **诚实交付**：spec/validation 未过时 `result.json.status=partial` 并写明错误；先落盘已完成
   部分再改进；不得把未通过写成通过。

## 运行契约

- 输入 `/input/case.json`、`/input/task.md`、材料；输出 `/app/output`；工作目录 `/app/work`；
  Skill 目录 `/skills/weekly-skill`。
- `result.json` 必须含 `case_id` 与 `output_contract` 的每个字段（值为相对文件名）。
- 预算 64 请求 / 900 秒 / 16384 tokens。脚本仅标准库；**PNG 光栅化与 PDF 需要 Pillow**
  （`svg_raster.py` 优先 cairosvg/rsvg-convert/resvg/inkscape/ImageMagick，均无则用内置 Pillow
  光栅器；`probe_env.py` 报告可用路线）。PNG/PDF 是平台运行时的产物，提交包内不放二进制。

## 工作流（按顺序；可复制命令）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境探测

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
```

记下 `primary_route` 与 CJK 字体。若 `none (SVG only; install Pillow or rsvg-convert)`：仍可产出
SVG 与 JSON；PNG/PDF 需换带 Pillow 的解释器（例如打包 Python）或在限制中说明。

### Step 1 — 读题与契约

```bash
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

读 `$W/case_info.json`：`case_id`、`workorder`、`required_entities`、`edit_mode`/`edit_requests`/
`existing_figure`、`contract_fields`；**完整读 `task.md` 与 `case.json`**（图形对象、必需实体、
是否编辑现有图、交付格式以题面为准）。

### Step 2 — 抽取来源与数据表

```bash
python3 "$SKILL/scripts/read_sources.py" --input "$I" --work "$W"
```

读 `$W/sources.txt`（`S01.B001` 块 + 原文，按 block 引用）与 `$W/tables.txt`（`T01` 行/列，
单元格原文）。先确认：每个主来源都被读到、所需数值都在表里、缺失字段要写进限制。

### Step 3 — 写图稿规格 `spec.json`（grounding 单一事实源）

模板见 `templates/spec.template.json`，schema 见 `reference/spec_schema.md`。至少：

- `figure_id`（如 `figure03`）、`title`/`subtitle`、`canvas`（或 `orientation`）
- `entities`：`{id, label, source_ref:{source_id, block_id, quote}}`（+可选 `x/y`、`fill/stroke`）
  —— 必须覆盖 case 要求的 `required_entities`（标签逐字）
- `edges`：`{id, source, target, label, style: arrow|activate|inhibit|dashed, source_ref:{...}}`
- `diagram_rows`（节点分行，便于布局）与 `diagram_box`、`panels`（可选）
- `charts`：`{id, title, type: bar|line|dot, unit, y_label, x_label, panel:[x,y,w,h],
  series:[{name, color, cells:[{category, value, label, cell:{file,row,category_column,value_column}}]}]}`
  —— 每个数据点都要显式列出并用 `cell` 绑定到源表；`value` 等于源单元格数值、`category`
  等于类别列原文。
- `sources_note`（底部来源说明，可选；否则自动生成）

### Step 4 — 规格门禁（先校验，再渲染）

```bash
python3 "$SKILL/scripts/validate_spec.py" --work "$W"
# 必须 RESULT: PASS；按 ERROR 修 spec.json 后重跑，不改检查
```

检查：title、实体/关系 id 唯一、端点存在、引文逐字、chart 单元格存在且值/类别逐格一致、
单元/轴标签、required_entities 覆盖、未引用来源提示。

### Step 5 — 渲染 SVG + PNG + PDF

```bash
python3 "$SKILL/scripts/render_figure.py" --work "$W" --output "$O" --scale 2
```

产出（按契约候选文件名）：`<figure>.svg`（分层组：`layer-background/panels/diagram-edges/
diagram-nodes/chart-axes/chart-data/labels/legend/sources`；真实 `<text>`；实体/边/数据标记带
`data-source`、数据标记带 `data-value`）、`<figure>.png`（`svg_raster` 级联）、`<figure>.pdf`
（嵌入 PNG）、`provenance.json`（实体/关系引文+数据单元格）、`work/render_report.json`、
`work/svg_inventory.json`。

### Step 6 — 图稿门禁

```bash
python3 "$SKILL/scripts/validate_figure.py" --input "$I" --work "$W" --output "$O"
```

检查：SVG 合法/有尺寸/可编辑文本≥/分层/无 `<image>`/id 唯一/实体标签与 `required_entities`
在文本中/每个数据点有匹配 `data-value`+`data-source` 标记/PNG 真且尺寸合理/PDF 真/
provenance 与来源引文和单元格逐条核对/保存后 manifest 与 result 契约字段（首次运行会提示
`MANIFEST_NOT_YET`/`RESULT_NOT_YET`，属正常）。

### Step 7 — 组装交付

```bash
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

写 `figure_manifest.json`（三格式 sha256/尺寸/文本数/图层/实体/边/图表/导出检查）、
`audit_report.md`（每个实体/关系/数据点的来源与编辑记录）、`result.json`（case_id、status、
summary、outputs、figure、entities/edges/charts、provenance、validation、契约字段）。
若契约给了不同文件名（如 `figure03_final.svg`），会自动复制到契约名。

### Step 8 — 最终复核

```bash
python3 "$SKILL/scripts/validate_figure.py" --input "$I" --work "$W" --output "$O"
```

必须 `RESULT: PASS`。时间不够时：保留已通过的 SVG + 已核验 JSON，在 `result.json`/`audit_report`
写明未生成 PNG/PDF 或未通过项（`status=partial`）。

## 编辑现有 SVG（source-preserving edit，若 case 要求）

当 `case_info.edit_mode=true`（case 有 `edit_requests`/`existing_figure` 或 task 要求保留源文件
修改）时，**不要重画整张图**；用编辑流水线：

1. 读现有 SVG（`$I/<existing_figure>` 或契约 svg 文件）。用 `svg_inventory.py` 或直接 grep 查看
   可编辑元素的 `id` 与文本（例：`grep -o 'id="[^"]*"' file.svg`）。
2. 把每个编辑请求翻译成 `work/edit_plan.json`：
   ```json
   {"edits": [
     {"op": "replace_text", "target": {"id": "chart-title-C1"}, "new": "新标题", "reason": "..."},
     {"op": "replace_text", "target": {"text": "旧文本"}, "new": "新文本", "reason": "..."},
     {"op": "set_attr", "target": {"id": "node-E1"}, "attr": "fill", "value": "#FFF3D6", "reason": "..."},
     {"op": "move", "target": {"id": "label-x"}, "dx": 10, "dy": -4, "reason": "..."},
     {"op": "add_text", "target": {"layer": "layer-labels"}, "x": 660, "y": 668,
      "text": "注释", "id": "ann-1", "size": 11,
      "source_ref": {"source_id": "S01", "block_id": "S01.B001"}, "reason": "..."}
   ]}
   ```
   只列题目要求的改动；不要顺手改其它元素/数据。
3. 应用并执行保留性校验：
   ```bash
   python3 "$SKILL/scripts/edit_svg.py" --input-svg "$I/<existing>.svg" --edit-plan "$W/edit_plan.json" \
       --output-svg "$O/<figure>.svg" --log "$O/change_log.json" --work "$W"
   # 必须 RESULT: PASS；target not found 就修正 target（不存在的 id/文本）
   ```
   `edit_report.json` 记录原始元素数、改动数、`preserved_missing=[]` 表示其它元素未变。
4. 渲染导出（此时没有 spec.json 或 spec 仅说明编辑请求均可）：
   ```bash
   python3 "$SKILL/scripts/svg_raster.py" --svg "$O/<figure>.svg" --png "$O/<figure>.png" --scale 2
   python3 "$SKILL/scripts/png_to_pdf.py" --png "$O/<figure>.png" --pdf "$O/<figure>.pdf"
   ```
5. 复核 + 组装：`validate_figure.py`（编辑模式下会检查 change_log 记录已应用、保留性 ok、png/pdf
   真；若题面要求编辑后 provenance，请把未改元素与新增元素的来源写入 `provenance.json`）→
   `finalize.py`（`mode=edit`，manifest 的 edit 字段引用 change_log）→ 再次 `validate_figure.py`。
6. 编辑后原图的科学内容/数据值不得改（除非题目明确要求改）；新增注释若不是来源里的事实，
   在 `reason`/audit 中标为说明文字。

## 异常处理

| 情况 | 处置 |
|---|---|
| 来源是扫描件/抽取为空 | `read_sources` 标 `status=empty`；在 audit/limitations 写明未使用；不得凭标签猜内容 |
| 缺失数据列/单元格 | 不画该点/或只画有出处的点并列为限制；不得补造数值 |
| 无法找到 required entity 的原文 | 把它写进 `spec` 的 unknown/gap 说明并在 audit 标「来源未支持」，不要伪造引文 |
| 数值与源表不一致 | `validate_spec` 会拒绝；回到 `tables.txt` 取正确行/列 |
| PNG/PDF 光栅化失败（无 Pillow 且无外部位图） | 保留 SVG + JSON；尝试打包 Python（有 Pillow）；在限制与 `status=partial` 中写明 |
| 编辑 target 找不到 | `edit_svg` 失败退出；核对 id/文本（大小写/空格）后重写 edit_plan |
| 编辑动了非目标元素 | `preserved_missing` 非空 → 检查 edit_plan 是否误选了目标；不要绕过检查 |
| 契约字段名未知 | `read_case` 按候选文件名/语义映射；仍未知就按 svg/png/pdf/manifest 默认并回填字段 |
| 预算将尽 | 先保存已 PASS 的 SVG/JSON；在 result/audit 写清未完成项（不接受假完成） |

## 限制

- 科学判断（机制是否成立、箭头该激活还是抑制）由来源引文支撑、留给人工/LLM 评审；本 Skill
  保证每个图元可回到原文/单元格、数值不被改动。
- PNG 在内置 Pillow 光栅器下是**近似渲染**（不支持 clipPath/滤镜/旋转文字/复杂排版）；
  优先 cairosvg/rsvg-convert/inkscape/resvg；PDF 嵌入该 PNG，不是矢量 PDF。
- SVG 仅使用 `rect/line/circle/polyline/polygon/text/g` 等可编辑元素；不使用位图、外链资源。
- 不支持从图片/曲线反推数据；不画统计检验/显著性（除非题面给了已算好的值并要求画出）。
- 图表类型限 bar/line/dot；复杂热图/箱线图需扩展脚本。

## 本地自检

```bash
python3 scripts/selfcheck.py --work /tmp/fig-selfcheck
# → RESULT: PASS (35/35 checks)
```

合成案例（自造，非正式）：2 个文本来源（机制关系原文 + 样本量说明）+ 1 个 CSV（4 行表达量）+
一个 draft SVG；自检断言：spec 引文/单元格/必需实体门禁 PASS；SVG 有可编辑 `<text>`、分层组、
无 `<image>`、实体标签、`data-value`/`data-source` 标记；PNG/PDF 真实；provenance 10 条逐条
核对；manifest/audit/result 契约字段齐全；编辑模式 3 个改动（改标题/改填充/加注释）保留性
`preserved_missing=[]` 且其它文本保留；负例（缺必需实体、伪造引文、数值与源表不符、单元格行
不存在、重复 id、缺 PNG、只有位图的 SVG、result 缺契约字段、实体标签丢失、编辑目标不存在）
均被门禁拒绝。
