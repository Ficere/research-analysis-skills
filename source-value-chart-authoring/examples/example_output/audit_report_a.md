# Figure audit — figure_a

- Mode: create
- Gate: **PASS** (0 errors, 1 warnings)
- Marks: 6; SVG text elements: 17; SVG data-source labels: 6
- SVG: 10882 B; PNG: figure_a.png ([1772, 1181], non-white 0.3102); PDF: figure_a.pdf (1791 B, mode vector)

## Checks

- every plotted point resolves to an existing source cell and its value equals the cell (or explicit agg recomputed)
- categorical x declared; no duplicate x per series; unique series names; hex colors; labels present
- SVG has real <text>, no <image>, data-source attributes on marks
- PNG non-blank; PDF valid header; edit-mode preservation of untouched elements
- result.json maps case_id + every output_contract field to an existing file

## Warnings

- 6 source labels in the ledger not found verbatim in SVG data-source (aggregated rows are summarised as row lists)
