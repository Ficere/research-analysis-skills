# 质量检查清单（交付前逐项）

## 读题与来源
- [ ] `read_case` 识别 case_id、workorder、required_entities、edit_mode、contract_fields
- [ ] `read_sources` 覆盖全部文本来源与数据表；空/不可读来源已记录
- [ ] 题面要求的实体/关系/图表对象都在 spec 中有对应条目（不凭记忆补充）
- [ ] 每个实体/关系有 `source_ref`（block_id + 逐字 quote）
- [ ] 每个 chart 数据点绑定 `{file,row,category_column,value_column}`，值/类别与源表一致
- [ ] 单位、轴标签、样本量（若来源给出）已标注；来源没有的不编造
- [ ] `validate_spec.py` → `RESULT: PASS`

## SVG（可编辑源文件）
- [ ] 合法 XML，有 width/height/viewBox
- [ ] 至少 layer-background / diagram-nodes / chart-data / labels / sources 等分层组
- [ ] 全部文字是真实 `<text>`（不转曲）；无 `<image>` 位图；id 唯一
- [ ] 每个实体/关系有 data-source；每个数据点有 data-value + data-source（值与源单元格相等）
- [ ] 实体标签、图例、面板标题、注释不重叠出界（渲染后看图/检查文本坐标）
- [ ] 颜色/字号/图例含义清晰；抑制用 T-bar 或明确标签，激活/箭头一致
- [ ] 图片来源/版本（若题面给了）写在标题/来源说明/audit

## PNG / PDF
- [ ] PNG 是真 PNG（magic 正确）、尺寸 ≥ 800×400（scale≥1.5），非空白
- [ ] PDF 是真 PDF（`%PDF-`），≥1KB，能打开且页面内容完整
- [ ] 二者与 SVG 同一版（先渲染/编辑后再生成，不混用旧文件）
- [ ] 交付路径与 output_contract 文件名一致

## 编辑模式
- [ ] edit_plan 只列题目要求的改动；每个 target 解析到真实元素
- [ ] `change_log.json` 每条 `status=applied`，含 before/after/reason
- [ ] `edit_report.json.ok=true`、`preserved_missing=[]`
- [ ] 未涉及的科学内容、数据值、其它文本/图形保持原样
- [ ] 编辑后重新导出 PNG/PDF，并复核图面

## 组装与诚实
- [ ] `validate_figure.py` → `RESULT: PASS`（finalize 前后各一次）
- [ ] `figure_manifest.json` 三格式 sha256/尺寸/文本数/图层/实体/边/图表/导出检查齐全
- [ ] `provenance.json` 覆盖全部实体/关系/数据点，且逐条可回查
- [ ] `result.json` 含 case_id 与全部契约字段（指向非空文件）；status 与校验一致
- [ ] `audit_report.md` 有来源、编辑记录、校验、局限与未完成项
- [ ] 没有编造来源/数值/引文；没有把未通过写成通过；未提交预置答案
