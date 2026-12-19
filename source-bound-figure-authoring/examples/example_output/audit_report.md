# 图稿审计报告 — figure03

- **Case**：`SELF-FIG-01`
- **状态**：`ok`
- **模式**：create；工作单：scientific_overview
- **生成时间（UTC）**：2026-12-19T01:22:43Z

## 交付文件

- SVG（可编辑源文件）：`figure03.svg`（11089 B，31 个 <text>，9 个图层组）
- PNG 预览：`figure03.png`（65955 B，[2100, 1230]）
- PDF 导出：`figure03.pdf`（118950 B）
- 来源与映射：`provenance.json`、`figure_manifest.json`、`change_log.json`

## 科学内容与来源

- 实体 **TF Alpha**（`E1`）← `S01:S01.B001` “TF Alpha activates Gene Beta”
- 实体 **Gene Beta**（`E2`）← `S01:S01.B001` “TF Alpha activates Gene Beta by binding its promoter”
- 实体 **Protein Gamma**（`E3`）← `S01:S01.B001` “Protein Gamma inhibits Pathway Delta”
- 实体 **Pathway Delta**（`E4`）← `S01:S01.B001` “Protein Gamma inhibits Pathway Delta through a feedback loop”
- 关系 E1 → E2（activates，activate）← `S01:S01.B001`
- 关系 E3 → E4（inhibits，inhibit）← `S01:S01.B001`

## 数据图（逐点绑定源单元格）

- **Expression of Gene Beta and Protein Gamma (TPM)**（bar，单位 TPM）
  - Gene Beta / Control = **12.5** ← `expression.csv` row 1 (condition, expression_tpm)
  - Gene Beta / Treatment = **18.3** ← `expression.csv` row 2 (condition, expression_tpm)
  - Protein Gamma / Control = **8.4** ← `expression.csv` row 3 (condition, expression_tpm)
  - Protein Gamma / Treatment = **5.1** ← `expression.csv` row 4 (condition, expression_tpm)

## 保留源文件的编辑

- 未编辑元素保留检查：{'original_elements': 0, 'after_elements': 0, 'unchanged_elements': 0, 'changed_or_removed': [], 'ok': True, 'note': 'create mode: figure built from spec.json; no source SVG to preserve'}

## 校验

- spec 校验：PASS（errors 0）
- 图稿校验：PASS（errors 0, warnings 2）

## 局限与未完成项

- 科学判断（关系是否成立、机制是否准确）由来源引文与人工/LLM 评审负责；本流水线保证元素与引文/单元格一一对应。
- PNG 由 svg_raster 级联渲染（无 cairosvg/rsvg 时使用内置 Pillow 光栅器，近似渲染）；PDF 嵌入该 PNG。
- 若 validation/spec 未通过，交付为 partial，错误见 validation.json / spec_validation.json。

