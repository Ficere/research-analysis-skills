# 源数据绑定：定位格式、聚合、校验与报错修法

## 1. 定位格式

工作文件：`$W/tables.json`（表索引）+ `$W/tables/<id>.json`（表内容，行号 `__row__`）。

- 表定位键：`(file, sheet)`（CSV/TSV 的 sheet 为 `""`；XLSX 的 sheet 为工作表名；JSON 的表名为
  `"records"` / `"series"` 或路径）。也可用 `source.table_id`（如 `Tdata_xlsx-Sheet1`）。
- 单元格定位：`{"file","sheet","col","row"}`：
  - `col` = 表头原文（如 `"Batch B1"`、`"mean_activity_U_per_mg"`）；也可写 0 基列索引。
  - `row` = 源表原始行号：XLSX 为 Excel 行号；CSV 含表头为第 1 行，数据从 2 开始；JSON 记录从 2 开始。
- 聚合定位：`{"file","sheet","col","rows":[2,3,4],"agg":"mean"}`；支持 `mean/sum/min/max`。
  校验器会重新读这些行的单元格并计算，`plotted value == recomputed` 才通过（相对误差 1e-4）。
- 派生值：`{"derived": true, "formula": "…", "inputs": ["file#sheet!col+r1", …]}`；校验器只检查 formula/inputs
  存在并给 warning，不声称已核对；尽量少用派生值（优先直接用源单元格/聚合）。

## 2. 校验器做什么（validate_spec.py）

1. 结构：case_id、figure_id、panels、chart 类型、series/points、宽度/高度、颜色 hex。
2. 逐点：
   - `y` 必须数值；
   - 有 `source` 且能解析到表/列/行；单元格为数值；`y == cell`（相对 1e-5）；
   - 聚合：`y == recompute(rows, agg)`；行存在且列存在；
   - 缺 source（且非 derived）→ 报错"every plotted value must map to a source cell"。
3. 分类 x：若 `x.values` 存在，每个点 x 必须在其中；同一 series 不能有重复 x（bar/line）；
   series 名称唯一非空（热图/箱线图的 series 名同样唯一）。
4. 轴标签：y.label 或 x.label 为空 → warning；颜色数少于系列数 → warning。
5. 产出 `$W/source_ledger.json`（每点→源标签/文件/行/列/值/是否匹配）与 `$W/spec_validation.json`。

## 3. source_map.json（输出）

```
{
  "figure_id": "...", "mode": "create|edit", "n_marks": 72,
  "marks": [
    {"panel":"A","series":"Batch B1","x":0,"y":48.2,"file":"data.xlsx","sheet":"TimeCourse",
     "col":"Batch B1","row":2,"cell_value":48.2,"match":true,
     "source_label":"data.xlsx#TimeCourse!Batch B1+r2"}
  ],
  "unique_sources": ["data.xlsx#TimeCourse!Batch B1+r2", "…"]
}
```
SVG 数据图元上的 `data-source` 与 `source_label` 对应（聚合点写 `+rows[..]`）；`data-value` 是图上显示值。

## 4. 常见校验报错与修法

| 报错 | 原因 | 修法 |
|---|---|---|
| `plotted 99.9 != source cell 12.4 at file#sheet!col+r2` | 图上 y 与单元格不一致 | 改 `y` 为源值（或改 `row`/`col` 指向正确单元格）；不要改源表 |
| `row 999 not found in file#sheet (rows 2-7)` | 行号是 0 基或表头行 | 用 `__row__`（Excel/CSV 原始行号）；看 `tables/<id>.json` |
| `column 'x' not in file#sheet header` | 列名拼写/空格/换 sheet | 复制 `header` 原文；确认 `sheet` |
| `source table not found: file#` | sheet 不一致或路径带目录 | `source.sheet` 用 XLSX 工作表名；CSV 留 `""` |
| `missing source locator` | 点是手写的/派生 | 补 `source`；或写 `derived:true` + `formula` + `inputs` |
| `plotted ... != recomputed mean ...` | 聚合值算错/行列表不对 | 用 `rows` 列出全部源行；值改为重算结果（保留 6 位小数） |
| `point x='…' not in x.values` | x 标签与 `x.values` 不一致 | 统一字符串（空格/大小写/单位）；或在 `x.values` 补标签 |
| `duplicate x=... in the same series` | 同一类别多条（如多个重复点） | 柱/线：先聚合（mean）或改 `scatter`；或 x 加重复编号区分 |
| `chart '...' not in [...]` | 图型拼写 | 用 `bar/grouped_bar/stacked_bar/line/scatter/heatmap/box` |
| `no panels` | spec 空 | 按 `suggest_spec.py` 草稿补 panels |

## 5. 选表/选行原则

- 只画任务/图题要求的数据；子集时在 spec 顶层加 `"selection": {"rows": [...], "excluded": "...", "reason": "..."}`
  并在 caption 说明（校验器不强制但审计建议保留）；不得删掉不利组来"美化"。
- 多 sheet 工作簿：每个 sheet 一个表 id；面板可来自不同 sheet（`source.file/sheet` 各自标注）。
- 源表有重复测量：用 `agg=mean` 得均值；误差线用源表 SD/SEM 列（另一点 `err` 从同表另一列取值，写进
  subtitle/caption 说明），或画 `box` 展示全部分布。
- 源表是宽表（每列一个系列）：每列建一个 series，行号沿同一 `row`；x 用 `x.values` 或首列值。
- 源表是长表（行=观测）：先按类别聚合成 bar/box，或按 `scatter` 画每个观测；不要把长表每行当新系列。
