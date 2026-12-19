#!/usr/bin/env python3
"""make_figures.py — render text-only SVG figures for the key analyses (no binary, no external deps).

Figures: grouped mean bars with 95% CI error bars (t-test / ANOVA / paired), scatter with least-squares
line (correlation), row-percentage stacked bars (categorical association). Writes work/figures/fig_*.svg
and work/figures_manifest.json. Figures are derived from the same analysis results reported in the
tables (no separate numbers).
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

W, H = 760, 480
X0, Y0, PW, PH = 78, 74, 640, 330


def axis_frame(title, ylab):
    parts = []
    parts.append('<text x="%d" y="46" font-size="15" font-weight="bold" fill="#111827">%s</text>'
                 % (X0, S.svg_escape(title[:110])))
    parts.append('<text x="18" y="%d" font-size="12" fill="#374151" transform="rotate(-90 18 %d)">%s</text>'
                 % (Y0 + PH // 2, Y0 + PH // 2, S.svg_escape(ylab[:40])))
    for i in range(5):
        y = Y0 + PH * i / 4.0
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e5e7eb" stroke-width="1"/>'
                     % (X0, y, X0 + PW, y))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#111827" stroke-width="1.5"/>' % (X0, Y0, X0, Y0 + PH))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#111827" stroke-width="1.5"/>' % (X0, Y0 + PH, X0 + PW, Y0 + PH))
    return parts


def bar_chart(title, ylab, bars, subtitle=""):
    """bars: [{"label","value","ci_low","ci_high","n"}]"""
    vals = [b["value"] for b in bars if b.get("value") is not None]
    if not vals:
        return None
    lo_candidates = [b["value"] - (b["ci_low"] if b.get("ci_low") is not None else b["value"]) for b in bars]
    hi_candidates = [(b["ci_high"] if b.get("ci_high") is not None else b["value"]) - b["value"] for b in bars]
    ymin = min(vals) - max(1e-9, max(lo_candidates)) * 1.1
    ymax = max(vals) + max(1e-9, max(hi_candidates)) * 1.1
    if ymax - ymin < 1e-9:
        ymax = ymin + 1.0
    pad = (ymax - ymin) * 0.08
    ymin, ymax = ymin - pad, ymax + pad
    if ymin > 0 and (ymax - ymin) / max(1e-9, ymax) < 0.5:
        ymin = 0.0

    def y_of(v):
        return Y0 + PH - (v - ymin) / (ymax - ymin) * PH

    parts = axis_frame(title, ylab)
    if subtitle:
        parts.append('<text x="%d" y="62" font-size="11.5" fill="#4b5563">%s</text>' % (X0, S.svg_escape(subtitle[:120])))
    for i in range(5):
        v = ymax - (ymax - ymin) * i / 4.0
        parts.append('<text x="%d" y="%.1f" font-size="11" text-anchor="end" fill="#374151">%s</text>'
                     % (X0 - 8, Y0 + PH * i / 4.0 + 4, S.fmt(v, 2)))
    k = len(bars)
    slot = PW / max(1, k)
    bw = min(84, slot * 0.55)
    colors = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2", "#be185d", "#4b5563"]
    for i, b in enumerate(bars):
        cx = X0 + slot * (i + 0.5)
        v = b["value"]
        y = y_of(v)
        ybase = y_of(max(ymin, 0.0))
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.82" stroke="%s"/>'
                     % (cx - bw / 2, min(y, ybase), bw, abs(ybase - y), colors[i % len(colors)], colors[i % len(colors)]))
        if b.get("ci_low") is not None and b.get("ci_high") is not None:
            yl, yh = y_of(b["ci_low"]), y_of(b["ci_high"])
            parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#111827" stroke-width="1.6"/>'
                         % (cx, yl, cx, yh))
            for yy in (yl, yh):
                parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#111827" stroke-width="1.6"/>'
                             % (cx - 10, yy, cx + 10, yy))
        parts.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle" fill="#111827">%s</text>'
                     % (cx, min(y, ybase) - 7, S.fmt(v, 2)))
        label = str(b.get("label", ""))
        parts.append('<text x="%.1f" y="%d" font-size="12" text-anchor="middle" fill="#111827">%s</text>'
                     % (cx, Y0 + PH + 20, S.svg_escape(label[:18])))
        if b.get("n") is not None:
            parts.append('<text x="%.1f" y="%d" font-size="10.5" text-anchor="middle" fill="#6b7280">n=%s</text>'
                         % (cx, Y0 + PH + 35, b["n"]))
    parts.append('<text x="%d" y="%d" font-size="10.5" fill="#6b7280">error bars: 95%% confidence intervals</text>'
                 % (X0, H - 14))
    return S.svg_document(W, H, "\n".join(parts), title)


def scatter_chart(title, xlab, ylab, points, slope, intercept, subtitle=""):
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if xmax - xmin < 1e-12:
        xmax = xmin + 1.0
    if ymax - ymin < 1e-12:
        ymax = ymin + 1.0
    xp = (xmax - xmin) * 0.05
    yp = (ymax - ymin) * 0.08
    xmin, xmax, ymin, ymax = xmin - xp, xmax + xp, ymin - yp, ymax + yp

    def px(v):
        return X0 + (v - xmin) / (xmax - xmin) * PW

    def py(v):
        return Y0 + PH - (v - ymin) / (ymax - ymin) * PH

    parts = axis_frame(title, ylab)
    if subtitle:
        parts.append('<text x="%d" y="62" font-size="11.5" fill="#4b5563">%s</text>' % (X0, S.svg_escape(subtitle[:120])))
    for i in range(5):
        v = ymin + (ymax - ymin) * i / 4.0
        parts.append('<text x="%d" y="%.1f" font-size="11" text-anchor="end" fill="#374151">%s</text>'
                     % (X0 - 8, py(v) + 4, S.fmt(v, 2)))
        xv = xmin + (xmax - xmin) * i / 4.0
        parts.append('<text x="%.1f" y="%d" font-size="11" text-anchor="middle" fill="#374151">%s</text>'
                     % (px(xv), Y0 + PH + 18, S.fmt(xv, 2)))
    parts.append('<text x="%d" y="%d" font-size="12" text-anchor="middle" fill="#374151">%s</text>'
                 % (X0 + PW // 2, H - 22, S.svg_escape(xlab[:40])))
    for x, y in points[:3000]:
        parts.append('<circle cx="%.1f" cy="%.1f" r="2.3" fill="#2563eb" fill-opacity="0.55"/>' % (px(x), py(y)))
    if slope is not None:
        x1, x2 = xmin, xmax
        y1, y2 = intercept + slope * x1, intercept + slope * x2
        parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#dc2626" stroke-width="2"/>'
                     % (px(x1), py(y1), px(x2), py(y2)))
    parts.append('<text x="%d" y="%d" font-size="10.5" fill="#6b7280">n=%d; red line: least-squares fit</text>'
                 % (X0, H - 6, len(points)))
    return S.svg_document(W, H, "\n".join(parts), title)


def stacked_chart(title, rows, cols, counts, subtitle=""):
    totals = [sum(r) for r in counts]
    if not any(totals):
        return None
    parts = axis_frame(title, "row percentage (%)")
    if subtitle:
        parts.append('<text x="%d" y="62" font-size="11.5" fill="#4b5563">%s</text>' % (X0, S.svg_escape(subtitle[:120])))
    for i in range(5):
        v = 100 - 100.0 * i / 4.0
        parts.append('<text x="%d" y="%.1f" font-size="11" text-anchor="end" fill="#374151">%d</text>'
                     % (X0 - 8, Y0 + PH * i / 4.0 + 4, int(round(v))))
    colors = ["#2563eb", "#059669", "#dc2626", "#d97706", "#7c3aed", "#0891b2"]
    k = len(rows)
    slot = PW / max(1, k)
    bw = min(96, slot * 0.55)
    for i in range(len(cols)):
        lx = X0 + 300 + i * 100
        parts.append('<rect x="%d" y="%d" width="12" height="12" fill="%s"/>' % (lx, 52, colors[i % len(colors)]))
        parts.append('<text x="%d" y="%d" font-size="11.5" fill="#111827">%s</text>'
                     % (lx + 17, 62, S.svg_escape(str(cols[i])[:16])))
    for i, row in enumerate(rows):
        cx = X0 + slot * (i + 0.5)
        acc = 0.0
        for j, c in enumerate(cols):
            pct = 100.0 * counts[i][j] / max(1, totals[i])
            h = pct / 100.0 * PH
            y = Y0 + PH - (acc / 100.0 * PH) - h
            parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.88"/>'
                         % (cx - bw / 2, y, bw, h, colors[j % len(colors)]))
            if pct >= 8:
                parts.append('<text x="%.1f" y="%.1f" font-size="10.5" text-anchor="middle" fill="#ffffff">%.0f%%</text>'
                             % (cx, y + h / 2 + 4, pct))
            acc += pct
        parts.append('<text x="%.1f" y="%d" font-size="12" text-anchor="middle" fill="#111827">%s</text>'
                     % (cx, Y0 + PH + 20, S.svg_escape(str(row)[:18])))
        parts.append('<text x="%.1f" y="%d" font-size="10.5" text-anchor="middle" fill="#6b7280">n=%d</text>'
                     % (cx, Y0 + PH + 35, totals[i]))
    return S.svg_document(W, H, "\n".join(parts), title)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    results = S.read_json(w / "results.json") or {}
    dataset = S.read_json(w / "dataset.json") or {}
    cleaning = S.read_json(w / "cleaning.json") or {}
    cols = {c["name"]: c for c in (dataset.get("columns") or [])}
    keep = set(cleaning.get("analysis_rows") or [])
    rows = [r for r in (dataset.get("rows") or []) if r.get("_row") in keep]
    alpha = float(results.get("alpha") or 0.05)
    tests = [t for t in (results.get("tests") or []) if t.get("status") == "ok"]
    tests.sort(key=lambda t: (0 if t.get("focus") else 1, t["analysis_id"]))
    figdir = w / "figures"
    S.ensure_dir(figdir)
    manifest = []
    for t in tests[:6]:
        aid = t["analysis_id"]
        title = "%s — %s" % (aid, t.get("label", ""))
        svg = None
        kind = t["kind"]
        if kind in ("two_group", "multi_group"):
            bars = []
            for g in t.get("groups") or []:
                bars.append({"label": g.get("level", ""), "value": g.get("mean"),
                             "ci_low": (g.get("mean_ci") or [None, None])[0],
                             "ci_high": (g.get("mean_ci") or [None, None])[1], "n": g.get("n")})
            subtitle = "%s; %s; effect %s=%s" % (
                t.get("method", ""), S.p_to_str(t.get("p_value")),
                (t.get("effect_size") or {}).get("name", "effect"), S.fmt((t.get("effect_size") or {}).get("value")))
            svg = bar_chart(title, t.get("outcome", ""), bars, subtitle)
            caption = ("Group means of %s by %s with 95%% CI error bars; %s, p=%s, %s=%s."
                       % (t.get("outcome"), t.get("group"), t.get("method"), S.p_to_str(t.get("p_value")),
                          (t.get("effect_size") or {}).get("name"), S.fmt((t.get("effect_size") or {}).get("value"))))
        elif kind == "paired":
            x, y = t.get("x"), t.get("y")
            bars = []
            for col in (x, y):
                xs = [r[col] for r in rows if r.get(col) is not None]
                if len(xs) >= 2:
                    ci = _mean_ci(xs, alpha)
                    bars.append({"label": col, "value": S.mean(xs), "ci_low": ci[0], "ci_high": ci[1], "n": len(xs)})
            subtitle = "%s; %s" % (t.get("method", ""), S.p_to_str(t.get("p_value")))
            svg = bar_chart(title, t.get("outcome", ""), bars, subtitle)
            caption = "Paired means of %s and %s; %s, p=%s." % (x, y, t.get("method"), S.p_to_str(t.get("p_value")))
        elif kind == "correlation":
            x, y = t.get("x"), t.get("y")
            pts = [(r[x], r[y]) for r in rows if r.get(x) is not None and r.get(y) is not None]
            if len(pts) >= 3:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                mx, my = S.mean(xs), S.mean(ys)
                sxx = sum((v - mx) ** 2 for v in xs)
                sxy = sum((a_ - mx) * (b_ - my) for a_, b_ in pts)
                slope = (sxy / sxx) if sxx > 0 else None
                intercept = (my - slope * mx) if slope is not None else None
                subtitle = "%s; %s=%s; %s" % (t.get("method", ""), (t.get("effect_size") or {}).get("name"),
                                              S.fmt((t.get("effect_size") or {}).get("value")), S.p_to_str(t.get("p_value")))
                svg = scatter_chart(title, x, y, pts, slope, intercept, subtitle)
                caption = ("Scatter of %s vs %s (n=%d) with least-squares line; %s=%s, p=%s."
                           % (y, x, len(pts), (t.get("effect_size") or {}).get("name"),
                              S.fmt((t.get("effect_size") or {}).get("value")), S.p_to_str(t.get("p_value"))))
        elif kind == "association":
            tab = t.get("table") or {}
            if tab.get("counts"):
                subtitle = "%s; %s; Cramer's V=%s" % (t.get("method", ""), S.p_to_str(t.get("p_value")),
                                                     S.fmt((t.get("effect_size") or {}).get("value")))
                svg = stacked_chart(title, tab.get("rows"), tab.get("cols"), tab.get("counts"), subtitle)
                caption = ("Row-percentage distribution of %s across levels of %s; %s, p=%s, Cramer's V=%s."
                           % (tab.get("cols"), tab.get("rows"), t.get("method"), S.p_to_str(t.get("p_value")),
                              S.fmt((t.get("effect_size") or {}).get("value"))))
        if not svg:
            continue
        fname = "figures/fig_%s.svg" % aid.lower()
        S.write_text(w / fname, svg)
        manifest.append({"figure_id": "fig_" + aid.lower(), "analysis_id": aid, "kind": kind,
                         "file": fname, "title": title, "caption": caption,
                         "svg_bytes": len(svg.encode("utf-8"))})
    out = {"schema": "statistical-figures-manifest/1.0", "case_id": results.get("case_id") or "",
           "figures": manifest, "n_figures": len(manifest),
           "notes": ["figures are pure-SVG text renderings of the same estimates reported in the tables",
                     "error bars are 95% confidence intervals of the mean",
                     "no binary images are produced by this skill"]}
    S.write_json(w / "figures_manifest.json", out)
    print("FIGURES n=%d files=%s" % (len(manifest), ",".join(m["file"] for m in manifest) or "-"))
    return 0


def _mean_ci(xs, alpha):
    n = len(xs)
    if n < 2:
        return [None, None]
    sd = S.sd(xs)
    tc = S.t_critical(alpha, n - 1)
    m = S.mean(xs)
    se = sd / math.sqrt(n)
    return [m - tc * se, m + tc * se]


if __name__ == "__main__":
    sys.exit(main())
