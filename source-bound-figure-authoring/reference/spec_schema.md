# 图稿规格与数据契约

## 1. `work/spec.json`

```json
{
  "figure_id": "figure03",
  "title": "总览标题",
  "subtitle": "可选副标题",
  "canvas": {"width": 1400, "height": 820},
  "diagram_rows": [["E1", "E3"], ["E2", "E4"]],
  "diagram_box": [40, 96, 560, 520],
  "panels": [{"id": "a", "label": "a", "rect": [30, 80, 580, 550], "title": "Mechanism"},
             {"id": "b", "label": "b", "rect": [630, 80, 720, 550], "title": "Expression"}],
  "entities": [
    {"id": "E1", "label": "TF Alpha",
     "source_ref": {"source_id": "S01", "block_id": "S01.B001", "quote": "TF Alpha activates Gene Beta"}}
  ],
  "edges": [
    {"id": "R1", "source": "E1", "target": "E2", "label": "activates", "style": "activate",
     "source_ref": {"source_id": "S01", "block_id": "S01.B001", "quote": "TF Alpha activates Gene Beta"}}
  ],
  "charts": [
    {"id": "C1", "title": "Expression of Gene Beta (TPM)", "type": "bar",
     "unit": "TPM", "y_label": "Expression (TPM)", "x_label": "Condition",
     "panel": [640, 96, 700, 520], "show_values": true, "legend": true,
     "series": [
       {"name": "Gene Beta", "color": "#4C78A8",
        "cells": [
          {"category": "Control", "value": 12.5, "label": "12.5",
           "cell": {"file": "expression.csv", "row": 1, "category_column": "condition", "value_column": "expression_tpm"}},
          {"category": "Treatment", "value": 18.3, "label": "18.3",
           "cell": {"file": "expression.csv", "row": 2, "category_column": "condition", "value_column": "expression_tpm"}}
        ]}
     ],
     "n_note": "n = 3 replicates per condition"}
  ],
  "sources_note": ["Sources: S01 biology_notes.md [S01.B001]; Data: expression.csv rows 1-4"],
  "cite_all_sources": false
}
```

### 字段规则
- `entities[].source_ref` / `edges[].source_ref`：`source_id`、`block_id`（`S01.B003`）、`quote`
  必须逐字出现在该块（规范化空白/引号/连字符后）。`quote` ≥2 字符。
- `edges[]`：`source`/`target` 必须是已定义 entity 的 id；`style` ∈ `arrow|activate|inhibit|dashed`。
- `charts[].series[].cells[]`：`cell` 必须给 `file`（数据表文件名，如 `expression.csv`）、`row`
  （表内数据行号，从 1 起，不含表头）、`category_column`、`value_column`。
  `value` 必须等于源表 `value_column` 的数值（浮点相等，1e-9）；`category` 必须等于
  `category_column` 原文。没有 `category_column` 时仅警告。
- `charts[].type` ∈ `bar|line|dot`；`unit` 或 `y_label` 至少给一个。
- `required_entities`（来自 case）必须在 entities 标签/边标签/图表标题/系列名/类别中出现
  （大小写不敏感）。`cite_all_sources: true` 时要求每个非数据来源至少被一条实体/关系引用。
- 可选：`entities[].x/y/w/h`（绝对坐标，中心点+尺寸）；`entities[].fill/stroke`；
  `legend_items`+`legend_box`；`orientation: landscape|portrait`（默认画布 1400×900/900×1200）。

## 2. 来源与数据表（只读输入，由 `read_sources.py` 抽取）

- `sources.json`：`sources[{source_id, path, kind, sha256, method, status, blocks[{block_id, locator, text}]}]`
- `data_tables.json`：`tables[{table_id, path, kind, columns, rows[{row, cells{col: raw}}]}]`
- 行号 `row` 为数据行序号（表头之后第 1 行 = 1）；单元格 `raw` 保持原样字符串。

## 3. `work/edit_plan.json`（编辑模式）

```json
{"edits": [
  {"op": "replace_text", "target": {"id": "chart-title-C1"}, "new": "新标题", "reason": "..."},
  {"op": "replace_text", "target": {"text": "旧文本"}, "new": "新文本", "reason": "..."},
  {"op": "set_attr", "target": {"id": "node-E1"}, "attr": "fill", "value": "#FFF3D6", "reason": "..."},
  {"op": "move", "target": {"id": "label-x"}, "dx": 10, "dy": -4, "reason": "..."},
  {"op": "add_text", "target": {"layer": "layer-labels"}, "x": 660, "y": 668, "text": "注释",
   "id": "ann-1", "size": 11, "fill": "#111111",
   "source_ref": {"source_id": "S01", "block_id": "S01.B001"}, "reason": "..."}
]}
```

## 4. 输出文件

| 文件 | 内容 |
|---|---|
| `<figure>.svg` | 可编辑源文件：分层 `<g id="layer-...">`、真实 `<text>`、无 `<image>`；实体/边/数据标记带 `data-source`（`S01:B001` 或 `file#row=N,column=col`），数据标记另带 `data-value`、`data-numeric`、`data-category`、`data-series` |
| `<figure>.png` | 光栅预览（IHDR 真实尺寸；`svg_raster` 级联，最终 Pillow 内置光栅器） |
| `<figure>.pdf` | 嵌入渲染页的 PDF（Pillow） |
| `provenance.json` | `entries[{kind: entity|edge|data_mark, id, label, source / cell, source_key}]` + counts |
| `figure_manifest.json` | files{svg,png,pdf: path/bytes/sha256/…}、sources、data_tables、entities、edges、charts、exports_checks、edit |
| `change_log.json` | 创建模式：`{mode: "create", edits: [], preserved: {ok: true, ...}}`；编辑模式：`{edits:[{op,target,before,after,status,reason}], preserved:{...}}` |
| `audit_report.md` | 交付文件、每个实体/关系/数据点的来源、编辑记录、校验、局限 |
| `validation.json` | 图稿门禁的 checks/errors/warnings/stats |
| `result.json` | `case_id`、`status`、`summary`、`outputs`、`figure`、`entities`/`edges`/`charts`、`provenance`、`validation`、`limitations`、契约字段 |

## 5. 命名与契约映射

- 渲染与校验都从 `case_info.contract_fields` 的候选文件名中按扩展名取 `.svg/.png/.pdf`；
  无候选时用 `<figure_id>.svg|png|pdf`。
- `finalize.py` 把其他契约字段按语义映射到 `figure_manifest.json`/`audit_report.md`/
  `change_log.json`/`provenance.json`/`validation.json`/`result.json`，并在 `result.json` 顶层
  回填每个契约字段（相对文件名）；若契约给了不同文件名会自动复制到该名。
