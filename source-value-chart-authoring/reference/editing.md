# 编辑已有图稿（source-preserving edit）

当任务要求"改这张图"（改标签/单位/配色/标题/注释/图例名称，保持其余内容与源数据不变）时使用编辑模式。
需要改**数值或几何**（柱高/点位置/热图值）时：回到 `chartspec.json` 改对应点的 `y`/`source`，重新
`validate_spec.py` + `render_figure.py`（数据改动必须过源数据门禁）；如果任务要求"在现有 SVG 上改数且
不能重画布局"，说明限制并把正确源值写进 caption/change_log，或对简单 rect 用 `set_attr` 改 `height`/`y`
（需自行保持坐标轴比例，校验器不核对几何）。

## 1. 选择器

`select` 是属性 KV 匹配（全部相等才选中）：

| 选择 | 含义 |
|---|---|
| `{"id": "title"}` | 元素 id |
| `{"data-role": "legend-label"}` | 角色（见下） |
| `{"data-role": "data-bar", "data-source": "file#sheet!col+r2"}` | 精确到数据图元 |
| `{"tag": "text", "data-role": "tick-label"}` | 标签 + 属性 |
| 省略 `select` | 仅 `replace_text` 支持全图替换；其它 op 需给 select |

本 Skill 渲染出的角色：`title`、`subtitle`、`label`、`axis`、`grid`、`tick`、`tick-label`、`axis-label-x`、
`axis-label-y`、`panel-label`、`panel-title`、`legend-swatch`、`legend-label`、`data-bar`、`data-point`、
`data-line`、`data-cell`、`data-box`、`box-median`、`box-whisker`、`outlier`、`error-bar`、`annotation`、
`value-label`、`colorbar`、`colorbar-tick`、`caption`。

## 2. 操作

| op | 字段 | 说明 |
|---|---|---|
| `replace_text` | `old`,`new`,`select?`,`all?` | 把选中/全图 `<text>` 中的 old 替换为 new；默认只替第一个 |
| `set_text` | `select`,`text` | 整体替换选中 `<text>` 的内容 |
| `set_attr` | `select`,`attrs` | 改属性（fill/stroke/font-size/font-weight/text-anchor…） |
| `remove` | `select` | 删除选中元素（慎用；`changed_elements` 会增大） |
| `add_text` | `x`,`y`,`text`,`size?`,`fill?`,`role?` | 在根层加一条注释（data-role=edit-note） |
| `reflow_legend` | （无） | 文本变长后重新排图例：按行聚类，右移 swatch/label 避免重叠 |

## 3. 保真规则与审计

- `apply_edit_plan` 记录 `elements_before/after`、`changed_elements`、`changed_indices`、`operations[]`（每个
  op 的 matched 数）。未选中的元素必须字节不变；`edit_svg.py` 对 `matched==0` 的 op 直接判错。
- 编辑后：`inventory` 检查无 `<image>`、有 `<text>`；`roundtrip` 把 SVG 重新解析为图元并用同一管线出
  PNG/PDF（`roundtrip_skipped.path` 记录不认识的原生 path 数；复杂 path 不会被重画，只保留在 SVG 中）。
- `edit_report.json` 同时给 `png/pdf` 尺寸、`pdf_text_mode`、源图/输出 sha256。
- `finalize.py` 在编辑模式（存在 `edit_plan.json` 且 `chartspec.json` 不存在，或 spec 里 `"mode":"edit"`）
  复用 `edit_report.json`，输出 `result.mode="edit"`、`figure_manifest.edit`、`change_log.edit_operations`。

## 4. 图例变长：先替换再 reflow

```json
{"operations": [
  {"op": "replace_text", "old": "Control", "new": "Vehicle control", "all": true},
  {"op": "reflow_legend"},
  {"op": "add_text", "x": 410, "y": 22, "text": "Edited: labels + one bar colour", "size": 8}
]}
```
`reflow_legend` 把同一行（y 相差 ≤10）的 swatch/label 按 x 排序，依次保证 `next.x >= prev_right_edge`；
`right_edge` 用文本宽度估计（Helvetica 近似），够用但长标签+窄画布时仍要目检 PNG。

## 5. 常见编辑场景

| 场景 | 做法 |
|---|---|
| 改标题/副标题 | `{"op":"set_text","select":{"data-role":"title"},"text":"…"}`；或 replace_text |
| 把 Control 改成 Vehicle | `replace_text` + `reflow_legend`；`set_text` 按 series 不行（文本无 series 属性）时用 replace_text 全图 |
| 统一配色 | 对 `{"data-role":"data-bar","data-source":"…"}` `set_attr fill`；或全 series 用 replace_text 不适用——用 `reflow_legend` 不涉及色；可用 `{"op":"set_attr","select":{"data-role":"legend-swatch","fill":"#D55E00"},"attrs":{"fill":"#0072B2"}}`（只匹配第一个 swatch） |
| 改单位/轴标签 | `set_text` 选 `{"data-role":"axis-label-y"}`；同时检查源表单位是否支持新写法 |
| 删除注释 | `remove` 选 `{"data-role":"annotation"}`（会删所有 annotation，谨慎） |
| 加免责/修订说明 | `add_text`，放空白处（右上/图注上方），不进数据区 |
| 数据值改了 | 回 `chartspec.json`（`y`+`source` 校验）重渲染；不要只手改 SVG 数字 |

## 6. 编辑模式输出

`<output_id>.svg`（编辑后的可编辑矢量）、`<output_id>.png`、`<output_id>.pdf`、`source_map.json`（编辑模式
marks 为空，note 说明"编辑模式：检查 change_log/edit_report"）、`style_config.json`、`figure_manifest.json`、
`change_log.json`、`audit_report.md`、`result.json`（`mode=edit`）。
