# SUBMISSION — 科研绘图：生成图稿，也保留可编辑来源

## 好任务

**真实问题**：科研图稿常见失败不是"画不出来"，而是：示意图里的实体/箭头没有来源、把"激活"
画成"抑制"或凭印象加关系；数据图的柱子高度与源表对不上、单位/图例错配；交出来的是位图或文字
转曲的 SVG，后续改不动；改标签时顺手动了别的元素或数据；说不清某个图元来自论文哪一段、哪个
表格单元格。本 Skill 面向**给定来源材料（生物/实验原文）+ 真实数据表**的图稿任务（如
scientific_overview / figure03 总览图：机制示意图 + 表达量图；以及"保留源文件"的 SVG 局部
编辑），交付**可编辑 SVG + PNG + PDF + 可追溯的 provenance/manifest**。

**为什么值得做**：图稿要进论文/汇报/返修，必须满足三点：科学含义准确且可回到来源原文；图上每个
数值能回到源数据单元格；源文件可继续编辑且局部修改不破坏其它元素。平台在 3 个固定案例上对比
基础 Agent 与加载 Skill 的 Agent（3 次重复），评测实际效果、使用增益、创新、体验与生态；本
Skill 把"抽取来源块/单元格表 → grounding spec → 规格门禁 → 确定性渲染三格式 → 图稿门禁 →
manifest/audit/result → 保留性编辑"固化为可复跑流程。

**边界**：不做科学判断的最终裁定（机制是否成立由来源引文支撑并留给人工/LLM 评审）；不编造
来源里没有的实体/关系/数值；不把位图/转曲文字当源文件；不做生图模型风格图；图表限 bar/line/dot。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、不变量、运行契约、
Step 0–8 可复制命令、编辑模式流程、异常表、限制、自检）。

**文件清单**（文本文件，无二进制；≤50 文件/≤500KB 单文件/≤2MB）：

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 主流程（创建 + 编辑）、不变量、异常处理、限制 |
| `scripts/probe_env.py` | 探测渲染路线（cairosvg/rsvg/inkscape/resvg/ImageMagick/内置 Pillow）与字体 |
| `scripts/read_case.py` | 解析 case.json/task.md：case_id、workorder、required_entities、edit_mode/edit_requests/existing_figure、output_contract→候选文件名、数据/来源清单 |
| `scripts/read_sources.py` | 来源→可定位文本块（PDF/DOCX/TXT/MD，`S01.B003`）；CSV/TSV/记录型 JSON→单元格表（`T01` row/col 原文） |
| `scripts/validate_spec.py` | 规格硬门禁：实体/关系引文逐字、图表值/类别逐格回读源表、required_entities 覆盖、边端点/样式/单位、未引用来源提示 |
| `scripts/render_figure.py` | 确定性渲染：分层 SVG（真实 `<text>`、data-source、data-value、无位图）→ PNG（svg_raster 级联）→ PDF（嵌入渲染页）→ provenance/svg_inventory |
| `scripts/validate_figure.py` | 只读门禁：SVG 合法/可编辑文本/分层/无 `<image>`/id 唯一/实体标签/数据标记逐点匹配；PNG/PDF 真实；provenance 逐条回查；编辑 change_log+保留性；manifest/result 契约字段 |
| `scripts/edit_svg.py` | 保留源文件的编辑：replace_text/set_attr/add_text/move；只改目标元素，逐元素规范化对比其它元素未变；失败退出 |
| `scripts/svg_inventory.py` | 列出已有 SVG 的 id/文本/图层/标签，辅助写 edit_plan |
| `scripts/png_to_pdf.py` | PNG→PDF（Pillow） |
| `scripts/finalize.py` | `figure_manifest.json`（三格式 sha256/尺寸/文本/图层/实体/边/图表/导出检查）、`audit_report.md`、`result.json`、契约别名 |
| `scripts/figlib.py` | SVG 场景构建（分层、文本/矩形/线/圆/折线、箭头/T-bar 抑制、自动分层布局、bar/line/dot 图表、坐标轴/刻度/图例/数值标签/来源注记）、PNG→PDF、IHDR 读取 |
| `scripts/svg_model.py` / `svg_raster.py` | 团队已跑通的 SVG 解析与光栅化模块（复用参考模板） |
| `scripts/mllib_fig.py` | 哈希/JSON/文本规范化/引文匹配/PDF/DOCX/文本抽取/分块 |
| `scripts/selfcheck.py` | 合成案例端到端自检（36 项，含编辑与负例） |
| `reference/spec_schema.md` / `edit_and_preservation.md` / `quality_checklist.md` | 规格/输出契约、编辑与保留规则、交付清单 |
| `templates/*.json` | spec 与 edit_plan 模板 |
| `examples/` | 合成输入、示例输出（SVG/JSON/MD）与编辑示例（明确标注示例，非正式答案） |

