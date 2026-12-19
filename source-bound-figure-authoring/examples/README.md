# 示例（合成，非正式案例）

- `synthetic_case/`：自造的最小输入——`task.md`、`case.json`（required_entities + output_contract）、
  `biology_notes.md`（实体/关系原文）、`evidence.txt`（样本量说明）、`expression.csv`（4 行数据）、
  `draft_figure.svg`（用于编辑模式测试的现有 SVG）。
- `example_output/`：在合成输入上跑完整流程后的产物（`case_id=SELF-FIG-01`）：`figure03.svg`
  （可编辑分层源文件）、`figure_manifest.json`、`provenance.json`、`audit_report.md`、
  `change_log.json`（创建记录）、`result.json`、`validation.json`；另有编辑示例
  `edit_plan.json` → `edited.svg` + `edit_change_log.json`（3 个编辑：改标题、改节点填充色、
  加一条样本量注释；其余元素保留）。**PNG/PDF 在运行时生成（本包只收文本，不含二进制）**；
  `selfcheck.py` 会生成并校验它们。
- **这是示例，不是任何正式/隐藏案例的答案。**

复现（需要带 Pillow 的 Python；平台运行环境由评测方提供）：

```bash
python3 scripts/selfcheck.py --work /tmp/fig-selfcheck
# → RESULT: PASS (35/35 checks)
```
