# 输出契约、文件与 result.json

## 1. 阶段产物

| 阶段 | 脚本 | 产物 |
|---|---|---|
| 环境 | `probe_env.py` | 标准输出：Python、Pillow、字体、工具、/input 清单 |
| 清点 | `discover_input.py` | `$W/inventory.json`、`$W/inventory.md` |
| 读源 | `read_sources.py` | `$W/tables.json`、`$W/tables/<id>.json`、`$W/figures.json`、`$W/sources.md` |
| 草稿 | `suggest_spec.py` | `$W/chartspec.draft.json`（及首次 `chartspec.json`） |
| 门禁① | `validate_spec.py` | `$W/spec_validation.json`、`$W/source_ledger.json` |
| 渲染 | `render_figure.py` | `$OUT/<figure_id>.svg/.png/.pdf`、`$W/render_manifest.json` |
| 编辑 | `edit_svg.py` | `$OUT/<id>.svg/.png/.pdf`、`$W/edit_report.json` |
| 收尾 | `finalize.py` | 下列 `/app/output` 文件 + `result.json`（最后写） |

## 2. `/app/output` 文件

| 文件 | 内容 |
|---|---|
| `<figure_id>.svg` | 可编辑矢量：真实 `<text>`、字体栈、`data-role`/`data-source`/`data-source-value`/`data-value`；无 `<image>`、不转曲 |
| `<figure_id>.png` | 栅格预览，默认 300 dpi（`style.dpi` 可改），尺寸 = `width_mm × dpi/25.4` |
| `<figure_id>.pdf` | `%PDF-1.4`：拉丁字符+无旋转→矢量+Helvetica/Helvetica-Bold 真实文本；否则嵌入位图页并标 `pdf_text_mode=raster_fallback` |
| `source_map.json` | 每个图元→源单元格/聚合行/重算值/是否匹配；`unique_sources` 列表 |
| `style_config.json` | 调色板、字体栈、光栅字体、尺寸、dpi、格式说明 |
| `figure_manifest.json` | 文件清单、渲染统计（marks、text 数、data attrs、PNG 尺寸/非白比例、PDF 字节/模式）、校验结果、spec sha256 |
| `change_log.json` | 流程步骤、编辑操作、changed_elements、preservation 规则、人工确认项、未解决问题 |
| `audit_report.md` | 门禁结果、检查项、errors/warnings |
| `render_command.md` | 复现命令与依赖 |
| `result.json` | `case_id` + `output_contract` 每个字段（见下） |

编辑模式没有 `source_ledger`：`source_map.json` 的 `marks` 为空，`note` 提示查看 `change_log.json`/`edit_report`。

## 3. result.json

```json
{
  "case_id": "…",
  "status": "ok|partial",
  "mode": "create|edit",
  "figure_id": "figure03",
  "deliverables": {"editable_svg": "figure03.svg", "raster_png": "figure03.png", "pdf": "figure03.pdf",
                   "source_map": "source_map.json", "style_config": "style_config.json",
                   "figure_manifest": "figure_manifest.json", "change_log": "change_log.json",
                   "audit_report": "audit_report.md"},
  "contract_mapping": {"<field>": {"file": "…", "description": "…"}},
  "validation": {"ok": true, "spec_ok": true, "errors": [], "warnings": []},
  "source_marks": 72,
  "limitations": ["…"],
  "run": {"generated_at": "…", "skill": "source-value-chart-authoring", "python": "3.12.x", "files_analyzed": ["…"]},
  "<每个 output_contract 字段>": "相对路径或原样保留"
}
```

契约映射启发式（`contract_mapping` 记录实际选择）：`case_id`→原样；`png/preview/raster`→PNG；
`pdf/print`→PDF；`figure/chart/svg/vector/deliverable/artifact/plot/diagram`→SVG；`source/mapping/provenance`→
`source_map.json`；`style/template/palette`→`style_config.json`；`manifest/inventory`→`figure_manifest.json`；
`change/log/edit`→`change_log.json`；`valid/audit/check/quality`→`audit_report.md`；`script/code/repro`→
`render_command.md`；未知字段→SVG。若任务契约字段名不是这些词，可在 `chartspec.json` 里显式给出
`"figure_id"` 与任务要求的输出文件基名一致，并在 `result.json` 手动检查。

## 4. 门禁（finalize.py）失败点与修法

| 失败点 | 修法 |
|---|---|
| spec validation failed | 按 `validate_spec.py` 报错改 `chartspec.json`（源值/行/列/聚合） |
| SVG has no `<text>` / embeds `<image>` | 不要用转曲/位图导出；用本 Skill 渲染器重出 |
| SVG data-source 缺失 | 用渲染器从 spec 出图（手写 SVG 不会带源绑定） |
| PNG blank | 检查 spec 是否空/尺寸异常；重渲染；Pillow 是否可用 |
| PDF missing/invalid | 重渲染；检查磁盘；看 `render_manifest.pdf_note` |
| `no panels` / 源点缺 source | 补 spec |
| 编辑 op matched 0 | 检查 select 的 data-role/id/data-source 是否与 `figures.json` 清点一致 |
| 编辑丢元素过多 | 检查 remove；`max_removed` 默认 3 |

## 5. 自检

`scripts/selfcheck.py` 生成 3 个合成案例（grouped bar + 误差线；4 面板 line/scatter+err/heatmap/box；
现有 SVG 编辑）+ 4 个负例（错值、缺 source、错行、错列）+ CJK 位图 PDF 回退检查。全部通过时打印
`SELFCHECK RESULT: PASS`；产物在 `work/selfcheck/out_*`（自检工作文件，不随提交包提交二进制）。