**关键设计**：

1. **单一事实源 `spec.json`**：实体/关系=来源原文块+逐字 quote；图表每个点=
   `{file,row,category_column,value_column}` 单元格。`validate_spec.py` 在渲染前逐条回读原文/
   源表；数值或类别不符、伪造引文、缺必需实体直接拒绝。
2. **可编辑 SVG**：真实 `<text>`、分层 `<g id="layer-...">`（background/panels/diagram-edges/
   diagram-nodes/chart-axes/chart-data/labels/legend/sources）、无 `<image>`；每个实体/关系
   带 `data-source`（`S01:B001`），每个数据标记带 `data-value`、`data-numeric`、`data-source`
   （`file#row=N,column=col`），高于/低于/抑制关系分别用箭头/激活色/T-bar 表达。
3. **数值不失真**：柱/点由源表数值直接映射（bar 从 0 起），并同时写 `data-value` 原文值与
   `data-numeric`；`validate_figure.py` 逐点核对 SVG 中的 `data-value` 与源单元格一致。
4. **三格式导出**：SVG（主交付）+ PNG（`svg_raster`：cairosvg→rsvg/resvg/inkscape/ImageMagick→
   内置 Pillow 光栅器）+ PDF（嵌入渲染页）；`figure_manifest.json` 记录 sha256/尺寸/文本数/图层/
   导出检查；`validate_figure.py` 验证 PNG/PDF 魔数与尺寸。
5. **保留源文件的编辑**：`edit_svg.py` 支持 replace_text/set_attr/add_text/move；只改目标元素；
   通过逐元素规范化 canonical 比较证明其余元素未变（`edit_report.json.ok`、`preserved_missing=[]`），
   目标找不到即失败退出；`change_log.json` 记录 before/after/reason。
6. **来源与修改记录**：`provenance.json`（实体/关系引文+数据单元格）、`audit_report.md`（每个
   实体/关系/数据点来源、编辑记录、校验、局限）、`change_log.json`（创建记录/编辑记录）、
   `result.json`（case_id/status/summary/entity/edge/chart/outputs/validation/契约字段）。
7. **诚实**：spec/图稿校验未过 → `status=partial` 并列错误；缺 PNG/PDF 或缺来源时写入限制；
   不预置答案；示例明确标注为合成示例。

**最小调用**（创建；合成示例见 `examples/`）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/read_sources.py" --input "$I" --work "$W"
# 读 sources.txt/tables.txt → 写 work/spec.json（实体/关系引文 + 图表单元格）
python3 "$SKILL/scripts/validate_spec.py" --work "$W"
python3 "$SKILL/scripts/render_figure.py" --work "$W" --output "$O" --scale 2
python3 "$SKILL/scripts/validate_figure.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_figure.py" --input "$I" --work "$W" --output "$O"
```

**编辑模式**（保留源文件修改现有 SVG）：

```bash
python3 "$SKILL/scripts/svg_inventory.py" --svg "$I/existing.svg" --out "$W/input_inventory.json"
# 读清单 → 写 work/edit_plan.json（只列题目要求的编辑）
python3 "$SKILL/scripts/edit_svg.py" --input-svg "$I/existing.svg" --edit-plan "$W/edit_plan.json" \
    --output-svg "$O/<figure>.svg" --log "$O/change_log.json" --work "$W"
python3 "$SKILL/scripts/svg_raster.py" --svg "$O/<figure>.svg" --png "$O/<figure>.png" --scale 2
python3 "$SKILL/scripts/png_to_pdf.py" --png "$O/<figure>.png" --pdf "$O/<figure>.pdf"
python3 "$SKILL/scripts/validate_figure.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

