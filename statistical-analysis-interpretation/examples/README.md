# Examples (synthetic, not benchmark answers)

- `synthetic_case/`: a small synthetic input built by `scripts/selfcheck.py` — `data.csv` with three
  groups (A/B/C, 20 rows each), a numeric outcome with two missing values, a correlated covariate with
  one missing value, an unrelated covariate, a binary categorical factor and response, one exact
  duplicate row, one injected outlier (y = 50 in group C), an id column, a data dictionary with units,
  an explicit four-analysis plan and a contract. **Not a real or official case.**
- `example_output/`: the files the skill actually produced for `synthetic_case` (`case_id = SYN-STAT-01`),
  including the contract-mapped copies under `results/`.

Reproduce:

```bash
python3 scripts/selfcheck.py --work work
# or, step by step, with synthetic_case/ as /input:
python3 scripts/run_all.py --input examples/synthetic_case --work /tmp/stat-work --output /tmp/stat-out
```

What it demonstrates: CSV loading + data dictionary (units, ranges, id role), exact-duplicate removal,
missing-value counting without imputation, IQR/MAD outlier flags, assumption checks, automatic test
selection (Student t because normality + homogeneity hold; Kruskal-Wallis because the outlier breaks
normality in group C), post-hoc comparisons with Holm correction, effect sizes with fixed-seed
bootstrap CIs, Holm/BH multiple-comparison adjustment, four text-only SVG figures, a report with
limits/gaps, and contract mapping. The self-check also exercises an empty dataset (honest failure)
and a SQLite `SELECT * FROM measurements` input path.
