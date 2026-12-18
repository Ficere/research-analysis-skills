# 输出契约、文件与 result.json

## 1. 阶段产物

| 阶段 | 脚本 | 产物 |
|---|---|---|
| 环境 | `probe_env.py` | 标准输出：Python、可选库、PDF/OCR 工具、/input 清单 |
| 清点 | `discover_input.py` | `$W/inventory.json`、`$W/inventory.md` |
| 读源 | `read_sources.py` | `$W/tables.json`、`$W/tables/<id>.json`、`$W/figures.json`、`$W/references.json`、`$W/sources.md` |
| 图读数 | `figure_readings.py init/validate` | `$W/figure_readings.json`（模板→Agent 填）、`$W/figure_readings_validation.json` |
| 事实 | `extract_facts.py` | `$W/facts.json`（cell/summary/group/test/trend/metric/figure_reading） |
| 写作 | Agent | `$W/writing_notes.json`、`$W/draft.md` |
| 门禁 | `check_draft.py` | `$W/draft_check.json`、`$W/claims.json`、`$W/evidence_map.json`、`$W/draft_clean.md` |
| 收尾 | `finalize.py` | 下列 `/app/output` 文件 + `result.json`（最后写） |

## 2. `/app/output` 文件

| 文件 | 内容 |
|---|---|
| `results_and_discussion.md` | 清理 `[[F-xxxx]]` tag 后的完整正文（Results + Discussion，可继续编辑） |
| `results.md` / `discussion.md` | 分节提取（含各自标题） |
| `fact_ledger.json` | 全部 fact（含来源定位、方法、备注） |
| `evidence_map.json` | fact↔claim、引用解析、未声明数字、图读数、使用到的 fact |
| `claims.json` | 逐句清单（section/fact_ids/numbers/citations/flags） |
| `figure_readings.json` | 图读数记录（Agent 填写的 description/axes/values/stats） |
| `references_used.json` | 输入文献列表 + 草稿引用 + 解析成功的引用 |
| `change_log.json` | 流程步骤、`revisions`、人工确认项、unsourced 数字、未解决问题 |
| `audit_report.md` | 门禁结果、检查项、errors/warnings |
| `result.json` | 见下 |

## 3. result.json

```json
{
  "case_id": "…", "status": "ok|partial",
  "deliverables": {"results_and_discussion": "results_and_discussion.md", "results": "results.md", "discussion": "discussion.md",
                   "fact_ledger": "fact_ledger.json", "evidence_map": "evidence_map.json", "claims": "claims.json",
                   "figure_readings": "figure_readings.json", "references_used": "references_used.json",
                   "change_log": "change_log.json", "audit_report": "audit_report.md"},
  "contract_mapping": {"<field>": {"file": "relative path", "description": "…"}},
  "validation": {"ok": true, "errors": [], "warnings": []},
  "counts": {"claims": 15, "facts": 66, "references": 3, "limitations_statements": 3},
  "limitations": ["…"], "uncertainties": ["…"],
  "run": {"generated_at": "…", "skill": "results-discussion-evidence-writer", "python": "3.12.x"},
  "<每个 output_contract 字段>": "相对路径或原样保留"
}
```

契约映射启发式（`contract_mapping` 记录实际选择）：`case_id`→原样；`discussion/讨论`→`discussion.md`；
`results/结果`→`results.md`；`deliverable/document/manuscript/draft/writing/section/章节/文稿/正文`→
`results_and_discussion.md`；`evidence/source/map`→`evidence_map.json`；`fact/ledger`→`fact_ledger.json`；
`claim`→`claims.json`；`reference/citation`→`references_used.json`；`figure/reading`→`figure_readings.json`；
`change/log/revision`→`change_log.json`；`check/valid/audit`→`audit_report.md`；未知字段→
`results_and_discussion.md`。字段名不合上述词时在 `result.json` 手工核对，或把草稿文件名改成契约要求的名字
（`finalize.py` 总会写 `results_and_discussion.md`，可在交付前复制一份为契约名并在 `result.json` 说明）。

## 4. 状态与门禁

- `ok`：门禁 PASS，正文/台账/映射齐全。
- `partial`：仅在 `finalize.py --skip-gate` 时写，`limitations` 与 `audit_report.md` 写明未解决错误；
  正常流程不应走这个分支——按报错修草稿直到 PASS。
- `failed`：无法形成任何可核验正文（如无输入/无数据/无图可读）；`limitations` 写原因，不编造结果。

## 5. 修订记录（改稿场景）

若输入含旧稿/审稿意见，在 `writing_notes.revisions` 记 `{action, reason}`（如"补充 n=6；删除未提供的
p 值；把 'caused' 改为 'was associated with'"），`finalize` 写入 `change_log.json.revisions`；
不要删除不利结果或改写源数值来迎合审稿意见。

## 6. 自检

`scripts/selfcheck.py` 生成 3 个合成案例（CSV+SVG+JSON refs；3-sheet XLSX+md refs+PNG；无文献无图）
并跑 6 个负例（编造数字、Results 因果、无设计因果、无检验显著、未知引用、缺局限）。期望输出
`SELFCHECK RESULT: PASS (3 synthetic writing cases + 6 negative gate tests)`。