**适用条件**：输入含可读来源文本与（或）数据表，要求交付图稿（SVG+PNG+PDF）与来源记录；
编辑模式要求现有 SVG 有可定位的 id/文本。PNG/PDF 需要 Pillow（或外部光栅器）；无 Pillow 时
仍交付 SVG+JSON 并在限制中说明。若题面要求复杂图型（热图/箱线图/地图）或精确出版级排版，需按
`figlib.py` 扩展绘制函数或改用专用绘图工具——但 provenance/校验门禁仍适用。

## 好效果

**本地真实执行证据**（合成自备案例 `SELF-FIG-01`，**不涉及任何隐藏/正式案例**；使用带
Pillow 12.3.0 的打包 Python 3.12）：

```bash
cd <skill-dir>
/path/to/python-with-PIL scripts/selfcheck.py --work /tmp/fig-selfcheck
# → RESULT: PASS (36/36 checks)
```

合成输入：`task.md`、`case.json`（scientific_overview、4 个 required_entities、契约含
figure_svg/png/pdf/manifest/audit_report/change_log）、`biology_notes.md`（"TF Alpha activates
Gene Beta…；Protein Gamma inhibits Pathway Delta…"）、`evidence.txt`（n=3 说明）、
`expression.csv`（Control/Treatment × Gene Beta/Protein Gamma 的 TPM 值，4 行）、
`draft_figure.svg`（编辑示例）。自检覆盖：

- **规格门禁**：4 实体 + 2 关系（activate/inhibit）+ 1 个 bar 图（2 系列 × 2 类别 = 4 点，
  逐格绑定 CSV 行/列）通过；`validate_spec.py` RESULT PASS。
- **渲染**：`figure03.svg`（分层组 + 真实 `<text>` + `data-source`；无 `<image>`；`data-value="12.5"`
  与 `data-source="expression.csv#row=1,column=expression_tpm"` 等标记齐全）；`figure03.png`
  真 PNG（IHDR）；`figure03.pdf` 真 PDF；`provenance.json` 10 条（4+2+4）。
- **图稿门禁**：`validate_figure.py` 首次（finalize 前）PASS 仅带 manifest/result 未生成
  warning；finalize 后再次 PASS；`result.json` 含 case_id、status=ok 与全部契约字段；
  `figure_manifest.json` 三格式 sha256/尺寸/文本数/图层/实体/边/图表/导出检查齐全；
  `audit_report.md` 含每个实体/关系/数据点来源与数据行。
- **编辑模式**：对 `figure03.svg` 应用 3 个编辑（改图表标题文本、改 `node-E1` 填充色、加一条
  样本量注释）→ `change_log.json` 3 条 applied；`edit_report.json.ok=true`、
  `preserved_missing=[]`；其它文本（TF Alpha、Pathway Delta 等）保留，新增 `ann-1` 出现。
- **负例（均被门禁拒绝）**：缺 required entity（REQUIRED_ENTITIES）、伪造引文（REF_QUOTE）、
  图表值与源表不符（CELL_VALUE_MATCH）、单元格行不存在（CELL_ROW）、重复 entity id
  （ENTITY_ID_UNIQUE）、缺 PNG（PNG_REAL）、只有位图的 SVG（SVG_NO_RASTER_IMAGE/
  SVG_EDITABLE_TEXT）、result 缺契约字段（RESULT_FIELD_figure_svg）、实体标签丢失
  （SVG_ENTITY_LABEL_E4）、编辑目标不存在（退出码 1，不写输出）。
- **确定性**：同 spec 重跑渲染结果一致（除时间戳）；SVG 由纯 Python 字符串构建，不依赖随机。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——由平台在固定案例 × 3 次重复产生；
- 隐藏案例的来源/数据形态未知：`spec.json` 由 Agent 读来源后写；映射错会被 `validate_spec.py`
  拒绝（引文/单元格），但布局/美观/科学判断仍需 Agent 与评审；
- PNG 在无 cairosvg/rsvg 时由内置 Pillow 光栅器近似渲染（不支持 clipPath/滤镜/旋转文字/复杂
  排版）；PDF 嵌入该 PNG（非矢量 PDF）；
- 图表限 bar/line/dot；复杂图型需要扩展 `figlib.py`；
- 未验证超大规模图（几十个实体/上百数据点）的标签重叠自动避让（可手动给 x/y 或调整面板）；
- 编辑模式只覆盖局部文本/样式/位置/新增文本；不支持结构重排或数据替换。
