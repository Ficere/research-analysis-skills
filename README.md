# research-analysis-skills

Evidence-grounded research analysis skills (text-only Skill packages). Each directory is a self-contained
skill with `SKILL.md`, deterministic stdlib scripts, references, templates, synthetic examples, and a
`SUBMISSION.md` describing the task / work / evidence.

| directory | task |
|---|---|
| `experimental-result-interpreter/` | Interpret experimental results & investigate anomalies: trends, anomaly localisation, ranked causes with counter-evidence, verification steps, next experiments — computed facts with file/sheet/row/column locators and a numeric gate |
| `source-value-chart-authoring/` | Source-bound scientific figures: every bar/point/cell mapped to a source cell, editable SVG (`<text>`, `data-source`), PNG, PDF; source-preserving SVG editing |
| `results-discussion-evidence-writer/` | Results & Discussion writing from tables/figures/stats/references with fact-number grounding, section-role, citation, causal-boundary and limitations gates |

All packages: Python 3 standard library only (Pillow optional for PNG/PDF raster fallback). No prepared answers
or hidden test data are included; `examples/` are synthetic self-check fixtures.

Run `python3 scripts/selfcheck.py` inside a skill to reproduce its synthetic end-to-end check.
