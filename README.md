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
| `statistical-analysis-interpretation/` | Reproducible statistical analysis & interpretation: load CSV/TSV/JSON/JSONL/SQLite with a data dictionary, clean with logged rules (duplicate rows, missing values without imputation, IQR/MAD outlier flags, coercion errors, ranges, units), check normality (D'Agostino-Pearson / Shapiro-Francia) and Brown-Forsythe variance homogeneity, auto-select Student/Welch t, one-way ANOVA, Mann-Whitney, Kruskal-Wallis, Pearson/Spearman, chi-square/Fisher and paired tests, report effect sizes with confidence intervals (analytic + fixed-seed bootstrap), adjust multiple comparisons with Holm/BH, interpret statistical vs practical significance without causal claims, render text-only SVG figures and emit contracts (plan, snapshot, cleaning log, descriptives, assumptions, tests, effects, report, reproducibility, `result.json`). Pure stdlib. Self-check: 41 checks (61 validator checks + 8 negative cases + empty-data failure + SQLite path + determinism). |
| `source-bound-figure-authoring/` | Source-bound scientific figures (overview/mechanism diagram + data charts): grounded spec (verbatim quotes per entity/edge, cell-bound values), editable layered SVG + PNG + PDF, provenance/manifest/audit, source-preserving SVG edit with element-level preservation check, read-only validation gates |
